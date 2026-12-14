# Milestone 5 — Snapshot comparison

Run from the project root. The existing environment and dependency lock suffice. The first command rebuilt all 12 Milestone 4 views and passed all 12 tests before development. The other commands run offline from saved archives.

```sh
(cd dbt && DBT_SEND_ANONYMOUS_USAGE_STATS=false ../.venv/bin/dbt build --profiles-dir . --target warehouse --exclude smoke_check)
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m src.warehouse.compare 20261128T075845Z-ef7a866c9702 20261128T075845Z-ef7a866c9702 2025-09
.venv/bin/python -m src.warehouse.compare 20261128T075845Z-ef7a866c9702 20261212T202522Z-04a2dae6a800 2025-09
```

The last two commands take old run ID, new run ID and one shared YYYY-MM calendar month. Both sides are recomputed under the same SQL and the only supported definition, `--metric net_obligations_v1`. It sums signed obligations by action date in that month, including negative actions. An empty month sums to zero. Separate period arguments and unsupported definitions are rejected. These are obligations for a selected cohort, neither payments nor NASA-wide totals.

## Collection and validation

The one refresh used `.venv/bin/python -m src.ingestion.nasa_cohort refresh`. Sandbox DNS failed before the first award completed. With network access the same collection resumed using `.venv/bin/python -m src.ingestion.nasa_cohort resume 20261212T202522Z-04a2dae6a800`. These are historical commands. A fresh invocation of refresh creates another run. The collector used the existing 200 selected IDs without discovery. Each observation spans a window of API responses and is not atomic.

`src/warehouse/compare.py` accepts completed baseline and refresh manifests for the frozen baseline version and SHA-256. It checks membership and chronology and reuses the Milestone 4 archive, hash, pagination, count and cent checks. During collection the CLI rejected the unfinished refresh. It checks per-award counts, matched row counts and unique composite keys before commit. Changed manifests for previously loaded IDs fail. Loading replaces only the selected run partitions in a transaction. A failed comparison leaves the previous committed output intact, so check the run IDs before reading it.

## SQL outputs

`src/warehouse/compare.sql` runs directly in DuckDB to keep the baseline-only dbt project and database separate. The local file `.local/comparison.duckdb` keeps validated landing partitions and the latest successful comparison. Rerun the command to reproduce another month. The comparison records the metric version, SQL hash, cohort identity, data kind and Git HEAD when available. This workspace has no Git metadata, so git_commit is null.

- `landing.ingestion_runs` retains the manifest paths, checksums and observation windows.
- `award_checks` compares lifetime transaction sums with reported award obligations. A discrepancy or missing amount makes the report partial.
- `fct_transaction_changes` full joins the two histories on award ID and transaction ID. The prior and current_record structs retain amounts, dates, descriptions, supplier and agency attributes, observation times, source files, hashes, pages and rows. Flags can overlap. Grouping reflects observed award metadata. A change to that metadata may affect many transactions. Newly observed actions could be late reports. Absence does not establish deletion. No business motive is inferred.
- `mart_report_change_bridge` keeps one row per key, including unchanged and out-of-month rows. Absent or out-of-month sides contribute zero. Unknown in-month amounts stay null. Contribution equals new minus old. Supplier changes can redistribute amounts without changing the cohort total.
- `comparison_summary` independently recomputes monthly totals from landing using half-open date bounds and checks both bridge sums. Residual equals difference minus explained. Explained sums known deltas only. Unknown in-month amounts leave the affected total and residual unknown and the report partial. Added, missing and revised counts cover full histories. Verification covers arithmetic and completeness, not the cause of changes.

Inspect evidence from the last comparison with this command.

```sh
.venv/bin/python - <<'PY'
import duckdb
with duckdb.connect(".local/comparison.duckdb", read_only=True) as db:
    print(db.sql("select * from comparison_summary").fetchall())
    for row in db.sql("""
        select award_id, transaction_id, old_contribution, new_contribution, contribution,
               prior.source_file, prior.source_row, current_record.source_file,
               current_record.source_row, uncertainty
        from mart_report_change_bridge
        where (prior.in_period or current_record.in_period)
          and (newly_observed or missing_in_new or amount_changed or date_changed
               or grouping_changed or metadata_changed)
        order by abs(contribution) desc, award_id, transaction_id
    """).fetchall():
        print(row)
PY
```

## Controlled example — September 2025

Synthetic data from `tests/fixtures/controlled_changes.csv` runs in memory through the same SQL. These are invented records. The tests also exercise identical observations, both adjacent months, incomplete coverage, missing amounts, incompatible inputs and repeat loads. Three comparisons leave exactly 14 landing transactions across the two runs.

| Award / transaction | Observed change | Old month USD | New month USD | Signed USD |
|---|---|---:|---:|---:|
| A / correct | Amount revised | 10.10 | 12.35 | +2.25 |
| A / enter | Aug 31 to Sep 1 | 0.00 | 20.00 | +20.00 |
| A / exit | Sep 30 to Oct 1 | 30.00 | 0.00 | −30.00 |
| A / edit | Description only | 40.00 | 40.00 | 0.00 |
| A / absent | Missing negative action | −5.00 | 0.00 | +5.00 |
| A / positive | Newly observed | 0.00 | 8.00 | +8.00 |
| A / zero | Newly observed | 0.00 | 0.00 | 0.00 |
| A / negative | Newly observed | 0.00 | −3.00 | −3.00 |
| B / correct | Supplier T to U | 2.00 | 2.00 | 0.00 |
| **Total** | **Residual $0.00** | **77.10** | **79.35** | **+2.25** |

## Live archive results

The November 28 baseline compared with itself for September 2025 matched 988 distinct keys. Both sides had 117 in-month actions totaling $86,756,176.53. Difference, explained change and residual were all $0.00.

The December 12 refresh completed all 200 awards with 999 transactions and no unresolved awards. Across full histories there were 11 newly observed keys, six revised keys and none missing. A second September comparison retained exactly 988 baseline and 999 refresh transactions. Both comparisons returned 117 versus 118 September actions, unchanged dollars and zero residual. The newly observed September 22 action on 80AFRC25FA054 (P00002) carried $0.00. A metadata edit on 80AFRC25FA037 (P00001) left $86,413.37 unchanged.

### Live November 2026 comparison

```sh
.venv/bin/python -m src.warehouse.compare 20261128T075845Z-ef7a866c9702 20261212T202522Z-04a2dae6a800 2026-11
```

The December 1 responses from the November 28 run had 12 November actions totaling $1,650,181.21. The December 12 observation had 13 totaling $2,207,436.64. The verified difference and explained sum were both **+$557,255.43**, with $0.00 residual and no lifetime warnings.

The only nonzero contribution was a newly observed November 30 action on award `CONT_AWD_80AFRC25FA053_8000_80AFRC24DA008_8000`, transaction `CONT_TX_8000_8000_80AFRC25FA053_P00004_80AFRC24DA008_0`, refresh page 1, row 5. Its baseline contribution was zero because the key was absent. The baseline started November 28, but successful responses were collected December 1. The evidence does not establish late reporting or a correction.

## Live refresh with collector safeguards — December 12, 2026

No saved cooldown was active before collection. The frozen file hash and all 200 selected IDs matched the original baseline. The documented refresh command created one new run. Three sandbox DNS failures occurred before any HTTP response. The following historical command resumed that same run with network access and restricted writes. The run is complete.

```sh
.venv/bin/python -m src.ingestion.nasa_cohort resume 20261212T210924Z-4b1c00a0ad31
```

The manifest (local `data/raw/nasa_cohort/20261212T210924Z-4b1c00a0ad31/manifest.json`) records both sessions with the updated collector hashes. Successful responses span 21:12:49–21:26:59 UTC. Before loading DuckDB, the audit checked every method and path against the selected IDs and the HTTPS origin `api.usaspending.gov:443`. There were 200 successful award detail GETs, 200 transaction history POSTs and 200 transaction count GETs. No discovery requests, redirects or rate-limit responses were recorded. The updated helper rejects redirects. Earlier manifests cannot establish whether redirects occurred.

All 600 archived response hashes matched. All 200 histories passed pagination and per-award API count checks. The 999 unique award and transaction ID pairs comprised 724 positive, 214 zero and 61 negative obligations. No awards remained unresolved. The previous refresh and baseline remain separate observations.

### Reproduce the November comparison offline

```sh
.venv/bin/python -m src.warehouse.compare 20261128T075845Z-ef7a866c9702 20261212T210924Z-4b1c00a0ad31 2026-11
```

Both sides use `nasa-fy2025-v1`, November 2026 action dates and `net_obligations_v1`.

| Measure | Original baseline | New safeguarded refresh |
|---|---:|---:|
| All history transactions | 988 | 999 |
| November transactions | 12 | 13 |
| November net obligations | $1,650,181.21 | $2,207,436.64 |

Across full histories there were 11 newly observed records, six metadata-only revisions and zero missing records. No existing amounts, dates or grouping attributes changed. November had one newly observed record, zero revisions and zero missing records. The other ten additions fell outside November. The six metadata edits contributed $0.00.

| November evidence | Old contribution | New contribution | Signed change |
|---|---:|---:|---:|
| 12 unchanged actions | $1,650,181.21 | $1,650,181.21 | $0.00 |
| 80AFRC25FA053 / P00004 | $0.00 | $557,255.43 | +$557,255.43 |

The [transaction page extract](../samples/real/later.json#L385) contains transaction `CONT_TX_8000_8000_80AFRC25FA053_P00004_80AFRC24DA008_0` at one-based row 5 for award `CONT_AWD_80AFRC25FA053_8000_80AFRC24DA008_8000`. The November 30 action date falls between the November 28 run start and December 1 response window. The old key was absent. This comparison cannot establish a reporting delay or business motive.

The independently computed difference and sum of signed contributions both equal **+$557,255.43**. The residual is **$0.00**, with no unresolved records or lifetime reconciliation warnings. Status was verified.

### Offline coverage checked separately

All 14 tests passed with `.venv/bin/python -B -m unittest discover -s tests -v`. Four comparison tests cover identical observations, signed and zero additions, corrections, both directions of date movement, supplier and metadata changes, missing keys, unknown amounts, incomplete inputs, incompatible cohorts and metric versions, invalid periods, exact reconciliation, composite keys and repeat loads. Three ingestion tests and seven safeguard tests also passed. The real baseline self-comparison above is a separate archive check.
