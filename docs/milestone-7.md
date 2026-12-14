# Milestone 7 — Read-only Streamlit dashboard

## Start and stop

From the project root, use the existing virtual environment. If upgrading an older environment, run `.venv/bin/python -m pip install -r requirements.lock` first. Streamlit 1.68.0 was added with its dependencies. All earlier lock entries were preserved.

```sh
.venv/bin/python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8517 --server.headless true --browser.gatherUsageStats false
```

Open [the local dashboard](http://127.0.0.1:8517). Press Ctrl-C in the terminal to stop the server. The app needs an existing Milestone 6 publication. It has no collection, publication, scheduling or inference controls.

## Reading the pages

**Overview** defaults to the newest published observation. Selecting another observation changes all figures together. The full history includes actions outside FY2025. Monthly amounts are grouped by transaction action date. The supplier table ranks all groups by positive obligations, with shares calculated against the entire observation's positive commitments. A dash means a value is unavailable. See [the three analyst findings](findings.md).

**What changed?** defaults to the pair and month in the publication. Choose any observed month or compare a snapshot with itself. Reverse ordering is rejected. Unchanged transactions remain in the totals. The table lists changed transactions touching the selected month on either side. An absent or out-of-month action contributes zero on that side. The displayed amount is the original transaction value. Contribution is new in-month value minus old in-month value. Multiple flags can apply to one key. The contract and transaction selectors inspect a row without filtering the report. Absence alone establishes neither execution timing nor deletion.

Observation labels use successful API response windows in UTC. The older run ID begins November 28, but its successful responses were collected December 1. This corrects the earlier assumption that the observation itself predated month-end. The November 30 transaction was absent in the December 1 response. Its later appearance does not establish the reason.

## Sources and safeguards

- [The data reader](../dashboard/reporting.py) reads `.local/pipeline/current.json` once per rerun, checks stage results, source identities, cohort hash, metric and summary, and confines database paths to the selected execution. The published observation pair is the entire selection universe. No other execution directory is searched.
- All DuckDB connections use `read_only=True` and close before rendering. There is no data or connection cache. Widget keys for the source filters include the publication UUID. Reload the page to see a later publication.
- Overview uses `ingestion_runs`, `mart_monthly_obligations`, `mart_supplier_commitments` and `mart_reconciliation_status`. Comparison uses the published monthly totals and both sides of `fct_transaction_changes`. It recomputes month membership and signed changes for the selection. The original published month must also agree with `comparison_summary`. Other months are interactive calculations over the same verified observations.
- Decimal amounts remain exact through calculations and JSON export. Only chart coordinates use floating point. Both exports include the publication UUID, cohort, metric, source IDs, collection times and response windows. The overview exports full history, totals, contract identifiers, monthly rows, suppliers and warnings. The comparison exports the selected month, totals and every changed record, including evidence references.
- The evidence panel reads only the referenced JSON under the corresponding project archive directory. It rejects path traversal and symlinks, validates SHA-256 and checks the one-based row and transaction ID before displaying the row. It never fetches an external link. If evidence is unavailable, its absence is flagged separately.
- Missing or incompatible publications block reporting. Contract discrepancies appear on Overview and block comparison. A nonzero interactive residual disables the comparison export. The dashboard is local and the archives are not distributed with the code.

## Verification

```sh
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -p test_dashboard.py -v
```

On December 12, 2026 the dependency check and all four [dashboard tests](../tests/test_dashboard.py) passed using publication `cb9199d2-48df-4246-a42a-c459d365ca72`. The tests require the local publication. They independently grouped landing transactions by action month and checked count, positive, negative and net totals for both observations, recalculated the leading supplier and share, and reconciled all 27 months across the pair.

The November comparison reproduced **$1,650,181.21 → $2,207,436.64**, with **+$557,255.43** explained and **$0.00** residual. The evidence check verified contract 80AFRC25FA053, modification P00004. Other checks covered same-observation results, incompatible selection, failed publication, unavailable data, reconciliation warnings, unsafe evidence paths, wrong hashes and the comparison export payload.

Streamlit AppTest rendered both pages, inspected metrics and tables and selected September 2025, which had two changed records and no financial difference. A local headless Chrome session opened Overview and switched to What changed? for the November example. Browser inspection covered the rendered chart, report controls, totals and changed-record table. Export payloads were checked in Python rather than through browser file downloads. No collection or pipeline execution was required.
