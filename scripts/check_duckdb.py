from pathlib import Path

import duckdb


def main():
    database = Path(__file__).resolve().parents[1] / ".local" / "smoke.duckdb"
    database.parent.mkdir(exist_ok=True)

    with duckdb.connect(str(database)) as connection:
        connection.execute("create or replace table duckdb_smoke as select 42 as answer")

    with duckdb.connect(str(database), read_only=True) as connection:
        rows = connection.execute("select answer from duckdb_smoke").fetchall()

    if rows != [(42,)]:
        raise SystemExit(f"DuckDB persistence check failed. Expected [(42,)], got {rows!r}.")

    print("DuckDB persistence check passed. Reopened the database and read 42.")


if __name__ == "__main__":
    main()
