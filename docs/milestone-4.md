# Milestone 4 — Baseline SQL warehouse

The warehouse turns the saved NASA baseline into queryable tables. The loader verifies the archived response hashes, frozen cohort, accepted detail and history files, page sequence, and API counts before writing to DuckDB. It records the manifest and cohort hashes, run and response-window timestamps, and each record's response path and retrieval time. A transaction also carries its source page and one-based row position.

## Build and verify locally

Run from the project root with the existing environment:

```sh
.venv/bin/python -m src.warehouse.load_baseline
(cd dbt && ../.venv/bin/dbt build --profiles-dir . --target warehouse --exclude smoke_check)
(cd dbt && ../.venv/bin/dbt docs generate --profiles-dir . --target warehouse)
```

The loader selects the single completed baseline for `nasa-fy2025-v1` from the manifests. It reads local files only and replaces the same run's landing rows in one DuckDB transaction. Primary keys enforce uniqueness. The landing rows are rebuilt from source on every load. The original raw responses remain the evidence for the warehouse.

| File or directory | Role |
| --- | --- |
| `src/warehouse/load_baseline.py` | Validates and loads the baseline into three landing tables. |
| `.local/warehouse.duckdb` | Local database for the baseline, separate from the Milestone 1 smoke database. |
| `dbt/models/warehouse/` | SQL views and schema descriptions for the baseline. |
| `dbt/macros/obligation_totals.sql` | Gives the contract, monthly, and supplier reports the same missing-value and sign rules. |
| `dbt/tests/warehouse/` | Checks baseline counts, keys, dimension relationships, join preservation, report sums, and missing values. |
| `dbt/target/` | Generated dbt manifest, catalog, and documentation site files. |

To browse the generated model documentation and lineage locally, run the following and open the address it prints.

```sh
(cd dbt && ../.venv/bin/dbt docs serve --profiles-dir . --target warehouse --host 127.0.0.1 --no-browser)
```

## Model grains and verified row counts

| Model | What one row means | Rows |
| --- | --- | ---: |
| `ingestion_runs` | One accepted baseline run | 1 |
| `stg_award_observations` | One selected generated award ID in the run | 200 |
| `stg_transaction_observations` | One source transaction ID for one selected award in the run | 988 |
| `dim_agency` | One top-tier awarding agency code in the run and cohort | 1 |
| `dim_date` | One calendar date in the inclusive span of observed action dates | 774 |
| `dim_supplier` | One supplier key in the run and cohort, using UEI or an explicit unknown bucket | 90 |
| `dim_contract_history` | One award metadata observation per award and run, starting at detail retrieval | 200 |
| `fct_transaction_observations` | One transaction observation enriched with its calendar, agency, and observed supplier attributes | 988 |
| `mart_contract_obligations` | One lifetime summary per selected award, cohort, and run | 200 |
| `mart_monthly_obligations` | One observed action month per cohort and run | 26 |
| `mart_supplier_commitments` | One supplier with observed transactions per cohort, run, and lifetime period | 90 |
| `mart_reconciliation_status` | One lifetime reconciliation per selected award, cohort, and run | 200 |

Dollar values are stored as fixed `DECIMAL(24,2)` at the source-record level. The loader rejects values that would require rounding. Lifetime means all action dates in the saved histories. The 988 transactions span October 15, 2024 through November 27, 2026, and 435 fall outside FY2025. A supplier's share uses the cohort's known **positive** obligations as the denominator and is rounded to 12 places. Award-level supplier names stay available as observed.

## Actual financial and verification results

| Metric | Value |
| --- | ---: |
| Positive obligations | $366,246,970.49 across 719 transactions |
| Zero obligations | $0.00 across 208 transactions |
| Negative obligations | −$11,004,141.35 across 61 transactions |
| Net transaction obligations | $355,242,829.14 |
| Sum of reported award obligations | $355,242,829.14 |
| Reconciliation | 200 matched, 0 discrepancies, $0.00 net difference |
| Missing obligations | 0 transaction amounts and 0 reported award amounts |

The reconciliation model shows the known transaction sum minus the reported award amount, alongside a status that identifies incomplete amounts or mismatches. A null amount remains visible in staging and in each report's missing-amount count. Sums describe known amounts and stay null when all amounts are missing. The baseline contains no null amounts, so a synthetic dbt test verifies the distinction between missing and zero.

Reloading preserved every landing row and value across the 1 run, 200 awards, and 988 transactions. The warehouse build produced 12 views and passed all 12 dbt tests. The fact comparison checks full row multiplicity and signed values against staging. The monthly check independently groups staging by action month under the same cohort and run filters. The documentation catalog contains all 12 warehouse models and three landing sources.

## Interview example using a real SQL model

```sql
select action_month, transaction_count, missing_amount_count,
       positive_obligations, negative_obligations, net_obligations
from main.mart_monthly_obligations
where cohort_version = 'nasa-fy2025-v1'
  and run_id = '20261128T075845Z-ef7a866c9702'
  and action_month = date '2025-09-01';
```

| action_month | transaction_count | missing_amount_count | positive_obligations | negative_obligations | net_obligations |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2025-09-01 | 117 | 0 | 86,934,428.05 | −178,251.52 | 86,756,176.53 |

“I grouped the contract actions by the month they happened and kept increases and decreases separate. In September 2025, the cohort had 117 actions. They added $86.93 million and reduced commitments by $178,251.52, for a net increase of $86,756,176.53. I checked the model against the underlying transactions using the same cohort and run filters.”
