# Collector safeguards

The pilot and frozen-cohort collector share the request helper in [nasa_pilot.py](../src/ingestion/nasa_pilot.py). Initial requests require HTTPS and the exact api.usaspending.gov authority with the implicit or explicit port 443. The standard urllib HTTPS handler retains certificate and hostname verification. NoRedirects declines every redirect, including same-host redirects. A 3xx failure records the HTTP status and an explicit error and stops collection before any redirected request.

**Historical limitation.** Earlier manifests recorded requested endpoints without the final URL or redirect chain. They do not establish whether redirects occurred. The new checks apply prospectively. Existing archives and manifests were left unchanged.

## Cooldowns

The request helper converts Retry-After seconds or HTTP dates to an absolute UTC deadline. It records the deadline as resume_after in the run manifest and retry_after on the request event. Every subsequent attempt checks the shared deadline, including the first request for a different award after a final failed attempt. A delay up to 60 seconds is combined with the one-second request spacing and retry backoff by waiting for the longest applicable interval. Missing or malformed values use the existing bounded retry policy for transient errors, with three attempts and backoff of one and two seconds.

A delay over 60 seconds stops the run immediately with incomplete status. The threshold determines when to stop and never truncates a delay. [nasa_cohort.py](../src/ingestion/nasa_cohort.py) propagates the stop past the award loop and checks the saved deadline before creating a resume session. Both command-line collectors check saved pilot and cohort deadlines at startup, including for a fresh run. A premature command exits with the UTC deadline. After expiry the next attempt clears the active deadline while retaining the request event. This depends on an accurate system clock and intact local manifests.

## Offline verification

Run from the project root with the existing environment.

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

On December 12, 2026 all 14 tests passed. Seven [network safeguard tests](../tests/test_collector_network.py) covered initial origins, redirect refusal, both delay formats, cross-award cooldowns, early and eligible resume, fresh-command blocking, and missing or malformed headers. The redirect test exercised 301, 302, 303, 307 and 308 for cross-host, downgrade and relative destinations with one simulated HTTPS call per case and no destination contact. Three existing ingestion tests and four comparison tests also passed.

The network tests use mocked HTTP transports, a simulated clock and disposable project-local storage. No live requests or TLS handshakes were made.
