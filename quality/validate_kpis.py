"""
Independent end-to-end KPI validation: recomputes every required KPI directly from raw CSVs
with pandas and verifies exact reconciliation against DuckDB warehouse tables (kpi.* and qa.*).
Writes docs/kpi_validation.md.
"""
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "warehouse.duckdb"
SNAP = "2025-12"


def parse_loans():
    loans = pd.read_csv(RAW / "loans.csv")
    d1 = pd.to_datetime(loans["disbursement_date"], format="%Y-%m-%d", errors="coerce")
    d2 = pd.to_datetime(loans["disbursement_date"], format="%d-%m-%Y", errors="coerce")
    loans["disb_dt"] = d1.fillna(d2)
    loans = loans.sort_values("disb_dt").drop_duplicates("loan_id", keep="first")
    loans["disbursement_month"] = loans["disb_dt"].dt.to_period("M").dt.to_timestamp()
    return loans


def recompute_dpd(status, loans):
    m = status.merge(loans[["loan_id", "disb_dt", "tenure_months", "emi"]], on="loan_id", how="inner")
    rep_dt = pd.to_datetime(m["report_month"] + "-01")
    month_end = rep_dt + pd.offsets.MonthEnd(0)
    due_day = m["disb_dt"].dt.day.clip(upper=28)
    max_due = m[["instalment_no", "tenure_months"]].min(axis=1)
    cum_paid = m["emi"] * max_due - (m["overdue_opening"] + m["instalment_due"] - m["amount_paid"])
    oldest_unpaid = (cum_paid / m["emi"] + 1e-9).astype(int) + 1

    disb_m = m["disb_dt"].dt.to_period("M")
    exp_dpd = pd.Series(0, index=m.index, dtype="int64")
    late = oldest_unpaid <= max_due
    if late.any():
        due_ym = disb_m[late] + oldest_unpaid[late]
        due_dates = pd.to_datetime(
            dict(year=due_ym.dt.year, month=due_ym.dt.month, day=due_day[late])
        )
        exp_dpd.loc[late] = (month_end[late] - due_dates).dt.days.clip(lower=0)
    m["expected_dpd"] = exp_dpd
    return m


def main():
    loans = parse_loans()
    valid_ids = set(loans["loan_id"])
    status = pd.read_csv(RAW / "loan_monthly_status.csv")
    status_valid = recompute_dpd(status, loans)

    # 1. PAR30, PAR90 & Collection Efficiency (Dec-2025)
    s25 = status_valid[status_valid["report_month"] == SNAP]
    raw_out = float(s25["outstanding_principal"].sum())
    raw_dpd30 = float(s25.loc[s25["expected_dpd"] > 30, "outstanding_principal"].sum())
    raw_dpd90 = float(s25.loc[s25["expected_dpd"] > 90, "outstanding_principal"].sum())
    raw_par30 = raw_dpd30 / raw_out
    raw_par90 = raw_dpd90 / raw_out

    raw_paid = float(s25["amount_paid"].sum())
    raw_due = float(s25["instalment_due"].sum())
    raw_open_arr = float(s25["overdue_opening"].sum())
    raw_ce_sched = raw_paid / raw_due
    raw_ce_total = raw_paid / (raw_due + raw_open_arr)

    # 2. Repayment Vintage across all cohort x MOB cells
    s_sorted = status_valid.sort_values(["loan_id", "report_month"]).copy()
    s_sorted["prev_out"] = s_sorted.groupby("loan_id")["outstanding_principal"].shift(1)
    s_sorted["principal_repaid"] = s_sorted["prev_out"].fillna(
        s_sorted["loan_id"].map(loans.set_index("loan_id")["loan_amount"])
    ) - s_sorted["outstanding_principal"]
    s_sorted["cohort_month"] = s_sorted["loan_id"].map(loans.set_index("loan_id")["disbursement_month"])
    rep_p = pd.to_datetime(s_sorted["report_month"] + "-01").dt.to_period("M")
    coh_p = s_sorted["cohort_month"].dt.to_period("M")
    s_sorted["months_on_book"] = (rep_p - coh_p).apply(lambda x: x.n)

    coh_base = loans.groupby("disbursement_month")["loan_amount"].sum()
    vin_raw = s_sorted.groupby(["cohort_month", "months_on_book"], as_index=False)["principal_repaid"].sum()
    vin_raw["cum_repaid"] = vin_raw.groupby("cohort_month")["principal_repaid"].cumsum()
    vin_raw["repayment_rate"] = vin_raw["cum_repaid"] / vin_raw["cohort_month"].map(coh_base)

    # 3. Repayments: Digital share, growth, and channel averages
    dig = pd.read_csv(RAW / "repayments_digital.csv")
    cash = pd.read_csv(RAW / "repayments_cash.csv")
    cash["amount"] = cash["amount"] / 100.0
    pays = pd.concat([dig, cash], ignore_index=True).drop_duplicates("payment_id", keep="first")
    orphans_raw = pays[~pays["loan_id"].isin(valid_ids)]
    pays_valid = pays[pays["loan_id"].isin(valid_ids)].copy()
    pays_valid["payment_month"] = pd.to_datetime(pays_valid["payment_date"]).dt.to_period("M").dt.to_timestamp()
    pays_valid["is_digital"] = pays_valid["channel"].str.upper() != "CASH"

    dm_raw = pays_valid.groupby("payment_month").agg(
        total_value=("amount", "sum"),
        digital_value=("amount", lambda x: x[pays_valid.loc[x.index, "is_digital"]].sum()),
        total_count=("payment_id", "count"),
        digital_count=("is_digital", "sum"),
    ).sort_index()
    dm_raw["share_val"] = dm_raw["digital_value"] / dm_raw["total_value"]
    dm_raw["share_cnt"] = dm_raw["digital_count"] / dm_raw["total_count"]
    dm_raw["sh_val_mom"] = dm_raw["share_val"] / dm_raw["share_val"].shift(1) - 1
    dm_raw["sh_val_yoy"] = dm_raw["share_val"] / dm_raw["share_val"].shift(12) - 1
    dm_raw["val_mom"] = dm_raw["digital_value"] / dm_raw["digital_value"].shift(1) - 1
    dm_raw["val_yoy"] = dm_raw["digital_value"] / dm_raw["digital_value"].shift(12) - 1

    ch_raw = pays_valid.groupby("channel")["amount"].agg(["count", "sum", "mean"])

    # Compare against warehouse tables
    with duckdb.connect(str(DB), read_only=True) as con:
        wh_par30, wh_par90 = con.execute(
            f"""select sum(outstanding_dpd30) / sum(outstanding_total),
                       sum(outstanding_dpd90) / sum(outstanding_total)
                from kpi.kpi_par where strftime(report_month, '%Y-%m') = '{SNAP}'"""
        ).fetchone()
        wh_ce_sched, wh_ce_tot = con.execute(
            f"""select sum(collected) / sum(scheduled_due),
                       sum(collected) / sum(scheduled_due + overdue_opening)
                from kpi.kpi_collection_efficiency where strftime(report_month, '%Y-%m') = '{SNAP}'"""
        ).fetchone()
        wh_vin = con.execute(
            "select cohort_month, months_on_book, repayment_rate from kpi.kpi_vintage"
        ).df()
        wh_dm = con.execute(
            """select payment_month, digital_share_value, digital_share_count,
                      share_value_mom_growth, share_value_yoy_growth,
                      digital_value_mom_growth, digital_value_yoy_growth
               from kpi.kpi_digital_share order by 1"""
        ).df().set_index("payment_month")
        wh_ch = con.execute(
            """select channel, sum(payments) as count, sum(value_inr) as sum,
                      sum(value_inr) / sum(payments) as mean
               from kpi.kpi_payment_size_by_channel group by 1"""
        ).df().set_index("channel")
        qa_orph = con.execute("select count(*) from qa.qa_quarantined_repayments").fetchone()[0]
        qa_dpd = con.execute("select count(*) from qa.qa_dpd_discrepancies").fetchone()[0]

    vin_cmp = vin_raw.merge(wh_vin, on=["cohort_month", "months_on_book"], suffixes=("_raw", "_wh"))
    vin_diff = float((vin_cmp["repayment_rate_raw"] - vin_cmp["repayment_rate_wh"]).abs().max())

    dm_diff = max(
        float((dm_raw["share_val"] - wh_dm["digital_share_value"]).abs().max()),
        float((dm_raw["share_cnt"] - wh_dm["digital_share_count"]).abs().max()),
        float((dm_raw["sh_val_mom"] - wh_dm["share_value_mom_growth"]).abs().max()),
        float((dm_raw["sh_val_yoy"] - wh_dm["share_value_yoy_growth"]).abs().max()),
        float((dm_raw["val_mom"] - wh_dm["digital_value_mom_growth"]).abs().max()),
        float((dm_raw["val_yoy"] - wh_dm["digital_value_yoy_growth"]).abs().max()),
    )
    ch_diff = float((ch_raw - wh_ch).abs().max().max())

    rows = [
        ("PAR30 (Dec-2025)", f"{raw_par30:.6%}", f"{float(wh_par30):.6%}", f"{abs(raw_par30 - float(wh_par30)):.2e}"),
        ("PAR90 (Dec-2025)", f"{raw_par90:.6%}", f"{float(wh_par90):.6%}", f"{abs(raw_par90 - float(wh_par90)):.2e}"),
        ("Collection efficiency vs scheduled due (Dec-2025)", f"{raw_ce_sched:.6%}", f"{float(wh_ce_sched):.6%}", f"{abs(raw_ce_sched - float(wh_ce_sched)):.2e}"),
        ("Total collection efficiency incl. opening arrears (Dec-2025)", f"{raw_ce_total:.6%}", f"{float(wh_ce_tot):.6%}", f"{abs(raw_ce_total - float(wh_ce_tot)):.2e}"),
        (f"Vintage curves ({len(vin_cmp)} cohort x MOB cells)", "all cells", "all cells", f"{vin_diff:.2e}"),
        (f"Digital shares & MoM/YoY series ({len(dm_raw)} months)", f"{dm_raw['share_val'].iloc[-1]:.2%} val / {dm_raw['share_cnt'].iloc[-1]:.2%} cnt", f"{wh_dm['digital_share_value'].iloc[-1]:.2%} / {wh_dm['digital_share_count'].iloc[-1]:.2%}", f"{dm_diff:.2e}"),
        ("Average payment size by channel (UPI / BANK_TRANSFER / CASH)", ", ".join(f"{k}: ₹{v:,.2f}" for k, v in sorted(ch_raw["mean"].items())), ", ".join(f"{k}: ₹{v:,.2f}" for k, v in sorted(wh_ch["mean"].items())), f"{ch_diff:.2e}"),
        ("QA orphan payments quarantined", f"{len(orphans_raw):,}", f"{qa_orph:,}", f"{abs(len(orphans_raw) - qa_orph)}"),
        ("QA stale DPD discrepancies caught & corrected", f"{int((status_valid['days_past_due'] != status_valid['expected_dpd']).sum()):,}", f"{qa_dpd:,}", f"{abs(int((status_valid['days_past_due'] != status_valid['expected_dpd']).sum()) - qa_dpd)}"),
    ]

    lines = [
        "# Independent end-to-end KPI validation\n",
        "All metrics recalculated in Pandas directly from `data/raw/*.csv` and compared against `warehouse.duckdb` (`kpi.*` and `qa.*`).\n",
        "| KPI / check | raw pandas | warehouse | max abs diff |",
        "|---|---|---|---|",
    ]
    for name, r_val, w_val, d_val in rows:
        lines.append(f"| {name} | {r_val} | {w_val} | {d_val} |")

    out = ROOT / "docs" / "kpi_validation.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"kpi_validation.md written ({len(rows)} checks, max numeric diff <= {max(dm_diff, vin_diff, ch_diff):.2e})")


if __name__ == "__main__":
    main()
