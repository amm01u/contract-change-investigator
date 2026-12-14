"""Check frozen files and recalculate score rollups. No raw data or model required."""
from evals.cases import HERE, ROOT, hashfile
from evals.run import read
from evals.score import summarize


def require(condition, detail):
    if not condition:
        raise ValueError(f"Saved evaluation mismatch: {detail}")


def main():
    protocol = read("protocol.json")["config"]
    require(hashfile(HERE / "case-freeze.json") == protocol["case_freeze"], "case freeze")
    for root, expected in ((ROOT, protocol["code"]), (HERE, read("case-freeze.json")["hashes"])):
        for name, digest in expected.items():
            require(hashfile(root/name) == digest, name)
    held = "runs/held1/"
    require(read(held+"config.json")["config"] == protocol, "run settings")
    scores = read(held+"scores.json")
    cases = read("held.json")
    require(len(cases) == 20 and len(scores) == 60, "case counts")
    for method in "ABC":
        subset = [s for s in scores if s["method"] == method]
        require(len(subset) == len(cases), method)
        for case in cases:
            name = f"{case['id']}-{method}.json"
            event = read(held+name)
            score, = [s for s in subset if s["id"] == case["id"]]
            require(all(event[k] == case[k] for k in ("id","context","source","question")), name)
            require(all(event[k] == score[k] for k in ("method","outcome","seconds","tokens_in","tokens_out")), name)
            require(score["calls"] == sum(a["tool"] != "rejected" for a in event["activity"]), name)
            require(event["outcome"] == "returned" or not score["success"], name)
        metrics = summarize(subset)
        require(metrics == read(held+"metrics.json")[method], method)
        print(method, "overall", metrics["success_all"], "answerable", metrics["success_answerable"],
              "verified", metrics["verified_completion"], "shared", metrics["success_common"])
    print("Saved trial metadata and rollups checked. Archive evidence requires python -m evals.verify.")


if __name__ == "__main__":
    main()
