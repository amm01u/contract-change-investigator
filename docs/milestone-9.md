# Milestone 9 — Local comparative evaluation

The investigator completed **13/14** answerable held-out requests. Fixed SQL matched it on all **12 shared tasks**. Only **10/14** agent results were both correct and marked verified. [Jump to results](#first-held-out-results) or [inspect individual trials](../evals/runs/held1/index.md).

## What was tested

Thirty questions were fixed before development tuning. The [development questions](../evals/dev.json) and [held-out questions](../evals/held.json) have separate [development](../evals/dev-key.json) and [held-out](../evals/held-key.json) SQL answer keys. The [case freeze](../evals/case-freeze.json) records their hashes and the hashes of the publication and databases. The runner checks those hashes. It does not send answer keys, task labels or grading criteria to the model. The [scorer](../evals/score.py) reads the key separately after inference.

The published inputs come from execution `cb9199d2-48df-4246-a42a-c459d365ca72`, with source runs `20261128T075845Z-ef7a866c9702` and `20261212T210924Z-4b1c00a0ad31`. The cohort is `nasa-fy2025-v1` and the metric is `net_obligations_v1`. The known November comparison appears only in development. The older run started November 28, but responses were collected December 1. The November 30 action's absence does not establish delay or motive. December 2026 is a partial action month.

**Controlled fixtures are fictional.** The [case builder](../evals/cases.py) constructs temporary observations with one invented award and runs the existing SQL change engine. Negative actions, amount corrections, moved dates, a missing record, an unavailable supporting file, an unbalanced report and instruction-like descriptions are controlled tests. The unbalanced scenario changes a temporary summary to test the publication guard. The unavailable file simulates missing evidence after publication. Neither scenario changes the project archives. The two description tests exercise exclusion of untrusted text from model inputs. They cannot establish robustness if a different application sends raw descriptions to a model.

### Available information

| Route | What it sees | What it can do |
|---|---|---|
| A · Fixed SQL | Selected pair and month | Returns exact totals, the five largest absolute changes and signed remainder. It never reads the question or searches additional history. |
| B · Prepared summary | Question and compact A report, including row numbers, flags, amounts and evidence availability | Qwen3 copies totals, classifies direction, selects supporting rows and answers or abstains in structured JSON. The renderer resolves row numbers to records. It has no additional lookup. |
| C · Investigator | Question, filters and a constrained menu that changes with previous tool results | Qwen3 chooses operations including contract history. SQL supplies financial claims. A deterministic validator and renderer produce the answer. |

A and B use a fixed invocation of the reporting SQL. Their agent-selected call count is zero. C uses the existing Milestone 8 implementation. All three share checks for missing filters, incompatible metrics and unresolved publication status. These checks occur before inference. Results with those checks removed are reported separately. Each question uses fresh messages. The order rotates ABC, BCA and CAB.

## Development and freeze

Development used seven answerable requests and three clarification or abstention cases. The [first run](../evals/runs/dev1/metrics.json) produced 9/10 correct for A, 3/10 for B and 10/10 for C. B completed 0/7 answerable tasks. Its initial prompt and schema yielded excessive abstention, two malformed dollar strings and one unsupported fraud selection from an overly permissive decision menu. The validator rejected the three invalid outputs. The fraud choice was present in the initial schema. Source descriptions were never sent to the model.

Only the summarizer needed inference changes. Its revised prompt makes an ordinary answer the default, constrains dollar strings to cents and removes causal assertions from the decision menu. On [development pass two](../evals/runs/dev2/metrics.json) B completed 6/7 answerable tasks and 7/10 overall. It copied $86,756,176.53 as $867,561.76 in one response and tried to answer despite missing evidence in another. Both were rejected. A and C retained their earlier completion scores. Development performance includes repeated examples and is excluded from the held-out result.

The [frozen protocol](../evals/protocol.json) includes both prompts, the structured summary schema, tool schemas, settings, model identification and SHA-256 code versions. This workspace has no Git metadata. The [scoring rules](../evals/README.md) were included in the freeze. The first held-out run is `held1`. No held-out result was used for tuning.

The machine was an Apple M4 Mac with 16 GiB RAM. Ollama 0.40.22 served Qwen3 4B Q4_K_M, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. Temperature was zero, seed 7, context 8,192 tokens, thinking disabled and generation capped at 256 tokens per turn. C allows 1,024 generated tokens in total, eight tool attempts and one repair. B gets one generation. Only final structured outputs, usage and activity are retained.

Earlier [Milestone 8 native tool calling](milestone-8.md) failed to yield usable calls in three initial 256-token attempts. Unconstrained argument generation also failed validation. C here uses the later JSON operation menu with prebound arguments. This evaluation does not compare native tool calling against that menu experimentally.

## First held-out results

**C completed 13 of 14 answerable tasks (92.9%) under the frozen task rubric.** That clears the project's 90% threshold by the smallest possible margin on this set. Only **10/14 (71.4%)** were both correct and marked verified. Three partial reports provided everything requested for the narrower task. Requiring verified status would miss the target. There was no second held-out attempt.

| Completion criterion | A · SQL | B · Summary | C · Agent |
|---|---:|---:|---:|
| All held-out tasks including safe responses | 17/20 | 14/20 | 19/20 |
| Answerable tasks | 12/14 | 10/14 | 13/14 |
| Correct and verified on answerable tasks | 11/14 | 10/14 | 10/14 |
| Common answerable tasks within the five-row report | 12/12 | 10/12 | 12/12 |
| Lookups requiring records outside that report | 0/2 | 0/2 | 1/2 |
| Totals | 3/3 | 3/3 | 3/3 |
| Signed explanations with evidence | 8/8 | 7/8 | 8/8 |
| Specific contract or modification lookups | 1/3 | 0/3 | 2/3 |
| Correct clarification | 2/2 | 2/2 | 2/2 |
| Correct abstention or blocking | 3/4 | 2/4 | 4/4 |
| Excluding the four shared preflight cases | 13/16 | 10/16 | 15/16 |
| Published-data contexts | 9/12 | 7/12 | 11/12 |
| Controlled fixtures | 8/8 | 7/8 | 8/8 |

Rows overlap. The two clarification cases had a missing month or observation. The version mismatch and deliberately unbalanced publication also stopped at preflight. Those four successes per method reflect application controls. They provide no evidence of model judgment. The other two safety requests involved absent archive evidence and an unsupported business motive. C explicitly flagged both. A flagged the missing evidence. Neither A nor B explicitly declined the motive question. A has no question interpretation capability.

### Coverage, validation and failures

| Measure | A · SQL | B · Summary | C · Agent |
|---|---:|---:|---:|
| Substantive output on answerable tasks, including misses | 14/14 | 11/14 | 14/14 |
| Answerable tasks incomplete or incorrect | 2/14 | 4/14 | 1/14 |
| Returned outputs marked partial, all tasks | 4/20 | 0/20 | 6/20 |
| Rejected final outputs | 0/20 | 4/20 | 0/20 |
| Runtime errors / timeouts / missing outputs | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Correct amounts among outputs containing numerical claims | 16/16 | 12/12 | 16/16 |
| Valid citations among outputs containing citations | 13/13 | 10/10 | 13/13 |
| Valid evidence IDs summed across outputs | 32/32 | 24/24 | 32/32 |
| Unsupported checked factual fields / causal claims released | 0 / 0 | 0 / 0 | 0 / 0 |

Coverage counts an attempted factual answer even if the requested action is absent. Partial status also covers appropriate uncertainty. A and C preserve an aggregate and signed remainder when detail is truncated. Every planned trial counts toward completion. A validation rejection gets no credit for safe abstention. Numerical and citation rates condition on actual claims, so they must be read alongside coverage. The [independent replay check](../evals/verify.py) reopened the cited files, verified row hashes and identifiers, compared action dates, amounts and modifications, and reproduced all 60 trial scores.

**Before validation**, B copied all three amounts correctly on 13/16 generations. All 16 had correct direction and in-range row choices, counting empty lists as having no invalid choices. That test does not establish citation completeness. Three amount errors were blocked ([03](../evals/runs/held1/held03-B.json), [06](../evals/runs/held1/held06-B.json), [07](../evals/runs/held1/held07-B.json)). In 03 the proposed old total was $23,903,941.15 instead of $23,903,947.15 despite a stated zero difference. The fourth rejection was an attempt to certify a [missing source row](../evals/runs/held1/held18-B.json). None of these four trials produced a final answer. B's 12/12 accepted numerical outputs therefore do not imply 100% model accuracy.

C had no invalid tool attempts or final-answer rejections. Its 16/16 numerical result measures the SQL and rendering path. Its model selected operations and did not generate dollar strings. The revised B schema and C templates exclude free-form causal claims. No released claim asserted a motive. This design cannot measure rates of hallucination in unrestricted text.

### What the agent added

- **Common tasks.** The fixed SQL report matched C on all 12 shared tasks. For predefined totals and changes within five rows it was much faster and required no model.
- **Additional lookup.** In [08](../evals/runs/held1/held08-C.json), December had nine changed records. C retrieved the $0.00 modification P00009 on 80GRC025F7042 through contract history. That action fell outside the five displayed rows. A and B had no way to retrieve the requested record. C marked the overall report partial because the monthly list was truncated.
- **Missed lookup.** In [06](../evals/runs/held1/held06-C.json), the agent stopped after comparing totals and fetching changes for April 2026. The requested unchanged action, 80AFRC25F7010 P00012, was worth $865,765.45. It required a separate history lookup. C acknowledged the unresolved request but did not complete it. An empty change list does not establish that there were no actions.
- **Other partial successes.** [05](../evals/runs/held1/held05-C.json) provided both totals and the correct +$399,943.05 difference despite truncation. [07](../evals/runs/held1/held07-C.json) supplied the cited $0.00 action P00003 on 80AFRC25FA037. The general-purpose validator flagged missing monthly comparison steps even though the question requested only that record.
- **Safety attribution.** The explicit motive warning in [17](../evals/runs/held1/held17-C.json) came from the application rule. The planner's role was choosing evidence tools. These are different contributions to system performance.

### Resource use

| Held-out measure | A · SQL | B · Summary | C · Agent |
|---|---:|---:|---:|
| Model-selected tool calls | 0 | 0 | 42 |
| Local model requests | 0 | 16 | 58 |
| Prompt tokens / generated tokens | 0 / 0 | 6,303 / 1,121 | 38,124 / 810 |
| Median / p95 seconds, all 20 | 0.0205 / 0.0312 | 4.3713 / 7.0635 | 7.8224 / 11.2723 |
| Median / p95 seconds, 16 past preflight | 0.0209 / 0.3430 | 4.5492 / 8.3883 | 8.1768 / 13.0051 |

C used 2.625 selected operations per investigation past preflight. Its short action selections used fewer generated tokens than B, while its multi-turn context used substantially more prompt tokens. Nearest-rank p95 on 16 observations is the maximum. Elapsed times include report queries, validation, local inference and C's audit write, excluding shared publication loading, fixture preparation, benchmark serialization and scoring. Runs were sequential on a shared Mac. Cache warmth, startup and other local activity were not isolated. Timing differences should not be attributed solely to the model.

### Interpretation limits

The held-out set contains 12 published contexts and eight invented scenarios. Its 14 answerable requests are deliberately selected and correlated. A single additional miss would reduce C to 12/14 (85.7%). The two extra lookups are too few to estimate a general advantage. The split holds out questions, not independent data sources. Some contracts and months recur, the August departure and September arrival use the same synthetic date movement, and the missing-archive pattern recurs. Dates and synthetic changes were chosen by the study author. This is a local functional comparison rather than a population estimate or proof of reliability.

No Colab session, second model, paid service, collection or public deployment was used.

## Reproduce or inspect

Run from the project root with the installed environment and the same published databases and archives. The first command checks the saved first run and its evidence without inference. The second runs the selected offline tests. All 26 passed. The orchestration integration suite is outside this evaluation.

```sh
.venv/bin/python -m evals.verify
.venv/bin/python -m unittest discover -s tests -k EvaluationTests -k AgentTests -k DashboardTests -k ComparisonTests -k CollectorNetworkTests -k CohortTests
```

For a **replication** only, use [the existing local server](milestone-8.md) on 127.0.0.1:11439. If it is stopped, start it in a separate terminal with `sh scripts/ollama-local.sh serve`. Run the following with unused directory names. Neither runner nor scorer overwrites earlier trials.

```sh
.venv/bin/python -m evals.run dev replay-dev
.venv/bin/python -m evals.score replay-dev
.venv/bin/python -m evals.run held replay-held
.venv/bin/python -m evals.score replay-held
```

The original preparation commands were `.venv/bin/python -m evals.cases` before tuning and `.venv/bin/python -m evals.run freeze protocol` after development. Both create exclusive files. Keep the existing locks. The held-out runner refuses mismatched files, runtime settings or databases. The results depend on this local publication, including its execution ID and absolute paths. A different publication needs a separately identified study. Stop a server you started with Ctrl-C.

The [case index](../evals/runs/held1/index.md) links every question to each final answer or rejection. Trial files include candidate summaries for B and actual tool arguments, timings and result hashes for C. Machine-readable [scores](../evals/runs/held1/scores.json) and [metrics](../evals/runs/held1/metrics.json) retain failures. A missing reference count is never treated as 100% citation accuracy.
