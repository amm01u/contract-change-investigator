# Offline evidence guide

**Real USAspending extracts.** Read [baseline.json](real/baseline.json) and [later.json](real/later.json) directly or run `python -m scripts.sample` from the repository root. These are field projections of public records. The model and original warehouse files are unnecessary.

| Observation | Successful response window (UTC) | History rows | November 2026 actions | November net |
|---|---|---:|---:|---:|
| [Baseline](real/baseline.json#L332) | Dec 1, 2026 · 21:10–21:21 | 130 | 12 | $1,650,181.21 |
| [Later](real/later.json#L385) | Dec 12, 2026 · 21:12–21:26 | 132 | 13 | $2,207,436.64 |

Search for `80AFRC25FA053` in both files. Four earlier actions total $5,444,487.00 over the award's history. The fifth later action, **P00004**, is [page 1, row 5](real/later.json#L385). It adds **$557,255.43** on November 30, bringing the lifetime total to $6,001,742.43. It is the only nonzero November change. One other new action in the extract is dated December and contributes zero to November. Residual is $0.00.

The run ID starts with the collection start date. The earlier run began November 28 and this award's history was retrieved December 1. The action date therefore precedes retrieval. Absence in the earlier response cannot establish a cause.

## Selection and provenance

The 13 contracts are the union of award IDs with November actions in either of the two original 200-contract observations. The extract retains all their observed transactions and page positions, including those outside November. This reproduces the original November result by construction. Other months, lifetime totals and supplier rankings apply only to the subset. The sample has its own membership hash and version, `november-action-extract-v1`.

The source was [USAspending](https://www.usaspending.gov/), using these public endpoints on `https://api.usaspending.gov`.

| Request | Purpose |
|---|---|
| POST `/api/v2/search/spending_by_award/` | Original frozen cohort discovery |
| GET `/api/v2/awards/{award_id}/` | Contract metadata and reported lifetime obligations |
| POST `/api/v2/transactions/` | Full transaction history by award ID |
| GET `/api/v2/awards/count/transaction/{award_id}/` | Independent record counts |

[manifest.json](real/manifest.json) pins the included JSON byte hashes and parent cohort hash. Original manifest, detail, count and page hashes are retained as provenance. Rechecking those original bytes requires the excluded archives. Descriptions, contact fields and unused payload keys are omitted. Currency strings preserve exact decimal values. The demo checks the extract hashes, identifiers, one-based positions, values, counts and lifetime totals. It uses the existing comparison SQL in memory. With the original archives and restored catalog, `python -m scripts.export_sample .tmp/regenerated-sample` regenerates the files into a **new** directory without network access.

**Separate fictional data.** [Controlled CSV](../tests/fixtures/controlled_changes.csv) and [evaluation fixtures](../evals/cases.py) deliberately introduce changes and failures. They describe no government events.
