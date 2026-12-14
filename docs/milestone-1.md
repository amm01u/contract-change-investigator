# Milestone 1 — Local setup

The goal is to prove that Python can reopen a DuckDB table from disk and that dbt can build and test a small SQL model in the same database. The model uses two fictional contract actions and checks an exact decimal total of `75.15`. This milestone uses free local tools and requires no paid accounts.

## Machine check

| Check | Observed on November 27, 2026 |
| --- | --- |
| macOS | 15.0 (build 24A8332) |
| Processor | Apple M4, arm64, 10 cores |
| Memory | 16 GB installed, 71% system-wide free as reported by `memory_pressure -Q` at the time of the check |
| Disk | 167 GiB available on the project volume |
| Python | 3.13.7 |
| Git | Apple Git 2.39.5, with no Git repository initialized in this folder |

To repeat the checks:

```sh
sw_vers
uname -m
system_profiler SPHardwareDataType | awk '/Chip:|Total Number of Cores:|Memory:/'
memory_pressure -Q
df -h .
python3 --version
git --version
```

## Create the environment and resolve dependencies

Run these commands from the project root in the VS Code integrated terminal. Use the installed Python 3.13 for this milestone. The project plan prefers 3.11, but the candidate packages publish Python 3.13 support. Installation and the smoke check are the final compatibility checks. [DuckDB](https://pypi.org/project/duckdb/) · [dbt Core](https://pypi.org/project/dbt-core/1.11.17/) · [dbt-duckdb](https://pypi.org/project/dbt-duckdb/)

```sh
mkdir -p .tmp
export TMPDIR="$PWD/.tmp"
python3 -m venv .venv
.venv/bin/python -m pip --isolated --no-cache-dir --disable-pip-version-check install -r requirements.in
.venv/bin/python -m pip check
.venv/bin/python -m pip freeze > requirements.lock
```

Run the freeze command after installation and `pip check` succeed. `requirements.in` lists the packages the project asks for and their allowed version ranges. `requirements.lock` records exact installed versions, including packages those dependencies need. To recreate a resolved environment on the same Python and platform, substitute `requirements.lock` for `requirements.in` in the install command.

The dependency install succeeded from the VS Code integrated terminal. On Python 3.13.7, the verified lock pins DuckDB 1.5.6, dbt Core 1.12.7, and dbt-duckdb 1.11.1. `pip check` passed and `pip freeze` matched the lock.

## Run the smoke checks

From the same terminal at the project root:

```sh
.venv/bin/python scripts/check_duckdb.py
(cd dbt && ../.venv/bin/dbt --version)
(cd dbt && ../.venv/bin/dbt debug --profiles-dir .)
(cd dbt && ../.venv/bin/dbt build --profiles-dir . --select smoke_check)
```

The Python check reopened the database and read `42`. The dbt build created one table model and its test passed, confirming the exact total of `75.15`.

## Files and concepts

| File or directory | Role |
| --- | --- |
| `.venv/` | Isolates installed packages. Calling its Python and dbt executables directly selects this environment. |
| `requirements.in` | Gives pip the direct dependency constraints for DuckDB, dbt Core, and the DuckDB adapter. |
| `scripts/check_duckdb.py` | Creates a small table, closes the connection, and reads the table back from disk through a new read-only connection. |
| `dbt/dbt_project.yml` | Defines the dbt project, identifies the model and test directories, and disables usage telemetry. |
| `dbt/profiles.yml` | Tells the adapter where to open the local database file. |
| `dbt/models/smoke_check.sql` | Uses fixed-point decimals for money and asks dbt to save the sum as a table. |
| `dbt/tests/smoke_check_total.sql` | Uses `ref()` to tell dbt which model to build first. The test query returns a row when the result is wrong. |
| `.gitignore` | Keeps the virtual environment, generated database, temporary files, and dbt artifacts out of future Git tracking. |

DuckDB executes SQL and stores the tables in `.local/smoke.duckdb`. dbt Core builds models and runs tests. The adapter connects dbt Core to DuckDB.
