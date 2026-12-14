"""Streamlit entry point. Run from the project root with python -m streamlit."""
from datetime import UTC
import json

import altair as alt
import duckdb
import streamlit as st

from dashboard import reporting as data

st.set_page_config(page_title="Contract Change Investigator", layout="wide")
ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, duckdb.Error)


def dollars(amount, signed=False):
    if amount is None:
        return "—"
    sign = "-" if amount < 0 else "+" if signed and amount else ""
    return f"{sign}${abs(amount):,.2f}"


def metrics(items):
    for column, (label, value) in zip(st.columns(len(items)), items):
        column.metric(label, value, border=True)


def observation(key):
    run = reports[key]["run"]
    start, end = [run[k].astimezone(UTC) for k in ("response_window_started_at", "response_window_ended_at")]
    st.caption(f"Responses {start:%d %b %Y · %H:%M} – {end:%d %b %Y · %H:%M} UTC  /  {key}")


def overview():
    selected = st.selectbox("Observation", keys, index=len(keys)-1, format_func=label, key=uid+"overview")
    observation(selected)
    report = reports[selected]
    months, suppliers = report["months"], report["suppliers"]
    if not months:
        st.info("No recorded actions in this observation.")
        return
    st.subheader("Commitments across the full history")
    st.caption(f"Action months from {months[0]['action_month']:%b %Y} through "
               f"{months[-1]['action_month']:%b %Y} · The final month may be incomplete.")
    metrics([(k.split("_")[0].capitalize() + " obligations", dollars(report["totals"][k]))
             for k in data.AMOUNTS])
    run = report["run"]
    st.write(f"**{len(report['contracts'])} of {run['expected_awards']} contracts collected**"
             f"   ·   {run['expected_transactions']:,} transactions   ·   {len(suppliers)} supplier groups")
    if report["warnings"]:
        st.warning("Unresolved lifetime contract checks. Review before using these totals.")
        st.dataframe(report["warnings"], hide_index=True)
    else:
        st.caption("All transaction counts checked against the API. All contract totals reconciled.")

    st.subheader("Monthly obligations")
    st.caption("Grouped by transaction action date · USD")
    chart_rows = [{"Month": str(row["action_month"])[:7], "Series": key.split("_")[0].title(),
                   "USD": float(row[key])} for row in months for key in data.AMOUNTS]
    base = alt.Chart(alt.Data(values=chart_rows)).encode(
        x=alt.X("Month:O", axis=alt.Axis(labelAngle=-45), title=None),
        y=alt.Y("USD:Q", axis=alt.Axis(format="$~s"), title=None),
        color=alt.Color("Series:N", scale=alt.Scale(domain=["Positive", "Negative", "Net"],
                        range=["#24867e", "#df7948", "#425ac6"]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["Month:O", "Series:N", alt.Tooltip("USD:Q", format="$,.2f")])
    bars = base.transform_filter(alt.datum.Series != "Net").mark_bar()
    net = base.transform_filter(alt.datum.Series == "Net").mark_line(point=True)
    st.altair_chart((bars + net).properties(height=285), width="stretch")
    with st.expander("Monthly amounts and transaction counts"):
        st.dataframe([{"Month": str(m["action_month"])[:7], "Transactions": m["transaction_count"],
                       **{k.split("_")[0].title(): dollars(m[k]) for k in data.AMOUNTS}}
                      for m in months], hide_index=True, width="stretch")
    st.subheader("Largest suppliers")
    st.caption("Ranked by positive obligations. Shares use all positive commitments in this observation.")
    ranked = [{"Supplier": s["display_name"], "Share of positive": (
        f"{s['positive_obligation_share']:.2%}" if s["positive_obligation_share"] is not None else "—"),
        "Positive": dollars(s["positive_obligations"]), "Net": dollars(s["net_obligations"]),
        "Transactions": s["transaction_count"], "UEI": s["supplier_uei"]} for s in suppliers]
    st.dataframe(ranked, hide_index=True, height=390, width="stretch")
    st.download_button("Export full overview · JSON", data.export(meta, reports, [selected],
                       period="full history", **report), f"overview-{selected}.json", "application/json")


def drill(changes, selection):
    st.subheader("Contract evidence")
    st.caption("Inspect a changed contract below. This selection leaves the month totals and export unchanged.")
    names = {r["award_id"]: r["contract"] for r in changes}
    award = st.selectbox("Contract", list(names), format_func=lambda k: names[k], key=selection+"contract")
    records = [r for r in changes if r["award_id"] == award]
    index = st.selectbox("Transaction", range(len(records)), format_func=lambda i: records[i]["transaction_id"],
                         key=selection+award)
    change = records[index]
    st.text(award)
    for col, side in zip(st.columns(2), ("old", "new")):
        with col:
            st.markdown(f"**{side.title()} observation**")
            item = change[side]
            if not item:
                st.caption("No matching transaction in this observation.")
                continue
            st.text(f"Modification {item['modification_number']}  ·  {item['action_date']}\n"
                    f"{item['supplier_name']}  ·  {dollars(item['signed_obligation'])}")
            st.text(item["description"] or "No description recorded.")
            st.caption(f"Source page {item['source_page']} · row {item['source_row']} · "
                       f"observed {item['observed_at'].astimezone(UTC):%Y-%m-%d %H:%M UTC}")
            with st.expander("Published fields and source references"):
                st.json(json.dumps(item, default=str))
            try:
                source = data.evidence(item)
            except ERRORS:
                st.warning("Source row unavailable or failed its integrity check.")
            else:
                with st.expander("Verified source row"):
                    st.json(json.dumps(source, default=str))


def changed():
    left, right, period = st.columns(3)
    with left:
        old = st.selectbox("Old observation", keys, format_func=label, key=uid+"old")
        observation(old)
    with right:
        new = st.selectbox("New observation", keys, index=len(keys)-1, format_func=label, key=uid+"new")
        observation(new)
    months = sorted({str(m["action_month"])[:7] for k in (old, new) for m in reports[k]["months"]}
                    | {meta["month"]})
    month = period.selectbox("Action month", months, index=months.index(meta["month"]), key=uid+"month")
    summary, changes = data.compare(meta, reports, pairs, old, new, month)
    metrics([(label_, dollars(summary[k], signed=k != "old_total" and k != "new_total"))
             for label_, k in [("Old total", "old_total"), ("New total", "new_total"),
                               ("Signed difference", "difference")]])
    metrics([("Explained contributions", dollars(summary["explained"], True)),
             ("Unresolved residual", dollars(summary["residual"], True))])
    st.caption(f"{summary['old_records']} → {summary['new_records']} actions · {len(changes)} changed record{'s' if len(changes) != 1 else ''}"
               " · Each side uses its own action date.")
    if summary["residual"]:
        st.error("The difference is unresolved. Export is disabled.")
        return
    if any(month >= str(reports[k]["run"]["response_window_started_at"].astimezone(UTC).date())[:7]
           for k in (old, new)):
        st.info("At least one response window began before this month ended. Coverage may be partial.")
    if not changes:
        st.info("No changes for this selection." if summary["old_records"] else
                "Neither observation has actions in this month.")
    else:
        st.subheader("Changed records")
        st.caption("Newly observed means absent from the earlier snapshot. Missing records do not prove deletion.")
        table = []
        for record in changes:
            a, b = record["old"] or {}, record["new"] or {}
            table.append({"Contract": record["contract"], "Modification": (b or a)["modification_number"],
                          "Change": record["change"], "Contribution": dollars(record["contribution"], True),
                          "Old amount": dollars(a.get("signed_obligation")),
                          "New amount": dollars(b.get("signed_obligation")),
                          "Old date": str(a.get("action_date", "—")), "New date": str(b.get("action_date", "—")),
                          "Old supplier": a.get("supplier_name") or "—", "New supplier": b.get("supplier_name") or "—",
                          "Transaction": record["transaction_id"]})
        st.dataframe(table, hide_index=True, width="stretch")
        drill(changes, uid+old+new+month)
    st.download_button("Export month and changed records · JSON",
                       data.export(meta, reports, [old, new], summary=summary, changes=changes),
                       f"changes-{month}.json", "application/json")


st.title("Contract Change Investigator")
st.write("**200 selected NASA contracts** · This cohort covers only the selected awards, not all NASA spending. "
         "Obligations measure commitments, not payments.")
try:
    meta, reports, pairs = data.publication()
    keys = list(reports)
    uid = meta["dagster_run_id"]

    def label(key):
        return reports[key]["run"]["response_window_started_at"].astimezone(UTC).strftime("%d %b %Y · %H:%M UTC")

    st.caption(f"{meta['cohort']}  /  {meta['metric']}  /  Publication {uid}")
    page = st.radio("Report", ["Overview", "What changed?", "Ask the investigator"], horizontal=True, label_visibility="collapsed")
    st.divider()
    if page == "Overview":
        overview()
    elif page == "What changed?":
        changed()
    else:
        from dashboard.investigator import render
        render((meta, reports, pairs), label, dollars)
except FileNotFoundError:
    st.error("No complete local publication found. Check the Milestone 6 reporting outputs.")
except ValueError as error:
    st.error(f"Report unavailable. {error}")
except ERRORS:
    st.error("Cannot read this publication. Check the reporting files and their validation results.")
