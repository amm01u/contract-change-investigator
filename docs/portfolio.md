# Contract Change Investigator

## Short description

A local analytics application for analysts reviewing changes in federal contract commitments. It reconciles two observations of 200 selected NASA contracts, explains differences down to individual source transactions and compares a fixed SQL report with two local model workflows.

## Résumé bullets

- Built a checkpointed Python and Dagster pipeline for 200 selected NASA contracts, validating response hashes, pagination and API counts before publishing read-only DuckDB reports for snapshots of 988 and 999 transactions.
- Developed 12 dbt models and 12 warehouse tests, then used a full outer join and signed SQL contributions to trace a $557,255.43 November increase to one modification with a $0.00 residual.

### Optional AI bullet

- Evaluated a local Qwen3 4B tool-selecting investigator against two baselines on 20 held-out tasks. It completed 13 of 14 answerable requests, including 10 fully verified results, and tied fixed SQL on all 12 shared tasks.

## Limitations

The selected contracts are a nonrandom subset. The 13-contract sample was chosen to reproduce one month. Each collection spans a response window, and a newly observed action does not establish reporting delay. Obligations do not establish payments, savings or delivery. The evaluation used one local model and a small set of related questions. It does not establish general superiority. See [the trial results](milestone-9.md).
