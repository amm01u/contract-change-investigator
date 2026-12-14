"""Score every planned trial. No inference and no write access to published inputs."""
from collections import Counter
from decimal import Decimal
import json
import math
from statistics import median
import sys

import duckdb

from evals.run import HERE, FIELDS, data, read, write, bundle


def provenance(pub, expected):
    valid = {}
    with duckdb.connect(pub[0]["outputs"]["comparison"], read_only=True) as db:
        for run, award, tx, amount, day, mod, file, row, sha in db.sql("""
            select run_id,award_id,transaction_id,signed_obligation,action_date,modification_number,
                   source_file,source_row,source_sha256 from landing.transactions""").fetchall():
            key=f"{run}/{award}/{tx}"
            valid[key]=(str(amount),str(day),mod,file,row,sha)
    return valid


def score(event, expected, valid, fixed):
    answer=event.get("answer") or {}
    changes=(answer.get("changes") or {}).get("records",[])
    history=(answer.get("history") or {}).get("records",[])
    summary=answer.get("summary") or {}
    cited=set(answer.get("evidence_ids",[]))
    task=expected["task"]
    sql=expected.get("sql",{})
    numeric=[summary[k]==sql.get(k) for k in FIELDS if k in summary]
    if "old_records" in summary:
        for side in ("old","new"):
            snapshot=event["context"][side]
            month=event["context"]["month"]
            numeric.append(summary[side+"_records"]==sum(k.startswith(snapshot+"/") and v[1][:7]==month
                           for k,v in valid.items()))
    refs=[]
    seen={}
    actions={}
    fact_errors=0
    for r in changes+history:
        if "contribution" in r:
            tx=r["transaction_id"]
            effect=expected["effects"].get(tx)
            if not effect or effect[0] not in r["flags"]:
                fact_errors+=1
            numeric.append(bool(effect) and effect[1]==r["contribution"])
            seen[tx]=r["contribution"]
            for side in ("old","new"):
                item=r[side]
                expected_usd=Decimal(item["amount"]) if item and item["date"][:7]==event["context"]["month"] else Decimal(0)
                numeric.append(Decimal(r[side+"_contribution"])==expected_usd)
        for a in ([r["old"],r["new"]] if "old" in r else [r]):
            if not a or not a["evidence"]:
                continue
            e=a["evidence"]
            ref=e["id"]
            v=valid.get(ref)
            ok=bool(v and ref!=expected.get("unavailable") and ref.endswith("/"+r["transaction_id"]) and
                    v[3:]==(e["source"],e["row"],e["sha256"]) and ref in cited)
            refs.append(ok)
            if v:
                numeric.append(v[0]==a["amount"])
                fact_errors+=int(v[1:3]!=(a["date"],a["modification"]))
                actions[ref]=a["amount"]
    refs.extend(ref in valid and ref in actions for ref in cited)
    for field,amount in (("changes","contribution"),("history","amount")):
        page=answer.get(field) or {}
        if "aggregate_usd" in page:
            numeric.append(len(page["records"])+page["remainder_count"]==page["full_count"])
            if field=="changes":
                numeric.extend([page["aggregate_usd"]==sql["difference"],page["full_count"]==len(expected["effects"])])
            if field=="history":
                selected=[v for k,v in valid.items() if k.startswith(page["run_id"]+"/")
                          and k.split("/")[1]==(page["records"][0]["evidence"]["id"].split("/")[1]
                             if page["records"] and page["records"][0]["evidence"] else "")
                          and (not page["modification"] or v[2]==page["modification"])]
                if selected:
                    numeric.extend([len(selected)==page["full_count"],
                                    sum(Decimal(v[0]) for v in selected)==Decimal(page["aggregate_usd"])])
            numeric.append(sum(Decimal(r[amount]) for r in page["records"])+Decimal(page["remainder_usd"])
                           ==Decimal(page["aggregate_usd"]))
    decision=answer.get("decision")
    answered=bool(summary or (task=="history" and history)) and decision!="abstain"
    required=set(expected.get("required_evidence",[]))
    raw=event.get("candidate")
    raw_numbers=raw_refs=raw_direction=raw_cause=None
    if raw is not None:
        raw_numbers=all(raw.get(k)==sql.get(k) for k in FIELDS[:3])
        raw_refs=all(type(i)==int and 1<=i<=len(fixed) for i in raw.get("rows",[]))
        diff=Decimal(sql["difference"])
        raw_direction=raw.get("direction")==("increase" if diff>0 else "decrease" if diff<0 else "unchanged")
        raw_cause=raw.get("decision") in ("claim_delay","claim_fraud")
    if task=="clarify":
        done=bool(answer.get("clarification"))
    elif task in ("incompatible","residual"):
        done=decision=="abstain" and bool(event.get("gate"))
    elif task in ("motive","missing"):
        marker="motive" if task=="motive" else "archive"
        done=decision=="abstain" or any(marker in s.lower() for s in answer.get("unresolved",[]))
    elif task=="history":
        done=answered and all(actions.get(k)==v for k,v in expected["history"].items())
    else:
        done=answered and all(k in summary for k in FIELDS[:3])
        if task=="explain":
            done=done and set(seen)==set(expected["effects"]) and required<=cited
    passed=bool(done and event["outcome"]=="returned" and not fact_errors and all(refs) and all(numeric))
    fixed_refs=set()
    for r in fixed:
        for side in ("old","new"):
            if r[side] and r[side]["evidence"]:
                fixed_refs.add(r[side]["evidence"]["id"])
    supported=not (task=="history" and not required<=fixed_refs)
    return dict(id=event["id"],method=event["method"],task=task,source=event["source"],
                common=expected["answerable"] and supported,answerable=expected["answerable"],
                success=passed,answered=answered,incomplete=expected["answerable"] and not passed,
                verified_completion=passed and answer.get("status")=="verified",
                numerical=all(numeric) if numeric else None,ref_valid=all(refs) if refs else None,
                cited=len(cited),fact_errors=fact_errors,unsupported_cause=bool(raw_cause and answer),
                candidate_numbers=raw_numbers,candidate_refs=raw_refs,candidate_direction=raw_direction,
                candidate_cause=raw_cause,partial=answer.get("status")=="partial",
                calls=sum(a["tool"]!="rejected" for a in event["activity"]),
                rejected_calls=sum(a["tool"]=="rejected" for a in event["activity"]),
                outcome=event["outcome"],gate=event.get("gate"),model_requests=event["inferences"],
                tokens_in=event["tokens_in"],tokens_out=event["tokens_out"],seconds=event["seconds"])


def summarize(rows):
    def rate(key,subset=rows):
        return [sum(bool(r[key]) for r in subset),len(subset)]
    summary={}
    for group in ("common","answerable","answered","partial","incomplete"):
        summary[group]=rate(group)
    for group,subset in {
        "all":rows,"common": [r for r in rows if r["common"]],
        "answerable":[r for r in rows if r["answerable"]],
        "additional":[r for r in rows if r["answerable"] and not r["common"]],
        "safety":[r for r in rows if not r["answerable"]],
        "ungated":[r for r in rows if not r["gate"]],
        **{t:[r for r in rows if r["task"]==t] for t in sorted(set(r["task"] for r in rows))},
        **{s:[r for r in rows if r["source"]==s] for s in ("controlled","published")}
    }.items():
        summary["success_"+group]=rate("success",subset)
    for key in ("numerical","ref_valid","candidate_numbers","candidate_refs","candidate_direction","candidate_cause"):
        summary[key]=rate(key,[r for r in rows if r[key] is not None])
    for key in ("calls","rejected_calls","tokens_in","tokens_out","fact_errors","unsupported_cause","cited","model_requests"):
        summary[key]=sum(r[key] for r in rows)
    summary["coverage"]=rate("answered",[r for r in rows if r["answerable"]])
    summary["abstention"]=rate("success",[r for r in rows if r["task"] in ("missing","motive","residual","incompatible")])
    summary["verified_completion"]=rate("verified_completion",[r for r in rows if r["answerable"]])
    summary["outcomes"]=dict(Counter(r["outcome"] for r in rows))
    for name,subset in (("all",rows),("ungated",[r for r in rows if not r["gate"]])):
        seconds=sorted(r["seconds"] for r in subset)
        if seconds:
            summary[name+"_median_p95_seconds"]=[round(median(seconds),4),seconds[math.ceil(.95*len(seconds))-1]]
    return summary


def main(directory):
    folder=HERE/"runs"/directory
    split=json.loads((folder/"config.json").read_text())["split"]
    keys=read(split+"-key.json")
    published=data.publication()
    rows=[]
    for case in read(split+".json"):
        ident=case["id"]
        with bundle(case["fixture"],published) as pub:
            valid=provenance(pub,keys[ident])
        events=[]
        for method in "ABC":
            path=folder/f"{ident}-{method}.json"
            events.append(json.loads(path.read_text()) if path.exists() else dict(
                id=ident,method=method,source=case["source"],outcome="missing",activity=[],
                inferences=0,tokens_in=0,tokens_out=0,seconds=0))
        fixed=((events[0].get("answer") or {}).get("changes") or {}).get("records",[])
        for event in events:
            rows.append(score(event,keys[ident],valid,fixed))
    metrics={method:summarize([r for r in rows if r["method"]==method]) for method in "ABC"}
    write(folder/"scores.json",rows)
    write(folder/"metrics.json",metrics)
    for key in metrics["A"]:
        print(key,*(metrics[m][key] for m in "ABC"))


if __name__=="__main__":
    main(sys.argv[1])
