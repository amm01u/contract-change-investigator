"""Read-only integrity checks of the saved first held-out run, without a model."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import json

from evals.cases import HERE, ROOT, hashfile
from evals.run import read
from evals.score import score, summarize, provenance
from evals.cases import bundle
from dashboard import reporting as data


def check():
    protocol = read("protocol.json")["config"]
    freeze = read("case-freeze.json")
    assert protocol["case_freeze"] == hashfile(HERE / "case-freeze.json")
    for path, expected in protocol["code"].items():
        assert hashfile(ROOT / path) == expected, path
    for path, expected in freeze["hashes"].items():
        assert hashfile(HERE / path) == expected, path
    publication = data.publication()
    assert hashfile(data.HOME / "current.json") == freeze["publication"]
    for key, path in publication[0]["outputs"].items():
        assert hashfile(Path(path)) == freeze["databases"][key]
    folder = HERE / "runs/held1"
    assert read("runs/held1/config.json")["config"] == protocol
    cases = read("held.json")
    keys = read("held-key.json")
    assert len(cases) == len(keys) == 20
    results = []
    for case in cases:
        key = keys[case["id"]]
        with bundle(case["fixture"], publication) as pub:
            evidence = provenance(pub, key)
            events = [json.loads((folder / f"{case['id']}-{method}.json").read_text()) for method in "ABC"]
            fixed = ((events[0].get("answer") or {}).get("changes") or {}).get("records", [])
            for method, event in zip("ABC", events):
                assert event["id"] == case["id"] and event["method"] == method
                assert event["question"] == case["question"] and event["context"] == case["context"]
                assert len(event["activity"]) <= protocol["tool_limit"]
                assert event["tokens_out"] <= protocol["agent_tokens"]
                assert all("thinking" not in step for step in event["activity"])
                for name in ("changes", "history"):
                    page = (event.get("answer") or {}).get(name) or {}
                    for record in page.get("records", []):
                        for action in ([record["old"], record["new"]] if name=="changes" else [record]):
                            if not action or not action["evidence"]:
                                continue
                            reference = action["evidence"]
                            run, award, transaction = reference["id"].split("/")
                            row = data.evidence(dict(run_id=run, source_file=reference["source"],
                                source_row=reference["row"], source_sha256=reference["sha256"],
                                transaction_id=transaction))
                            assert str(row["action_date"]) == action["date"]
                            assert row["modification_number"] == action["modification"]
                            assert Decimal(str(row["federal_action_obligation"])) == Decimal(action["amount"])
                results.append(score(event, key, evidence, fixed))
    assert results == read("runs/held1/scores.json")
    metrics = {m: summarize([r for r in results if r["method"] == m]) for m in "ABC"}
    assert metrics == read("runs/held1/metrics.json")
    print("Matched the frozen inputs, code, 60 trial files, cited archive rows and saved scores.")
    print(Counter((r["method"], r["outcome"]) for r in results))


if __name__ == "__main__":
    check()
