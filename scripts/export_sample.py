"""Rebuild the public extract from two verified local archives, without network access."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from src.warehouse import compare
from src.ingestion import nasa_cohort as cohort, nasa_pilot as pilot

RUNS = ("20261128T075845Z-ef7a866c9702", "20261212T210924Z-4b1c00a0ad31")
MONTH = "2026-11"


def export(destination):
    destination.mkdir(parents=True, exist_ok=False)
    frozen = cohort.digest(pilot.ROOT / cohort.COHORT_PATH)
    snapshots = [compare.read_run(key, frozen) for key in RUNS]
    selected = {t[1] for _, _, tx in snapshots for t in tx if str(t[3])[:7] == MONTH}
    manifest = dict(kind="USAspending historical extract", parent_cohort=cohort.VERSION,
                    parent_cohort_sha256=frozen, month=MONTH, metric=compare.METRIC, files={})
    for label, (run, awards, transactions) in zip(("baseline", "later"), snapshots):
        groups = []
        for award in sorted(awards, key=lambda row: row[1]):
            if award[1] not in selected:
                continue
            count_path = pilot.ROOT / award[15]
            group = dict(award_id=award[1], piid=award[2], award_type=award[3], date_signed=award[4],
                         reported_obligation=award[6], agency_code=award[7], agency_name=award[8],
                         supplier_uei=award[9], supplier_name=award[10], api_count=award[11],
                         observed_at=award[12], detail_sha256=award[14], count_sha256=cohort.digest(count_path),
                         count_observed_at=award[16], pages=[])
            pages = {}
            for tx in transactions:
                if tx[1] != award[1]:
                    continue
                page = pages.setdefault(tx[12], dict(page=tx[12], observed_at=tx[9],
                                                     response_sha256=tx[11], results=[]))
                page["results"].append(dict(id=tx[2], action_date=tx[3], federal_action_obligation=tx[4],
                                            action_type=tx[5], modification_number=tx[7], source_row=tx[13]))
            group["pages"] = list(pages.values())
            groups.append(group)
        snapshot = dict(run_id=run[0], started=run[2], ended=run[3], response_start=run[4],
                        response_end=run[5], original_manifest_sha256=run[7], awards=groups)
        path = destination / (label + ".json")
        path.write_text(json.dumps(snapshot, default=str, indent=2) + "\n")
        manifest["files"][path.name] = sha256(path.read_bytes()).hexdigest()
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
