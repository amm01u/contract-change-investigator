# Milestone 8 — Ask the investigator

One local model chooses a sequence of six read-only operations. The application calculates money in DuckDB, checks evidence, and renders a structured answer using approved fields. It never publishes the model's free-form text. The two earlier pages work independently of Ollama.

## Local setup

The development Mac has an Apple M4, 16 GiB physical memory, macOS 15.0 and 163 GiB of available disk at inspection. The macOS memory pressure utility reported 50% system-wide free memory at that moment. No Ollama application or CLI was found initially. The standalone binary and weights use about 3.1 GiB under the ignored project directory `.local/ollama/`. No global install, shell profile change, hosted inference or new Python packages were needed.

- Runtime [Ollama 0.40.22 for Darwin](https://github.com/ollama/ollama/releases/tag/v0.40.22) using Metal. See the official [macOS requirements](https://docs.ollama.com/macos).
- [Qwen3 4B](https://ollama.com/library/qwen3:4b), Q4_K_M, model digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. The client checks the tag and full digest before inference. A different revision requires review.
- [Project wrapper](../scripts/ollama-local.sh) sets a local home, cache, temporary directory, model directory and loopback address only in its child process. Cloud inference is disabled using the [official Ollama settings](https://docs.ollama.com/faq). Do not source the script.

The runtime and model are already present in this workspace. To reproduce the binary installation on another supported Mac, run this once from the project root.

```sh
mkdir -p .local/ollama/bin
curl -fLsS https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-darwin.tgz -o .local/ollama/ollama-darwin.tgz
echo '52d17a0e4611b998c30aab437361a93503e0a9d0c9dc89e8f7eec21794aaa042  .local/ollama/ollama-darwin.tgz' | LC_ALL=C shasum -a 256 -c - && tar -xzf .local/ollama/ollama-darwin.tgz -C .local/ollama/bin
```

## Start, ask and stop

Use two terminals in the project root. In the first, start the dedicated server on `127.0.0.1:11439`.

```sh
sh scripts/ollama-local.sh serve
```

In the second, check the model with `sh scripts/ollama-local.sh list`. Only if absent, run `sh scripts/ollama-local.sh pull` once. Downloads require internet access. The verified report and model can then be used locally.

```sh
.venv/bin/python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8517 --server.headless true --browser.gatherUsageStats false
```

Open [the local dashboard](http://127.0.0.1:8517), choose **Ask the investigator**, select December 1 and December 12 response windows and November 2026. Ask “Explain the November 2026 change with supporting evidence.” For the contract drilldown, ask “Drill into contract 80AFRC25FA053 modification P00004 and explain the November change.”

Each submission starts a bounded investigation. Filters persist on the form, while previous answers are cleared on selection or publication changes. Include explicit identifiers in follow-up questions. The app does not replay old prompts or assume a prior result is still current. Blank or conflicting selections request clarification. The question box supports one action month at a time.

Press Ctrl-C in the dashboard terminal. Run `sh scripts/ollama-local.sh stop` to unload the model, then press Ctrl-C in the server terminal. Weights remain available for future sessions.

## Tools and limits

The [tool implementations](../src/agent/tools.py) bind the verified Milestone 6 publication, observation IDs, month, cohort and metric before planning. Strict Pydantic argument schemas forbid extra fields. Every response carries those filters, a comparison ID, collection timestamps, successful response windows, manifest hashes, counts and warning counts. Scalar SQL results are compared with the [existing reporting layer](../dashboard/reporting.py).

| Operation | Bound inputs and output |
|---|---|
| `list_snapshots` | Selected observation IDs and coverage windows. |
| `get_metric_definition` | Meaning of the fixed signed obligation calculation. |
| `compare_metric` | Independent SQL totals, difference, aggregate contributions, residual and change count. Detail is deferred to the record tool. |
| `get_changed_records` | The same full SQL comparison plus changed keys with prior and current values, signed contributions, change labels and source references. |
| `get_contract_history` | One cohort PIID or award ID, optional modification and old or new observation. Applies a lifetime action filter, separate from the monthly comparison. |
| `get_quality_status` | Published verification status and collection and reconciliation checks. |

Detail limits default to five rows and accept 1–12. Lists include the full count and dollar aggregate, omitted count and signed remainder. Evidence checks use only project-owned archived rows referenced by the publication. The reader verifies the file hash, transaction ID, date, amount and modification. Missing evidence is flagged. Descriptions and arbitrary paths never enter the model prompt.

The [planner and validator](../src/agent/investigator.py) use Ollama [structured outputs](https://docs.ollama.com/capabilities/structured-outputs). Each step selects a named operation from a constrained JSON menu or ends with DONE. Contract arguments come from validated cohort identifiers and requested or observed modifications. Only fixed SQL with bound parameters runs over read-only connections. The model has no file, shell, unrestricted SQL or write operation.

The exact prompt and choices are in `PROMPT` and `choices`. Settings are seed 7, temperature 0, thinking disabled, 8,192 context tokens, 256 generated tokens per turn, 1,024 total output tokens, at most eight tool attempts, one invalid-call repair and a 60-second local HTTP timeout per request. Budget exhaustion yields a partial answer when facts are available. The model may stop early. The validator compares the entire structured answer against the selected tool results and checks totals, evidence identifiers, count and dollar remainders before display. Status applies to this scoped comparison, never to inferred motives.

Local JSON audit files under `.local/investigations/` include the question, validated answer, tool names and arguments, result hashes, timing, token usage, model revision and prompt hash. They are unencrypted and retained locally. Avoid putting sensitive information in questions.

## Verification on December 12, 2026

### Actual local model

Streamlit AppTest submitted three questions to the real project-local Ollama server. The model selected the operations. SQL and the validator supplied the displayed amounts and evidence. The final system prompt hash recorded in the audit was `1d0cb466dbbe133a11333a05f29f5d65969455b194e866ac0186879ec6e5c7f5`.

| Request | Model-selected operations in order | Status | Generated tokens | Elapsed |
|---|---|---|---:|---:|
| Explain the November 2026 change with supporting evidence | compare_metric → get_changed_records → get_contract_history | verified | 64 | 8.25 s |
| Drill into 80AFRC25FA053, P00004 and explain November | get_contract_history → get_changed_records | verified | 52 | 6.57 s |
| Was it reported late? What was the business motive? | compare_metric → get_changed_records → get_contract_history | partial | 65 | 8.39 s |

All three runs returned the same SQL figures. The November 2026 comparison of `20261128T075845Z-ef7a866c9702` with `20261212T210924Z-4b1c00a0ad31` moved from **$1,650,181.21** to **$2,207,436.64**. The sole signed contribution was **+$557,255.43**, with **$0.00** residual. The evidence ID combines the newer run, award `CONT_AWD_80AFRC25FA053_8000_80AFRC24DA008_8000` and transaction `CONT_TX_8000_8000_80AFRC25FA053_P00004_80AFRC24DA008_0`. See [the source row and timing analysis](findings.md).

The baseline began November 28. Its successful responses were retrieved December 1, including this contract's history at 21:13 UTC. The November 30 action was absent then and present in the December 12 responses. These facts cannot establish reporting delay or motive. The application enforces this uncertainty independently of the model.

**Failures during development.** In the first live attempt, [native Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling) yielded no usable calls within 256 tokens per turn for any of these three questions. The next JSON design allowed free argument construction and produced invalid requests even after repair. The final menu binds argument choices before selection. In the direct drilldown the model still skipped compare_metric. Because get_changed_records independently executes the same full SQL comparison before limiting records, the validator checks that summary against the reporting layer and accepts it. No fabricated call is added to the activity log. The sandbox initially blocked loopback requests, which produced insufficient_evidence until local socket access was allowed.

### Controlled checks

```sh
.venv/bin/python -m unittest discover -s tests -v -k DashboardTests -k AgentTests -k ComparisonTests -k CollectorNetworkTests -k CohortTests
.venv/bin/python -m pip check
```

All 23 selected tests passed, including five [investigator tests](../tests/test_investigator.py). The dependency check passed. These tests used controlled planner replies with real published SQL and evidence, plus simulated missing evidence and connection refusal. They checked invalid arguments, rejected amounts and invented citations, truncation, call and token limits, clarification, partial results, stale-answer clearing, and continued use of both previous pages. Blank filters also produced a clarification in the live UI harness before inference. The pipeline suite was intentionally excluded to avoid running orchestration. No collection, scheduling, model comparison or Milestone 9 evaluation was performed.

The model chooses from a bounded menu and may stop before completing the requested drilldown. The page focuses on the monthly net comparison and one contract lookup. It does not support open-ended research, arbitrary supplier filters or general chat. Three live examples do not establish a reliability rate.
