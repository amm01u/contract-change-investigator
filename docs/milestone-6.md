# Milestone 6 — Manual local pipeline and recovery

The pipeline first obtains a complete observation, checks its evidence and prepares a new report in a private directory. Only a successful run changes which report readers open. A failed run keeps its diagnostics and leaves the previous report available.

## Startup

From the project root, use the project environment. On a machine that still has the Milestone 5 environment, first run `.venv/bin/python -m pip install -r requirements.lock`. The updated environment already includes Dagster OSS 1.13.33. DuckDB 1.5.6, dbt-core 1.12.7, dbt-duckdb 1.11.1 and all other existing lock entries were preserved.

```sh
source .venv/bin/activate
python -m pip check
python -m orchestration.pipeline --help
```

The [pipeline](../orchestration/pipeline.py) uses Dagster's [asset dependencies](https://docs.dagster.io/api/dagster/assets) and [in-process execution API](https://docs.dagster.io/api/dagster/execution). Each command starts one local execution and exits. Scheduling is disabled. No web server, daemon, cloud account or separate orchestration service is required.

## Manual offline execution

Use this command to reconstruct the verified report from the two completed local archives. It does not call USAspending.

```sh
.venv/bin/python -m orchestration.pipeline --old 20261128T075845Z-ef7a866c9702 --new 20261212T210924Z-4b1c00a0ad31 --month 2026-11 --cohort nasa-fy2025-v1 --metric net_obligations_v1
```

The old and new arguments identify source observations. Month, frozen cohort and metric are required once and apply to both observations. The same source may be selected twice for a zero-change check. The pipeline rejects unsupported versions, reversed observation order and incomplete snapshots.

### Optional live collection

Only use the following command when a new observation is wanted. It selects the newly created source as the second observation. This live command was not used for Milestone 6 verification.

```sh
.venv/bin/python -m orchestration.pipeline --old 20261128T075845Z-ef7a866c9702 --refresh --month 2026-11 --cohort nasa-fy2025-v1 --metric net_obligations_v1
```

## What runs

1. **Collection** selects a saved run, starts one refresh of the existing frozen IDs or resumes a specified refresh. Live collection uses the original lock, cooldown guard, checkpoint files, network safeguards and retry budget. Dagster retries are zero.
2. **Validation** checks completion, frozen cohort identity, archived response hashes, membership, pagination, transaction keys and API counts for both sources before any warehouse write.
3. **Warehouse** loads one private DuckDB database per distinct selected source. Each observation has its own database because the existing dbt tests require exactly one run.
4. **dbt checks** runs the existing warehouse build and tests for each database with its own profile, target directory and build log. Failed, skipped or incomplete checks block comparison.
5. **Comparison** applies the Milestone 5 SQL to the validated records. Both monthly counts and totals must agree with the dbt marts. Publication requires verified status, including zero residual.
6. **Publication** closes writers and checks for leftover DuckDB write-ahead logs. The new databases become read-only. Only after Dagster succeeds does the command atomically replace one local pointer, `.local/pipeline/current.json`. A project-local writer lock prevents two pipeline executions from overlapping.

## Read the report and logs

The printed execution path includes a Dagster UUID. It differs from the source IDs, which start with a UTC date. Each invocation creates a new UUID even when it reuses both source IDs.

- `.local/pipeline/executions/<UUID>/execution.json` contains selections, stage status and times, errors, validated row counts, dbt counts, summary and output locations. A ready execution is eligible for reading. The current pointer determines which execution is published.
- `.local/pipeline/executions/<UUID>/<source ID>/build.log` and `target/run_results.json` contain dbt details. Dagster events are emitted to the terminal.
- Read the pointer once and use the paths from that single version. Existing readers may finish on the old files. A later reader sees the replacement. Previous versions and failed work directories remain on disk and consume space. Paths are absolute, so replay after moving the checkout.

```sh
python - <<'PY'
import json, duckdb
from pathlib import Path
current = json.loads(Path(".local/pipeline/current.json").read_text())
print(current["dagster_run_id"], current["old_run"], current["new_run"])
with duckdb.connect(current["outputs"]["comparison"], read_only=True) as db:
    print(db.sql("select old_total,new_total,difference,explained,residual,status from comparison_summary").fetchone())
PY
```

## Recovery and shutdown

- To stop a running command, press Ctrl-C. Wait for the process to exit. The operating system releases the writer lock. A hard kill may leave a stage marked running in its private directory. Read the source manifest before deciding whether to resume.
- For an interrupted refresh, copy the **new source ID** from the execution log or collector manifest. Wait until any UTC `resume_after` deadline. Enter that ID when prompted below. Reusing the source ID keeps completed work. The collector checks cooldowns before opening another session. Do not launch a fresh collection as a retry.

```sh
printf 'Incomplete refresh source ID? '
read -r SOURCE_ID
.venv/bin/python -m orchestration.pipeline --old 20261128T075845Z-ef7a866c9702 --resume "$SOURCE_ID" --month 2026-11 --cohort nasa-fy2025-v1 --metric net_obligations_v1
```

- For a completed collection followed by a warehouse, dbt or publication error, inspect the failed stage and fix its cause. Repeat the offline command with the completed source ID after `--new`. This rebuilds private files without issuing collection requests. If evidence validation fails, investigate the original archive and use a verified intact source. Never edit a stored manifest to force completion.
- For a lock conflict, let the active writer finish. Keep the lock file in place. After the command exits, run `deactivate` to leave the virtual environment. There is no background scheduler to stop.

## Offline verification on December 12, 2026

```sh
.venv/bin/python -m unittest discover -s tests -v
```

All 18 tests passed with the local archives present. Dagster prints error events for the deliberately failed executions. The final unittest result distinguishes these expected failures from a regression. The four [pipeline integration tests](../tests/test_pipeline.py) require the two saved archives and skip when either is missing.

- A simulated interrupt stopped collection and blocked validation. A second Dagster execution reopened the same disposable source ID and created a second session. The existing ingestion test separately completed checkpoint recovery without redownloading accepted responses. Cooldown tests covered premature and eligible resume.
- Loading the completed refresh twice into the same test database left one ingestion run, 200 awards and 999 unique transactions.
- A simulated response hash mismatch blocked warehouse loading. A deliberately failing SQL test in a temporary dbt project blocked comparison. The published pointer stayed byte-for-byte identical and the original database hashes were unchanged.
- A second writer was refused. An unsupported metric failed explicitly. A successful replay switched the pointer while an existing read-only connection continued reading the earlier version. The comparison database contained 1,987 unique source-run, award and transaction keys.

The final local replay used Dagster execution `cb9199d2-48df-4246-a42a-c459d365ca72`. Both source warehouses passed 12 model builds and 12 tests each. Reopening all three published databases read-only confirmed the following November 2026 results for `nasa-fy2025-v1` and `net_obligations_v1`.

| Saved observation | November actions | Net obligations |
|---|---:|---:|
| 20261128T075845Z-ef7a866c9702 | 12 | $1,650,181.21 |
| 20261212T210924Z-4b1c00a0ad31 | 13 | $2,207,436.64 |

The difference and explained sum were both **+$557,255.43**. Residual was **$0.00** and status was verified. The baseline started November 28 and retrieved the histories December 1. See [Milestone 5](milestone-5.md) for the source evidence. No new live observation was collected.
