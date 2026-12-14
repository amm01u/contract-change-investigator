"""Local question form. No inference happens on other pages or on rerun."""
from datetime import UTC
import json
import streamlit as st

from src.agent.investigator import investigate


def render(publication, label, dollars):
    meta, reports, _ = publication
    uid = meta["dagster_run_id"]
    st.subheader("Ask the investigator")
    st.caption("Qwen3 4B chooses read-only tools locally. SQL supplies the amounts. "
               "Use one month and the two published observations. Questions and results are logged locally.")
    columns = st.columns(3)
    keys = list(reports)
    old = columns[0].selectbox("Earlier responses", keys, index=None, format_func=label, key=uid+"ask-old")
    new = columns[1].selectbox("Later responses", keys, index=None, format_func=label, key=uid+"ask-new")
    months = sorted({str(m["action_month"])[:7] for r in reports.values() for m in r["months"]})
    month = columns[2].selectbox("Action month", months, index=None, key=uid+"ask-month")
    scope = (uid, old, new, month, meta["metric"], meta["cohort"])
    if st.session_state.get("investigation_scope") != scope:
        st.session_state["investigation_scope"] = scope
        st.session_state.pop("investigation", None)
    if not old or not new or not month or old == new:
        st.info("Which two distinct observations and action month should I compare?")
        return
    if (old, new) != tuple(keys):
        st.warning("Select the earlier observation first.")
        return
    for key in (old, new):
        run = reports[key]["run"]
        st.caption(f"{key} · Started {run['collection_started_at'].astimezone(UTC):%d %b %Y %H:%M} UTC"
                   f" · Responses {label(key)}")
    with st.form("question-"+str(scope), clear_on_submit=True):
        q = st.text_input("Question", placeholder="Explain the change and inspect the supporting contract.",
                          max_chars=500)
        submit = st.form_submit_button("Investigate", type="primary")
    if submit:
        st.session_state.pop("investigation", None)
        with st.spinner("Investigating the selected month locally…"):
            st.session_state.investigation = investigate(publication, old, new, month, q)
    event = st.session_state.get("investigation")
    if not event:
        return
    if "clarification" in event:
        st.info(event["clarification"])
        return
    answer = event["answer"]
    st.text(event["question"])
    st.markdown(f"**{answer['status'].replace('_', ' ').title()}** · {answer['resolved_question']}")
    if answer["explanation"]:
        st.text(answer["explanation"])
    for note in answer["unresolved"]:
        st.warning(note)
    summary = answer["summary"]
    if summary:
        cols = st.columns(3)
        for col, name, field in zip(cols, ["Earlier", "Later", "Difference"],
                                    ["old_total", "new_total", "difference"]):
            col.metric(name, dollars(summary[field], field == "difference"))
        st.text(f"Explained {dollars(summary['explained'], True)}  ·  Residual {dollars(summary['residual'], True)}")
    for field, title in [("changes", "Supporting changes"), ("history", "Contract history · lifetime filter")]:
        page = answer[field]
        if not page:
            continue
        st.markdown(f"**{title}**")
        if not page["records"]:
            st.caption("No matching records.")
        for row in page["records"]:
            item = row.get("new") or row.get("old") or row
            contract = row.get("contract") or page.get("contract")
            st.text(f"{contract} · {item['modification']} · {item['date']} · "
                    f"{dollars(row.get('contribution', item['amount']), True)}")
            if "flags" in row:
                st.caption(", ".join(row["flags"]).replace("_", " "))
            with st.expander("Evidence · " + row["transaction_id"] + " · " + field):
                st.json(json.dumps(row, default=str))
        st.text(f"Full filtered total {dollars(page['aggregate_usd'], True)} · "
                f"{page['remainder_count']} omitted ({dollars(page['remainder_usd'], True)})")
    st.caption("Absence from an observation establishes neither deletion, reporting delay nor business motive.")
    with st.expander("Tool activity and validated answer", expanded=True):
        st.text(f"{event['model']} · {event['tokens']} output tokens · {event['elapsed_seconds']} s")
        for step in event["activity"]:
            st.text(f"{step['tool']}  {step.get('arguments', {})}  {step.get('milliseconds', '—')} ms")
        st.json(json.dumps({"activity": event["activity"], "answer": answer}, default=str), expanded=False)
