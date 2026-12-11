"""
Hand check: recompute portfolio PAR30 for Dec-2025 (the headline tile on the dashboard)
straight from the raw CSVs with pandas, without touching dbt or the warehouse,
then compare with the value the pipeline produced.
"""
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
MONTH = "2025-12"

# independent route: raw files only
loans = pd.read_csv(RAW / "loans.csv").drop_duplicates()
status = pd.read_csv(RAW / "loan_monthly_status.csv")
snap = status[status.report_month == MONTH].merge(loans[["loan_id"]], on="loan_id")

denominator = snap.outstanding_principal.sum()
numerator = snap.loc[snap.days_past_due > 30, "outstanding_principal"].sum()
hand_par30 = numerator / denominator

# pipeline route: the KPI table the dashboard reads
with duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True) as con:
    wh = con.execute(f"""
        select sum(outstanding_dpd30) / sum(outstanding_total)
        from kpi.kpi_par where strftime(report_month, '%Y-%m') = '{MONTH}'""").fetchone()[0]

diff = abs(hand_par30 - float(wh))
result = "MATCH" if diff < 1e-9 else "MISMATCH"

report = f"""# Hand check: portfolio PAR30, {MONTH}

Recomputed from the raw CSVs with pandas (`hand_check.py`), independent of dbt.

| step | value |
|---|---|
| loan status rows for {MONTH} | {len(snap):,} |
| loans with DPD > 30 | {(snap.days_past_due > 30).sum():,} |
| outstanding principal, DPD > 30 (numerator) | ₹{numerator:,.2f} |
| total outstanding principal (denominator) | ₹{denominator:,.2f} |
| **PAR30 by hand** | **{hand_par30:.6%}** |
| PAR30 from kpi.kpi_par (dashboard) | {float(wh):.6%} |
| difference | {diff:.2e} |
| result | **{result}** |
"""
(ROOT / "docs" / "hand_check.md").write_text(report, encoding="utf-8")
print(f"hand check PAR30 {MONTH}: by hand {hand_par30:.4%}, pipeline {float(wh):.4%} -> {result}")
