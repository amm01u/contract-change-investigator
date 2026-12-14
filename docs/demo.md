# Three-minute demo script

Use a terminal in the project root with the environment already activated. Open the [sample](../samples/README.md), [SQL](../src/warehouse/compare.sql), [later evidence](../samples/real/later.json#L385) and [trial index](../evals/runs/held1/index.md) in separate tabs. Everything below works without a server, model or network.

### 0:00–0:25 · The analyst's question

Show the November table in the README.

“Imagine checking a November commitments report twice. The month and the contract list stayed the same, but the total rose by more than half a million dollars. Which records explain it? I saved both observations so an analyst can answer that question even after the API changes.”

### 0:25–0:55 · Run the report

Run `python -m scripts.sample`. Point to the action counts and totals.

“I selected 200 NASA contracts from FY2025. This portable extract contains the 13 with November actions in either observation, including each contract's full history. The report moves from 12 actions to 13. The earlier total is $1,650,181.21 and the later total is $2,207,436.64. These are commitments. They do not show cash payments.”

### 0:55–1:30 · Follow the evidence

Compare the [earlier award](../samples/real/baseline.json#L332) with page 1, row 5 in the later extract.

“Contract 80AFRC25FA053 has a fifth action, modification P00004. Its amount is $557,255.43. The action is dated November 30. The baseline job began November 28, but this history was actually retrieved December 1. We can see that the record appeared between observations. We cannot say why it was absent.”

### 1:30–2:05 · Explain the SQL

Show the full outer join and the two contribution expressions in the SQL file.

“I match the award and transaction IDs together. A full outer join retains keys seen on only one side. Each side uses its own action date. An unchanged amount can move between months, while a description edit contributes zero. I compare the sum of those signed effects with totals calculated independently from the landing tables. Here the residual is exactly zero.”

### 2:05–2:30 · Explain the checks

Return to the terminal and point to the 26 lifetime checks.

“Each contract history reconciles with its reported total in both observations. The dbt path also tests keys, relationships and sums. In the full workflow, Dagster builds a private copy. Readers switch versions only after the checks pass. The model-free report remains available even if local inference is unavailable.”

### 2:30–3:00 · Show the trade-off

Open [case 08](../evals/runs/held1/held08-C.json) and [case 06](../evals/runs/held1/held06-C.json).

“The local agent found a modification beyond the fixed report's five displayed rows but missed another lookup. It completed 13 of 14 answerable tasks. Ten were fully verified. Fixed SQL matched it on all 12 shared tasks and was much faster. For recurring reports I would use SQL first, then offer guided investigation when someone needs more detail.”
