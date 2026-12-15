# CI quality checks

## Set up a development environment

From the repository root with Python 3.13, run

```sh
python3.13 -m venv .venv-quality
source .venv-quality/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
pre-commit install
```

The development requirements include the unchanged runtime lock and pin the five development tools. Activate this environment before committing because the local hooks use executables on PATH. Local hooks can be skipped with `git commit --no-verify` or left uninstalled. CI therefore runs every hook against all tracked files on pushes and pull requests.

## Reproduce the checks

Run from the repository root in the activated environment.

```sh
export DBT_SEND_ANONYMOUS_USAGE_STATS=false DAGSTER_DISABLE_TELEMETRY=1
pre-commit run --all-files --show-diff-on-failure
python -m unittest discover -s tests -v -k SampleTests -k ComparisonTests -k CohortTests -k CollectorNetworkTests -k EvaluationTests
python -m scripts.sample --dbt
python -m scripts.check_results
```

For individual lint checks run `ruff check .` and `python -m scripts.lint_sql`. The SQL command creates a temporary offline baseline warehouse and profile. It compiles dbt models and singular tests with the warehouse target. The obligation totals macro is checked in its rendered queries, including the missing-amount test. Changes under dbt trigger the full SQL check. Standalone DuckDB comparison SQL uses SQLFluff's placeholder templater to quote the struct qualifier `prior.` during lint because SQLFluff interprets it as a unary operator. Parsing and compilation failures remain fatal.

## Changes and local verification

| Files | Change |
| --- | --- |
| `requirements-dev.txt`, `.pre-commit-config.yaml` | Development tools and six hooks. Whitespace fixers leave archived evaluation runs byte-for-byte intact. |
| `ruff.toml`, `src/warehouse/load_baseline.py` | Removed an unused import. Ruff skips archived runs and permits E721 only in the hash-locked evaluation runner and scorer. |
| `.sqlfluff`, `scripts/lint_sql.py`, `dbt/tests/warehouse/observation_keys.sql` | DuckDB linting, sample setup and an explicit alias in the second UNION arm. |
| `.github/workflows/offline.yml` | Separate lint and data jobs on GitHub-hosted Ubuntu with read-only contents access. The data job installs only the runtime lock. |
| `Contract_Change_Investigator_Project_Plan.md`, `README.md`, `docs/ci-quality.md` | Removed one extra final blank line from the plan, linked and added this guide. |

Local Python 3.13.7 results on 2026-12-15

- Dependency check, all six hooks and all 20 selected unittests passed.
- Both samples passed 12 dbt models and 12 tests each. All 26 contract checks matched. November totals were $1,650,181.21 and $2,207,436.64, with +$557,255.43 explained and $0.00 unresolved.
- Frozen hashes and 60 saved scores passed verification. Overall results stayed at 17/20 for SQL, 14/20 for the summarizer and 19/20 for the agent. No inference was run.
- Isolated negative checks returned exit code 1 for an unused Python import (F401) and malformed SQL (PRS). Temporary examples were removed.

## Require both checks on main

After the workflow runs successfully on GitHub, confirm both job names in the **Offline portfolio checks** run. With repository ruleset permissions, follow [GitHub's repository ruleset guide](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository).

1. Open **Settings → Rules → Rulesets → New ruleset → New branch ruleset**.
2. Name the ruleset and set enforcement to **Active**.
3. Under **Target branches**, add an include pattern of `main`. Verify the preview matches the intended branch.
4. Enable **Require status checks to pass**. Choose **Add checks** and select both **Lint and pre-commit** and **Offline data validation** from GitHub Actions. If missing, confirm a recent successful run in this repository and refresh the picker.
5. To require PRs for all changes, also enable **Require a pull request before merging**. Review bypass permissions and click **Create**.
6. Confirm both checks appear as required on a pull request targeting main.
