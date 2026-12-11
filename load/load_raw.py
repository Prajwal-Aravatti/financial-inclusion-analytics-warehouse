"""Loads every raw CSV as-is into the `raw` schema of warehouse.duckdb (no cleaning here)."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "warehouse.duckdb"

TABLES = ["branches", "products", "borrower_segments", "loans",
          "loan_monthly_status", "repayments_digital", "repayments_cash"]


def main():
    con = duckdb.connect(str(DB))
    con.execute("create schema if not exists raw")
    for t in TABLES:
        con.execute(f"create or replace table raw.{t} as select * from read_csv('{RAW / (t + '.csv')}', header=true, sample_size=-1)")
        n = con.execute(f"select count(*) from raw.{t}").fetchone()[0]
        print(f"raw.{t:<22} {n:>10,} rows")
    con.close()


if __name__ == "__main__":
    main()
