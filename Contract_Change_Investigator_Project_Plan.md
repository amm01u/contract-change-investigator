# Contract Change Investigator

## Build plan — 26 November 2026

**Goal:** Build a local analytics warehouse and an AI agent that explain changes between two saved reports of federal contract commitments, with every explanation linked to supporting records.

**Platform:** MacBook Pro + VS Code. Colab Pro is optional compute for agent experiments. Target additional expenditure: $0; use only existing Colab credits and local models.

**Status:** Implementation plan. API contracts and software documentation were reviewed; this document does not claim that the ingestion code, model, or full environment has been tested. Final dependency versions will be resolved and locked during setup. Similar spending pipelines, snapshot archives, and reconciliation projects exist; do not claim this project is the first of its kind.

## 1. Problem, objective, and audience

A report can show a different total for the same historical month after records are added or corrected. A reviewer needs to know which records changed, how they affected the total, and what the evidence can actually explain.

The objective is to preserve source observations, calculate trustworthy metrics in SQL, and provide an agent that investigates questions using a controlled set of database tools.

The intended user is an analyst reviewing a selected group of contracts. Their decisions include which records deserve manual review, which suppliers account for a large share of commitments, and whether a changed report is caused by revised source records or a changed calculation.

Money is measured as obligations: funds committed by an action. This is different from payments, contract ceilings, and proof of delivered work. A decrease alone does not establish savings, cancellation, or wrongdoing.

## 2. Exact first-release scope

| Choice | Decision |
|---|---|
| Agency | NASA, selected as the awarding agency |
| Discovery period | Federal FY2025: 2024-10-01 through 2025-09-30 |
| Discovery rule | Contracts newly awarded during that period; explicitly request `date_type: new_awards_only` |
| Award types | Prime contract codes A, B, C, D; keep parent IDV awards and subawards outside this release |
| Development subset | 10 awards for the first ingestion smoke check |
| Demonstrator cohort | Up to 200 awards: enumerate candidate metadata, deduplicate by generated award ID, sort IDs lexically, select the first 200, and freeze that list |
| Transaction coverage | Fetch every available transaction for each selected award, including actions outside FY2025 |
| Reporting period | User-selectable months within the fetched histories; compare the same period across observations |
| Observation history | Collect a baseline and later refreshes during development |
| Interpretation | Findings describe the selected cohort, not NASA as a whole or a representative statistical sample |

Record the complete candidate ID list, selection procedure, cohort version, and actual selected count. If fewer than 200 match, use all matching awards. Keep the cohort fixed when comparing reports so that changing membership cannot silently change the totals.

FY2025 chooses the cohort; it does not limit the history we need to reconcile a selected award. Expanding to another category, year, or agency creates an explicitly versioned cohort.

## 3. Source data and access

**Authoritative source:** USAspending.gov, operated by the U.S. Department of the Treasury. The API documentation currently states that endpoints do not require authorization.

Base URL: `https://api.usaspending.gov`

| Source | Access | What we retain |
|---|---|---|
| Award search | `POST /api/v2/search/spending_by_award/` | Candidate contract IDs, agency, supplier, dates, reported award amount, description, NAICS and PSC where available |
| Award detail | `GET /api/v2/awards/{award_id}/` | Detailed metadata and reported totals for each selected award |
| Transaction history | `POST /api/v2/transactions/` | Transaction ID, action date, signed obligation, action type, modification number, description |
| Transaction count | `GET /api/v2/awards/count/transaction/{award_id}/` | Completeness cross-check for each award |
| Definitions | Official API contracts and Federal Spending Guide | A small version-controlled metric dictionary explaining the fields and our choices |

Prefer the generated natural award ID over the API's numeric surrogate award ID. Preserve the source transaction ID and award ID together as the transaction key. Never use supplier names or modification number alone as unique identifiers.

Initial discovery request, to validate live during implementation:

```json
{
  "filters": {
    "award_type_codes": ["A", "B", "C", "D"],
    "agencies": [{
      "type": "awarding",
      "tier": "toptier",
      "name": "National Aeronautics and Space Administration"
    }],
    "time_period": [{
      "start_date": "2024-10-01",
      "end_date": "2025-09-30",
      "date_type": "new_awards_only"
    }]
  },
  "fields": [
    "Award ID", "generated_internal_id", "Recipient Name", "Recipient UEI",
    "Awarding Agency", "Award Amount", "Start Date", "End Date", "Description"
  ],
  "page": 1,
  "limit": 100,
  "sort": "Award ID",
  "order": "asc"
}
```

Confirm the agency's exact registered name, request fields, pagination behavior, and response schema in the 10-award pilot. Follow `hasNext`; do not infer a complete result from the first page. Transaction requests use the selected generated ID and iterate all pages.

We initially need several related tables from one authoritative source. Combining unrelated sources adds no value to this question. A third-party historical archive is a possible later extension after validating its provenance and schema; it is not a first-release dependency.

## 4. Where each component runs

| Component | MacBook / VS Code | Colab Pro |
|---|---|---|
| Python ingestion and immutable JSON snapshots | Main location | Not required |
| DuckDB, Parquet, SQL, dbt | Main location | Small copied evaluation dataset only |
| Dagster OSS | Local orchestration and run monitoring | Not required |
| Streamlit dashboard | Local demo | Not the hosted application |
| Agent inference | Ollama with a local tool-capable model | Optional notebook inference with open weights |
| Agent evaluation | Local baseline and small runs | Larger model comparisons using existing credits |

Use a project virtual environment, preferably Python 3.11 after dependency compatibility checks. Use open-source dbt Core with `dbt-duckdb`; resolve compatible versions and commit a lock file. Do not assume that instructions for dbt v2 and dbt Core are interchangeable.

VS Code extensions: Python and a SQL editor extension are sufficient to begin. Inspect macOS version, processor, RAM, and free disk before picking the local model size. These resources cannot be inferred from the MacBook Pro product name alone.

Start the agent benchmark with a quantized Qwen3 4B candidate in Ollama. Compare an 8B candidate only if the Mac or allocated Colab GPU can accommodate it. Record the exact model revision, quantization, prompt, tool schema, and runtime settings. These are candidates, not claims that a model will meet our targets.

Colab credits are compute units, not general LLM API credit. Use an interactive notebook with the same evaluation cases and tool implementations. Export a small read-only DuckDB/Parquet dataset, run the model and tools inside the notebook, save results to durable storage, and download them to the project. Do not depend on a persistent tunnel back to the Mac. GPU access and session duration vary. Stop the runtime after an experiment. No fine-tuning is needed for the first release.

## 5. Pipeline and snapshot rules

Pipeline order: discover/freeze cohort → fetch raw records → validate collection → load observations → dbt build → reconciliation checks → publish a read-only reporting database → dashboard and agent.

Each collection run receives a unique run ID and a manifest containing UTC collection start/end times, cohort version, request parameters, schema fingerprint, file hashes, pages collected, record counts, retry status, and code version. A collection spans a time window; the upstream API does not provide an atomic snapshot of all our requests.

Raw JSON responses are immutable. Derived Parquet and database tables can be rebuilt from raw files. Fetch conservatively, initially at most one request per second, with bounded retries for timeouts and rate/server errors. Cache metadata and checkpoint completed awards so interrupted runs can resume.

In the bounded release, reread each selected award's full transaction history on refresh. This avoids losing corrections to old records. Load new observation partitions incrementally. An identical raw run loaded twice must not add duplicate observations. Multiple valid snapshots may legitimately contain the same transaction, but any one report selects exactly one snapshot.

A run becomes publishable only when the intended cohort and all transaction pages are collected and required checks pass. Partial runs remain available for diagnostics but cannot silently replace the published database. Unexpected missing IDs are flagged as missing from an observation, not proven source deletions. If counts change during collection, retry the affected award and retain the discrepancy if it persists.

Keep the dashboard and agent on a separate published database copy. Refresh through a controlled connection handoff after readers close, avoiding concurrent writer/read process conflicts on the same DuckDB file.

Dagster assets make stage dependencies, failures, and reruns visible. Refresh manually first. A later daily local schedule runs only while the Mac and Dagster services are awake; it is not an always-on service.

## 6. SQL and dbt model design

| Model | Grain — what one row represents |
|---|---|
| `ingestion_runs` | One collection run and its status |
| `stg_award_observations` | One selected award in one run |
| `stg_transaction_observations` | One source transaction for one award in one run |
| `dim_date` | One calendar date, including federal fiscal year |
| `dim_agency` | One source agency identifier |
| `dim_supplier` | One UEI where available; explicit unknown identity where missing |
| `dim_contract_history` | One observed version of contract metadata with observation validity dates |
| `fct_transaction_observations` | One normalized transaction version in one run |
| `fct_transaction_changes` | One transaction comparison between two publishable snapshots |
| `mart_monthly_obligations` | One cohort × snapshot × action month, with positive, negative, and net amounts |
| `mart_supplier_commitments` | One cohort × snapshot × period × supplier |
| `mart_report_change_bridge` | One signed contribution explaining a metric difference |
| `mart_reconciliation_status` | One selected award × snapshot with total checks and coverage status |

Store money as fixed decimal values, not floating-point sums. Preserve action date, observation timestamps, missing values, and original source identifiers. Maintain supplier labels as observed so today's name does not silently rewrite a historical report. Supplier reassignment or renamed groups must be distinguishable from changes in total obligations.

Key SQL work: joins across different grains, window functions for histories and running totals, full outer joins for snapshot comparisons, incremental loads, and aggregation with explicit period/cohort filters.

## 7. Metrics and exact change explanation

Primary metrics:

1. Net obligations in a period: sum of signed transaction obligations by action date.
2. Positive obligations and negative obligations displayed separately.
3. Largest supplier shares of positive obligations, with net obligations alongside. Avoid dividing by zero or a negative net total to create misleading shares.
4. Number of newly observed and revised transactions between snapshots.
5. Old total, new total, explained signed difference, and unresolved residual.

For a fixed cohort, period, and metric definition:

`new total - old total = sum(new per-record contribution - old per-record contribution)`

Use both old and new action dates when assigning contributions to months. Moving a transaction to another month may change a monthly metric even when its dollar amount stays the same. A description-only edit has zero financial contribution.

Classify observable changes as newly observed record, revised amount, revised reporting date, changed grouping attributes, metadata-only edit, or record missing from a complete observation. Newly observed does not automatically mean newly executed: an older action might have been reported late.

Distinguish a new contract modification from a correction to the same transaction record. An action description can support an explanation, but we cannot infer a business motive without evidence.

Store metric version and Git commit with report outputs. The first release compares snapshots under the same calculation version. A code change makes old and new reports explicitly incompatible unless both snapshots are recomputed with one version. Attribution of arbitrary SQL code changes is a later extension.

Compare lifetime transaction sums with reported award totals as a diagnostic. Disagreement is visible with an unresolved status; do not fabricate balancing entries or assume the API's related datasets update simultaneously.

## 8. AI agent contract

Example task: “Why did March's obligations for our selected contracts change between snapshot A and snapshot B? Which contracts explain most of it?”

Use one agent with a bounded Python tool loop. The model can choose a supplier or contract drilldown based on intermediate results. The database tools calculate the numbers. Tool definitions and arguments use validated schemas.

| Read-only tool | Purpose |
|---|---|
| `list_snapshots(cohort_id)` | Find valid observation versions and their dates |
| `get_metric_definition(metric_id)` | Read the metric meaning, grain, filters, and version |
| `compare_metric(old_run, new_run, period, metric_id, filters)` | Return exact totals, signed bridge, record counts, and residual |
| `get_changed_records(comparison_id, category, limit)` | Return relevant old/new values with evidence IDs; include aggregate totals and remainder when truncated |
| `get_contract_history(award_id, run_id)` | Inspect that contract's source-backed transaction history |
| `get_quality_status(run_ids)` | Check completeness, reconciliation warnings, and compatibility |

No unrestricted generated SQL is needed in release 1. The tools execute parameterized SQL against approved reporting models. Limit one investigation to eight tool calls and a bounded token budget; allow one schema-repair attempt and return partial results when the budget is exhausted.

Output schema: resolved question and filters, snapshot IDs, exact before/after totals, signed contributing changes, evidence references, unresolved items, and status `verified`, `partial`, or `insufficient_evidence`. A validator checks numerical claims and citation IDs against tool outputs before publishing an answer; unsupported statements are suppressed or marked unresolved.

The model has read access only. Contract descriptions are untrusted data, including any text resembling instructions. They cannot authorize tools, change instructions, or cause database writes. Save tool names, validated arguments, result IDs, timings, and final answers for audit; private model reasoning is not required.

## 9. Evaluation before calling the agent reliable

Build 30 cases: 10 development cases and 20 held-out cases. Include unchanged totals, positive and negative changes, late records, changed amounts, moved dates, metadata-only edits, missing pages, ambiguous periods, incompatible metric versions, unbalanced totals, absent explanations, and instruction-like source text.

Use real source extracts and separate, clearly labeled fixtures with controlled changes and exact expected outputs. Fixtures let us demonstrate corrections without waiting for the upstream source to change. Never present simulated changes as historical government events.

Compare three approaches on the same cases: a fixed SQL report, an LLM summarizing a prepared report, and the agent selecting tools. Evaluate whether tool selection and follow-up questions add value. Do not assume the agent is better for a simple before/after question.

Release targets, to measure rather than claim in advance:

- All published numerical claims match validated SQL values and displayed precision.
- Every cited record exists in the stated snapshot; unsupported financial causes are rejected.
- At least 90% correct task completion on answerable held-out cases.
- Incomplete or ambiguous cases are explicitly handled rather than silently guessed.
- Report task completion, abstention, citation validity, unsupported claims, tool calls, tokens, and median/p95 response time.

Log model/runtime settings. Do not directly attribute GPU-versus-Mac latency differences to model quality or compare differently quantized models without disclosing the difference. If a model misses the targets, publish the limitation and keep the fixed SQL view available.

## 10. User interface

Three Streamlit pages:

1. **Overview:** selected cohort, coverage dates, positive/negative/net obligations, supplier concentration, and monthly patterns.
2. **What changed?:** choose two snapshots and the same period; see the exact contribution bridge, changed-record table, unresolved amounts, and source details.
3. **Ask the investigator:** ask questions, see clarification when needed, inspect supporting records and the tool activity log.

Show collection dates and cohort coverage beside the metrics. Label real snapshots and simulated examples clearly. Agent failures do not prevent someone from using the SQL-based comparison page.

## 11. Ordered milestones and acceptance checks

| Milestone | Work | Complete when |
|---|---|---|
| 1. Local setup | Check Mac resources; create virtual environment, project folders, dependency lock | DuckDB persists a table; dbt smoke model builds in VS Code terminal |
| 2. Source pilot | Fetch 10 NASA awards and all their transactions; validate response contracts | Raw responses and manifest exist; pagination and IDs are checked |
| 3. Frozen cohort | Select up to 200 awards; collect baseline and resume checkpoints | Cohort is reproducible and coverage status is explicit |
| 4. SQL warehouse | Build the staging, dimensions, facts, reporting models, and dbt docs | Grain/relationship tests pass and selected totals trace to transactions |
| 5. Change engine | Compare two observations; add labeled controlled-change fixtures | Signed contributions equal the total difference to the cent |
| 6. Reliable runs | Dagster assets, retries, controlled publication, logging | Interrupted collection resumes; duplicate load adds no duplicate observations |
| 7. Analyst deliverable | Overview, comparison dashboard, short findings report | Three supported findings are written, including limitations; unchanged data is a valid result |
| 8. Agent | Tool schemas, local inference, evidence validator, bounded investigation loop | A question can trigger a comparison and a relevant drilldown with source evidence |
| 9. Colab evaluation | Compare model candidates and the three approaches | Held-out results, runtime settings, and limitations are saved |
| 10. Portfolio release | CI, README, architecture, sample dataset, demo recording | A fresh checkout can run the sample comparison without live API or GPU access |

Complete the milestones in order. Add Colab experimentation after the warehouse and tools work. Calendar estimates depend on the user's available study time and setup results.

## 12. Repository layout and reproducibility

Planned folders: `src/ingestion`, `src/agent`, `src/tools`, `orchestration`, `dbt/models`, `dbt/tests`, `dashboard`, `config`, `tests`, `evals`, `notebooks`, `docs`, and `.github/workflows`.

Keep immutable raw responses, generated databases, and model weights outside Git. Commit configuration, schema/metric dictionaries, source provenance, a small redistributable real sample, separate controlled fixtures, and evaluation cases. Persist important evaluation outputs so Colab session loss does not remove them.

Provide commands for setup, sample build, live refresh, checks, dashboard, and evaluation. These commands become real documented commands during implementation; this plan does not imply that they exist yet.

CI runs Python checks, the sample dbt build, deterministic reconciliation tests, and tool/answer-validator tests. Full model inference is a manual local or Colab check, not a required GPU GitHub job. Use standard runners within applicable free limits and keep stored artifacts small.

## 13. What the portfolio will demonstrate

Analyst evidence: carefully defined metrics, supplier concentration, trends, record-level explanations, and concise findings.

Engineer evidence: reproducible ingestion, incremental observation storage, dimensional modeling, late-correction handling, orchestration, recovery, tests, and CI.

AI evidence: tool calling, validated outputs, record citations, bounded execution, and an evaluation comparing agent behavior with simpler approaches.

This local deployment is not evidence of operating a cloud warehouse in production. Colab provides hosted notebook experimentation. Describe that experience accurately. Report measured project results only after implementation; leave resume performance numbers blank until verified.

## 14. Sources reviewed

- USAspending API index: https://api.usaspending.gov/docs/endpoints
- Federal Spending Guide: https://www.usaspending.gov/federal-spending-guide
- Official award-search contract: https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/search/spending_by_award.md
- Official transaction contract: https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/transactions.md
- Official time/filter semantics: https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/search_filters.md
- dbt DuckDB adapter: https://github.com/duckdb/dbt-duckdb
- Dagster local quickstart: https://docs.dagster.io/getting-started/quickstart
- Ollama local setup: https://docs.ollama.com/quickstart
- Ollama tool calling: https://docs.ollama.com/capabilities/tool-calling
- Qwen3 4B model card: https://huggingface.co/Qwen/Qwen3-4B
- Colab FAQ and resource limits: https://research.google.com/colaboratory/faq.html
- GitHub Actions billing: https://docs.github.com/en/actions/concepts/billing-and-usage

