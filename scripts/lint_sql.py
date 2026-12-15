"""Lint raw DuckDB SQL and dbt queries against an isolated offline sample."""
import os
from pathlib import Path
import subprocess
import tempfile

from scripts import sample


def main():
    subprocess.run(["sqlfluff", "lint", "--templater", "placeholder", "src/warehouse"], check=True)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "baseline"
        sample.build_snapshot(folder, sample.snapshot("baseline.json"),
                              sample.EXPECTED[0], sample.EXPECTED[2])
        # dbt loads macros when compiling their calling models and tests.
        env = dict(os.environ, DBT_ENGINE_PROFILES_DIR=str(folder), DBT_PROFILES_DIR=str(folder))
        subprocess.run(["sqlfluff", "lint", "dbt/models", "dbt/tests"], env=env, check=True)


if __name__ == "__main__":
    main()
