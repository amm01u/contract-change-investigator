# Contract Change Investigator

Why did a report for **the same month and the same contracts** change by **$557,255.43**? This local project helps an analyst trace a revised total to individual USAspending transactions. It keeps the original observations, compares signed obligations in SQL and shows which evidence supports each conclusion.

[Inspect the real sample](samples/README.md) · [Read three findings](docs/findings.md) · [Compare the approaches](docs/milestone-9.md) · [Three-minute walkthrough](docs/demo.md)

| November 2026 action month | Actions | Net obligations |
|---|---:|---:|
| Earlier responses, December 1 | 12 | $1,650,181.21 |
| Later responses, December 12 | 13 | $2,207,436.64 |
| **Explained difference** | **+1** | **+$557,255.43** |
| Unresolved residual | | $0.00 |

The [later extract](samples/real/later.json#L385) contains modification **P00004** on contract **80AFRC25FA053**, dated November 30. It was absent in the [earlier extract](samples/real/baseline.json#L332). The baseline run started November 28, but this contract's history was retrieved December 1. The records establish the arithmetic. They do not explain why the action was initially absent.

## Try the sample

The two small JSON files are readable directly. For the model-free SQL demo use Python 3.13 from the project root. Package installation needs a package index or locally cached wheels. After installation, the demo runs offline without USAspending, Ollama, model weights, a GPU or a published warehouse.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip check
python -m scripts.sample
```

The sample includes **13 contracts** with actions in November in either observation. It preserves both full available transaction histories for each of them. The SQL checks all 26 contract totals and both monthly totals, then verifies the supporting source row. The sample never replaces a full publication.

To exercise the dbt models, evidence checks, controlled failure tests and saved evaluation rollups locally, run the same checks as [CI](.github/workflows/offline.yml).

```sh
python -m unittest discover -s tests -v -k SampleTests -k ComparisonTests -k CohortTests -k CollectorNetworkTests -k EvaluationTests
python -m scripts.sample --dbt
python -m scripts.check_results
```

The dbt option builds two temporary warehouses and checks each against the expected month. The last command verifies frozen inputs and recomputes aggregate metrics from saved scores. It does not run a model or certify excluded archives. [Reproduction notes and file inventory](docs/milestone-10.md) describe the tested system and exact scope.

## How the project works

```mermaid
flowchart LR
    U[USAspending API] --> C[Frozen IDs and checkpointed collection]
    C --> R[Immutable responses and manifests]
    R --> V[Hash, page, count and key checks]
    V --> D[DuckDB and dbt per observation]
    D --> S[Signed SQL comparison]
    S --> P[Read-only publication]
    P --> W[Streamlit reports]
    P --> T[Six read-only tools]
    Q[Local Qwen3 planner] --> T
    T --> A[Evidence validator]
    A --> W
```

[Dagster](orchestration/pipeline.py) runs the live or saved-data path manually. A writer lock, separate build directories and an atomic publication pointer keep failed builds away from readers. The small sample enters at the warehouse step and uses the production [comparison SQL](src/warehouse/compare.sql).

- **Sources.** The [USAspending API](https://api.usaspending.gov/) supplies award search results, award details, transaction pages and independent transaction counts. The collector checks HTTPS destinations, refuses redirects and honors rate-limit cooldowns. Saved responses and manifests retain collection times, parameters and SHA-256 hashes. See [collector safeguards](docs/collector-safeguards.md) and [sample provenance](samples/README.md).
- **Cohort.** Discovery selected NASA as awarding agency, FY2025 new prime contracts of types A–D, October 1, 2024 through September 30, 2025. Of 5,049 distinct candidate IDs, the first 200 in lexical order were frozen. Full histories include dates outside that year. This selection is neither representative nor a measure of all NASA spending.
- **Warehouse.** [dbt models](dbt/models/warehouse) stage award and transaction observations, build date, agency, supplier and contract dimensions, and produce a transaction fact and four reporting marts. Tests check grain, relationships, transaction preservation, missing values and reconciliation.
- **Comparison.** Match the generated award ID and transaction ID across observations. Keep both versions, including their action dates. Classify additions, amount and date revisions, grouping changes, metadata edits and missing records. Source absence alone cannot establish deletion or late reporting.
- **Dashboard and optional investigator.** Streamlit reads one verified publication per rerun. The first two pages support reporting without inference. On the third page, a local Qwen3 4B model selects bounded read-only operations. SQL calculates amounts and a validator checks records and claims. No unrestricted SQL or shell tool is offered.

## Metric definitions

Obligations measure funds committed by actions. They are distinct from payments, delivery, savings and ceilings. Amounts are USD at cent precision.

| Metric | Calculation |
|---|---|
| Positive / negative obligations | Sum amounts above / below zero separately, retaining negative signs. Zero-dollar actions still count. |
| Monthly net, `net_obligations_v1` | Sum signed obligations by transaction action date for the selected cohort and observation. |
| Supplier share | Supplier positive obligations divided by all positive obligations in the same scope. A zero denominator gives no share. |
| Signed contribution | Later in-month amount minus earlier in-month amount. Absent and out-of-month sides contribute zero. An unknown in-month amount remains unresolved. |
| Residual | Later net minus earlier net minus the sum of explained contributions. No balancing entries. |
| Lifetime reconciliation | Compare each observed contract's full signed transaction sum with its reported award obligation and check the source count. |

## Run the full local application

The full app needs two complete 200-contract runs. It deliberately rejects the smaller sample as a production publication. Restore the frozen catalog with `python -m scripts.restore_cohort`. This verifies the included compressed catalog and refuses to replace a different file.

**With the original archives**, restore the two original run directories, including manifests, under `data/raw/nasa_cohort/`. Rebuild a separate local publication using the saved observations.

```sh
python -m orchestration.pipeline --old 20261128T075845Z-ef7a866c9702 --new 20261212T210924Z-4b1c00a0ad31 --month 2026-11 --cohort nasa-fy2025-v1 --metric net_obligations_v1
```

**Without those archives**, historical API responses cannot be recreated by querying today. Only if you want new live observations, restore the catalog first, then run `python -m src.ingestion.nasa_cohort baseline` once. On a later observation date use the following interactive command. Enter the completed baseline ID and a month in the fetched history. This path makes live requests. Keep the saved source ID on interruption and follow [recovery instructions](docs/milestone-6.md) before resuming.

```sh
printf 'Completed baseline ID? '
read -r BASELINE_ID
printf 'Action month (YYYY-MM)? '
read -r MONTH
python -m orchestration.pipeline --old "$BASELINE_ID" --refresh --month "$MONTH" --cohort nasa-fy2025-v1 --metric net_obligations_v1
```

Once a publication exists, start [Streamlit](docs/milestone-7.md).

```sh
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8517 --server.headless true --browser.gatherUsageStats false
```

Open [localhost](http://127.0.0.1:8517). For optional local inference follow [Ollama setup](docs/milestone-8.md). Stop Streamlit with Ctrl-C. If started, unload the model with `sh scripts/ollama-local.sh stop` and press Ctrl-C in its server terminal. Run `deactivate` to leave the environment. The manual pipeline exits after one run. There is no scheduler to stop.

## What did the model add?

One local comparison used 10 development questions and 20 held-out questions, including 14 answerable requests. [Inspect all 60 held-out outputs](evals/runs/held1/index.md).

| Held-out result | Fixed SQL | Report summarizer | Tool-selecting agent |
|---|---:|---:|---:|
| Overall, including clarification and abstention | 17/20 | 14/20 | **19/20** |
| Answerable tasks completed | 12/14 | 10/14 | **13/14** |
| Correct and fully verified | 11/14 | 10/14 | **10/14** |
| Shared tasks | **12/12** | 10/12 | **12/12** |
| Median latency across all 20 | **0.0205 s** | 4.3713 s | 7.8224 s |

Fixed SQL was much faster and matched the agent on every shared task. The agent found one modification outside the fixed report and missed another. Three partial answers fulfilled narrower requests. The summarizer copied amounts incorrectly three times and tried to certify missing evidence once. Validation withheld all four outputs. Rejection does not count as model correctness. The agent's dollar amounts come from SQL.

This single, small, correlated test set cannot establish statistical superiority or general reliability. Four cases stopped at shared application checks. The selection of contracts, non-atomic API windows and abbreviated public extract also limit interpretation. See the [evaluation protocol and limitations](docs/milestone-9.md), [portfolio description and résumé bullets](docs/portfolio.md) and [project plan](Contract_Change_Investigator_Project_Plan.md).

## Development checks

See [CI quality checks](docs/ci-quality.md) for development dependencies, local hook installation, verification results and the two required GitHub checks.
