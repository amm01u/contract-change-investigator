# Milestone 3 — Frozen NASA cohort and baseline

This milestone fixes the list of contracts so future reports can compare the same awards over time. The baseline records one observation per award, with its details and full transaction history. Its UTC start and end timestamps describe a collection window across multiple requests.

## Run in the VS Code terminal

The baseline in this workspace is complete. From the project root, use the following commands to start a baseline in a fresh workspace, resume an interrupted run, or collect a new observation after a baseline completes.

```sh
.venv/bin/python -m src.ingestion.nasa_cohort baseline
.venv/bin/python -m src.ingestion.nasa_cohort resume RUN_ID
.venv/bin/python -m src.ingestion.nasa_cohort refresh
```

Each command prints its manifest path, status, and summary. Expect at least about ten minutes for 200 awards at one request per second, with more time for extra pages or retries. The collector uses the existing Python environment and the free public API.

## Discovery and collection

- Search uses NASA as the top-tier awarding agency, prime award codes A/B/C/D, and `new_awards_only` from October 1, 2024 through September 30, 2025. Discovery reads up to 100 rows per page and follows both search cursor fields until `hasNext` is false. USAspending's published implementation limits offset requests to a 50,000-result window. The collector uses cursors from page two onward, records when it crosses that offset, and fails discovery on rejected requests, missing or repeated cursors, repeated pages, or an unexpectedly empty continuation. [Award search contract](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/search/spending_by_award.md) · [Search pagination implementation](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/search/v2/views/spending_by_award.py) · [Result-window setting](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/settings.py)
- Discovery keeps the first metadata row for each generated ID, sorts those IDs lexically, and selects the first 200 or all candidates if fewer qualify. The catalog includes the entire deduplicated candidate list and the selection method. It stores decimal metadata as exact strings, while the raw files preserve the upstream response bytes.
- The baseline fetches fresh details, up to 100 transactions per page with no date filter, and a count response for every selected award. It reuses the pilot's identity, field, unique transaction ID, pagination, signed amount, and count checks. This cohort requires a matching count response to mark an award complete. A mismatch triggers a fresh history collection for that award. An unavailable count or persistent mismatch leaves the award and run incomplete. Summaries include only accepted observations, with rejected passes retained for inspection.
- On resumption, the collector verifies saved response hashes, skips completed awards, and replays checkpointed pages to rebuild validation state. A request interrupted before its response was saved can be sent again. An award whose collection failed validation gets a new pass with its own files. Start and end timestamps include time between sessions. Changes upstream during the collection window can affect what the API returns.

## Files

| Path | Role |
| --- | --- |
| `src/ingestion/nasa_cohort.py` | Enumerates candidates, freezes the cohort, and manages baseline, resume, and refresh commands. |
| `src/ingestion/nasa_pilot.py` | Supplies the shared HTTP client and award completeness checks. |
| `config/nasa_fy2025_v1.json` | Created after discovery completes. Records candidate metadata, selected IDs, version, filters, and the discovery run ID. |
| `data/raw/nasa_cohort/<run-id>/manifest.json` | Records collection and session timestamps, source code hashes, request parameters, archived response hashes, per-award passes, and the run summary. |
| `data/raw/nasa_cohort/<run-id>/session-*/requests/` | Stores original response bytes by session, request, and attempt. |
| `tests/test_nasa_cohort.py` | Tests cursor pagination, lexical selection, and recovery from a controlled interruption. |

## Actual results

The baseline manifest (local `data/raw/nasa_cohort/20261128T075845Z-ef7a866c9702/manifest.json`) is **complete**. The live collection session ran from 21:10:11 to 21:21:10 UTC on December 1, 2026. The run retains its original November 28 start time and both earlier sessions, which logged six DNS failures including four automatic retries. All 651 requests in the successful session returned HTTP 200 on their first attempt, and all 651 saved response hashes matched the manifest.

| Check | Verified live result |
| --- | --- |
| Discovery | 5,049 distinct eligible candidates across 51 pages. The last page reported `hasNext: false`. |
| Frozen selection | The first 200 generated award IDs in lexical order matched the [cohort catalog](../config/nasa_fy2025_v1.json.gz). |
| Award coverage | 200 matching detail responses and 200 complete histories, each with one transaction page. |
| Transactions | 988 total, with required fields and unique transaction IDs within each award. All 200 API counts matched. |
| Signed obligations | 719 positive, 208 zero, and 61 negative. |
| Outside FY2025 | 435 transactions. |
| Unresolved checks | None. |

The controlled tests used synthetic responses. One test enumerated 202 rows across an artificial offset boundary, deduplicated them to 201 candidates, and checked the first 200 IDs. Another confirmed that a missing cursor blocks the freeze. The interruption test stopped after one award was complete and the next award's first history page was saved and journaled. Resuming recovered that page, kept all previously saved response bytes, and made each successful request exactly once. The resulting test run counted six transactions across four pages. A refresh test confirmed that the same IDs were collected under a new run ID.

```sh
.venv/bin/python -m unittest discover -s tests -p test_nasa_cohort.py -v
```
