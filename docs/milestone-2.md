# Milestone 2 — NASA source pilot

The pilot selects ten NASA prime contracts using the award's base transaction date in federal FY2025. It downloads each selected award's details and full reported transaction history, including actions after FY2025. An obligation is a financial commitment associated with a contract action. A positive amount adds to the commitment, a negative amount reduces it, and a zero-dollar action can still record a modification.

## Run from the project root

```sh
.venv/bin/python -m src.ingestion.nasa_pilot
```

The collector uses Python's standard library and the existing project environment. It requires HTTPS access to `api.usaspending.gov`. The API requires no key or paid account. The command prints the path to the run manifest and returns exit code 1 for an incomplete run.

## API and selection

The collector uses the official award search with NASA as the top-tier **awarding** agency, codes A/B/C/D, `subawards: false`, and `date_type: new_awards_only` from October 1, 2024 through September 30, 2025. That filter applies to the base transaction date. The collector checks the returned base obligation date and awarding agency, then takes the first ten distinct generated IDs in the API's ascending Award ID order. It requests another discovery page only if needed to reach ten. Subsequent runs reuse the saved selection. [Search contract](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/search/spending_by_award.md) · [Date filters](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/search_filters.md)

For each award, the collector checks identity and scope against the detail response and requests history in ten-row pages with no date filter. It uses `hasNext` and the next page number until the API reports the final page. It checks required transaction fields, unique source transaction IDs within the award, action dates, and numeric obligations. It reads decimals exactly for the sign checks and leaves the original amounts untouched in the raw files. The manifest tallies positive, zero, negative, and out-of-FY2025 rows. [Award details](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/awards/award_id.md) · [Transaction history](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/transactions.md)

The collector compares the downloaded row count with the count endpoint. If they differ, it collects a fresh copy of that award's history and keeps both attempts. A persistent mismatch marks the award and run incomplete. If the count endpoint returns HTTP 404 or 501, the manifest marks it unavailable and distinguishes the result from a count-verified run. [Transaction count](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/api_contracts/contracts/v2/awards/count/transaction/award_id.md)

## Files

| Path | Purpose |
| --- | --- |
| `src/ingestion/nasa_pilot.py` | Discovers the cohort, fetches raw responses, and runs the validation checks. |
| `config/nasa_fy2025_pilot.json` | Created on successful discovery. Records the ten generated IDs, filters, selection method, and discovery run ID. |
| `data/raw/nasa_pilot/<run-id>/manifest.json` | Records UTC collection and request times, request bodies and paths, response hashes, result counts, pagination, retries, and failures. It starts with status `incomplete` and is updated throughout the run. |
| `data/raw/nasa_pilot/<run-id>/discovery/` and `awards/` | Contain the original response bytes when requests return a body. Each run and request attempt gets its own path. |
| `.gitignore` | Excludes raw downloads from Git. |

## Actual results as of November 28, 2026

The manual live run finished with status `complete`. The live manifest (local `data/raw/nasa_pilot/20261128T075222Z-9c1639d49acc/manifest.json`) records collection from 07:52:22 to 07:52:57 UTC on November 28. The [frozen selection](../config/nasa_fy2025_pilot.json) contains ten distinct generated award IDs in the same order as the saved discovery response.

| Check | Verified from the saved responses |
| --- | --- |
| Award details | 10 NASA prime contract detail responses matched the selected IDs. |
| History pagination | 15 pages across 10 awards. Each history had consecutive pages and ended with `hasNext: false`. |
| Transaction rows | **83 total**. Required fields were present, and IDs were unique within each award. |
| API count checks | 10 of 10 saved counts matched the downloaded row counts. |
| Obligation amounts | 74 positive, 6 zero, and 3 negative. |
| Dates | 59 transaction rows fell outside FY2025. |
| Requests and files | All 36 requests returned HTTP 200 on the first attempt. All 36 response hashes matched. No failed requests or unresolved completeness checks remained. |

The earlier incomplete run (local `data/raw/nasa_pilot/20261128T075038Z-7604881d8da8/manifest.json`) remains available for diagnosis. That terminal could not resolve `api.usaspending.gov` on three discovery attempts. Separate offline checks with synthetic responses also confirmed that persistent count mismatches and duplicate transaction IDs mark a run incomplete.

## A contract from the downloaded pilot

NASA issued delivery order `80AFRC25F7017` to V2X Aerospace LLC for aircraft operations support, including maintenance and flight-line work. The July 30, 2025 base action committed **$1,296,532.60**. Later actions changed that commitment. Modification `P00008` on April 1, 2026 recorded an agreement within the existing scope with a **$0** change. Modification `P00009` on April 10 reduced the commitment by **$159,674**. The records show the amounts and action types. They do not establish why funding was reduced.

The order had **13 transactions across two pages**, including nine outside FY2025. The signed amounts add to **$7,207,949.46**, which matches the downloaded award detail's total obligation. Award details (local `data/raw/nasa_pilot/20261128T075222Z-9c1639d49acc/awards/CONT_AWD_80AFRC25F7017_8000_80AFRC20D0003_8000/detail-attempt-1.json`) · History page 1 (local `data/raw/nasa_pilot/20261128T075222Z-9c1639d49acc/awards/CONT_AWD_80AFRC25F7017_8000_80AFRC20D0003_8000/history-1/page-0001-attempt-1.json`) · History page 2 (local `data/raw/nasa_pilot/20261128T075222Z-9c1639d49acc/awards/CONT_AWD_80AFRC25F7017_8000_80AFRC20D0003_8000/history-1/page-0002-attempt-1.json`)

## Limitations

The pilot is a small engineering sample. Each observation spans multiple API requests, and the source can change during collection. Matching counts and unique IDs help check coverage, but they cannot show that records stayed unchanged while pages were being collected. The collector spaces request starts at least one second apart and makes at most three attempts per request for retryable failures, with a 20-second socket timeout.
