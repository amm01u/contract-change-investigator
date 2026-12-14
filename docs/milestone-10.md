# Milestone 10 — Portfolio and reproducibility review

## Delivered

Start with the [README and architecture diagram](../README.md), [offline evidence guide](../samples/README.md), [three-minute script](demo.md) and [project description and résumé bullets](portfolio.md). The demo is a script for presentation. No recording, public deployment or repository publication was made.

The portable 13-contract extract reproduces the November 2026 totals for the 200-contract parent cohort because it includes every award with November actions in either observation. The sample contains 130 earlier and 132 later history rows. Separating action month from observation time matters here. Both collections returned data after the November 30 action date. The files do not settle why the earlier response omitted P00004.

## Fresh setup tested

On December 12, 2026 the verification host was an Apple M4 Mac, arm64, macOS 15.0 build 24A8332, CPython 3.13.7. The workspace had no Git metadata. A temporary Git repository under `.tmp/review10` supplied ignore rules and an independent checkout directory. No commit was made. Only proposed files were copied from the project, without the development virtual environment, local databases, Ollama runtime, weights or raw archives.

The clean environment was created from the repository root with these commands. The initial sandboxed pip attempt could not reach the package index. Installing from PyPI with network permission succeeded. All installed package pins matched the original lock.

```sh
mkdir -p .tmp/review10
python3.13 -m venv .tmp/review10/.venv
.tmp/review10/.venv/bin/python -m pip --no-cache-dir --disable-pip-version-check install -r requirements.lock
git init -q .tmp/review10
git --git-dir=.tmp/review10/.git --work-tree=. ls-files --others --exclude-standard > .tmp/paths10
```

The last command reconstructs the proposed file list in this workspace without an existing Git index. The files in that list were copied with Python's `shutil.copyfile` preserving relative paths. A normal checkout or extracted review ZIP already contains those files. Run the following inside the clean copy after preparing its virtual environment.

```sh
unset PYTHONPATH
export PYTHONNOUSERSITE=1 DBT_SEND_ANONYMOUS_USAGE_STATS=false DAGSTER_DISABLE_TELEMETRY=1
source .venv/bin/activate
python -m pip --no-cache-dir check
python -m scripts.sample
python -m unittest discover -s tests -v -k SampleTests -k ComparisonTests -k CohortTests -k CollectorNetworkTests -k EvaluationTests
python -m scripts.sample --dbt
python -m scripts.check_results
python -m scripts.restore_cohort
python -m scripts.restore_cohort
python -m unittest discover -s tests -v
deactivate
```

| Check | Outcome |
|---|---|
| Clean installation | pip check passed. No dependency changes. |
| Model-free sample | 12 actions and $1,650,181.21 became 13 actions and $2,207,436.64. Signed effect +$557,255.43. Residual $0.00. |
| Reconciliation | All 26 contract observations matched their reported lifetime amounts and source counts. |
| Portable suite | 20 passed with no skips. Includes modified extract, forged amount, bad evidence ID, wrong row, run and path rejection. |
| dbt | 12 models and 12 tests passed in each of two isolated sample warehouses. |
| Full discovery in the clean copy | 33 discovered, 20 passed, 13 skipped because the original publications or archives were deliberately absent. |
| Cohort restoration | Two invocations verified the original hash. The second did not overwrite the first. |
| Evaluation | Portable rollups matched the 60 saved outputs. In the original workspace, `python -m evals.verify` independently checked cited archive rows and reproduced all held-out scores. No new inference. |

The [GitHub Actions workflow](../.github/workflows/offline.yml) uses a standard Ubuntu runner, Python 3.13 and read-only repository permissions. It requires network access for checkout, actions and package installation only. The portable tests and sample commands ran locally on macOS. The remote runner and Linux dependency installation remain unverified.

## File inventory

The proposed review package contains **255 files**. Counts include nested files and exclude generated outputs.

| Location | Files | Purpose |
|---|---:|---|
| Root | 6 | README, original plan, dependency inputs and lock, Git attributes and ignore rules |
| `.github/workflows/` | 1 | Offline sample checks |
| `config/` | 2 | Pilot selection and lossless compressed 200-contract cohort catalog |
| `samples/` | 4 | Public sample guide, manifest and two real extracts |
| `src/` | 7 | Collector, warehouse SQL and Python, six tools and investigator |
| `dbt/` | 26 | Project, profiles, models, schema, macro and SQL tests |
| `orchestration/` | 1 | Manual Dagster pipeline |
| `dashboard/` | 3 | Streamlit entry point, reporting reader and investigator UI |
| `scripts/` | 6 | Setup smoke check, Ollama wrapper, sample export and playback, cohort restore and portable result checks |
| `tests/` | 9 | Eight Python test modules and separate controlled CSV |
| `evals/` | 176 | Frozen questions and keys, protocol, runners, both development passes, held-out outcomes, activity and scoring evidence |
| `docs/` | 14 | Milestones 1–10, safeguards, findings, demo and portfolio text |

## Content review and regeneration

The proposed set was checked for file sizes, symlinks, broken relative Markdown links, machine-specific user paths, sensitive filenames and common token or private-key patterns. The compressed catalog was inspected after decompression. Such pattern checks cannot rule out all sensitive content. The evaluation directories contain purposefully retained evidence from frozen trials. New replay directories are ignored. The original historical archives, uncompressed catalog and working application remain on disk outside the review bundle.

| Excluded material | Recovery path |
|---|---|
| Virtual environment, caches, logs and generated dbt targets | Reinstall the lock and rerun the relevant commands. Sample builds use temporary directories. |
| Original cohort working JSON | `python -m scripts.restore_cohort` decompresses and checks the included catalog. |
| Historical raw responses and manifests | Restore an existing archive backup for exact replay. Live requests cannot reproduce historical observations. For new dates only, use the full path in the README. |
| Warehouses and published databases | Use [Milestone 6](milestone-6.md) with compatible completed archives. A new execution creates a different publication ID. |
| Model weights, runtime, local identity and personal audit files | Follow [Milestone 8](milestone-8.md) for optional fresh setup. Never distribute the private runtime key. |
| Full inference reruns | [Milestone 9](milestone-9.md) requires the original matching publication, database bytes, archives and pinned runtime. Saved results remain inspectable without them. |

The original evaluation used one small, correlated test set. C completed 19/20 overall and 13/14 answerable tasks. Only 10/14 were both correct and fully verified. SQL and C tied on 12 shared tasks, with SQL much faster. A blocked model error remains a failed response. See the [case index](../evals/runs/held1/index.md) for the actual outcomes.
