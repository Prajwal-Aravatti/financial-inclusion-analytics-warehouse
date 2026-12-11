"""
Generates the synthetic loan portfolio and repayment data (invented data only).

Outputs to data/raw/:
  branches.csv, products.csv, borrower_segments.csv   reference data
  loans.csv                                           one row per loan
  loan_monthly_status.csv                             one row per loan per month
  repayments_digital.csv                              UPI / bank transfer payments, amounts in INR
  repayments_cash.csv                                 cash payments, amounts in PAISE (seeded problem)
  seeded_issues.json                                  list of problems injected on purpose
"""
import calendar
import json
import math
import random
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_LOANS = 50_000
START = date(2023, 1, 1)
LAST_DISB = date(2025, 11, 30)
END = date(2025, 12, 31)          # reporting window ends here
OUT = Path(__file__).resolve().parents[1] / "data" / "raw"

rnd = random.Random(SEED)
np_rng = np.random.default_rng(SEED)

STATES = {
    # state: (risk multiplier, digital adoption midpoint in months from Jan-2023)
    "Karnataka":     (0.9, 12),
    "Maharashtra":   (1.0, 14),
    "Tamil Nadu":    (0.8, 10),
    "Uttar Pradesh": (1.3, 20),
    "Bihar":         (1.5, 24),
}
BRANCH_CITIES = {
    "Karnataka":     ["Hubballi", "Dharwad", "Belagavi", "Mysuru", "Kalaburagi"],
    "Maharashtra":   ["Pune", "Nashik", "Nagpur", "Kolhapur", "Aurangabad"],
    "Tamil Nadu":    ["Madurai", "Coimbatore", "Salem", "Tiruchirappalli", "Tirunelveli"],
    "Uttar Pradesh": ["Lucknow", "Varanasi", "Kanpur", "Gorakhpur", "Prayagraj"],
    "Bihar":         ["Patna", "Gaya", "Muzaffarpur", "Bhagalpur", "Darbhanga"],
}
PRODUCTS = [
    # id, name, min amt, max amt, tenures, annual rate, base default prob
    ("P01", "JLG Microloan",        20_000,  60_000, [12, 18, 24], 0.22, 0.040),
    ("P02", "MSME Working Capital", 50_000, 300_000, [24, 36],     0.18, 0.070),
    ("P03", "Kisan Agri Loan",      30_000, 150_000, [12],         0.14, 0.090),
    ("P04", "Home Improvement",     50_000, 200_000, [24, 36],     0.16, 0.050),
]
PRODUCT_WEIGHTS = [0.45, 0.20, 0.20, 0.15]
SEGMENTS = [
    # id, name, risk multiplier, weight
    ("S01", "Women SHG Member",   0.8, 0.40),
    ("S02", "Smallholder Farmer", 1.3, 0.25),
    ("S03", "Micro-entrepreneur", 1.0, 0.25),
    ("S04", "Informal Salaried",  0.9, 0.10),
]

# seeded problems
MISSING_BRANCH = "BR18"            # Kanpur, Uttar Pradesh
MISSING_MONTH = "2024-08"
N_DUP_LOANS = 250
N_DUP_DIGITAL = 1_200
N_ORPHAN_PAYS = 15
N_MIXED_DATE_LOANS = 350
N_STALE_DPD = 50
STALE_DPD_MONTH = "2025-06"


def mi(d):                        # month index
    return d.year * 12 + d.month - 1


def mi_to_ym(m):
    return m // 12, m % 12 + 1


_ord_cache = {}


def ord_of(m, day):
    key = (m, day)
    if key not in _ord_cache:
        y, mo = mi_to_ym(m)
        _ord_cache[key] = date(y, mo, day).toordinal()
    return _ord_cache[key]


def month_end_ord(m):
    y, mo = mi_to_ym(m)
    return ord_of(m, calendar.monthrange(y, mo)[1])


def month_start_ord(m):
    return ord_of(m, 1)


def ym_str(m):
    y, mo = mi_to_ym(m)
    return f"{y}-{mo:02d}"


def build_branches():
    rows, i = [], 1
    for state, cities in BRANCH_CITIES.items():
        for city in cities:
            quality = float(np.clip(np_rng.lognormal(0, 0.35), 0.5, 2.2))
            rows.append(dict(branch_id=f"BR{i:02d}", branch_name=city, state=state, risk_factor=round(quality, 3)))
            i += 1
    return pd.DataFrame(rows)


def amortization(p, annual_rate, n):
    r = annual_rate / 12
    emi = p * r * (1 + r) ** n / ((1 + r) ** n - 1)
    bal = [p]
    for _ in range(n):
        bal.append(max(bal[-1] * (1 + r) - emi, 0.0))
    return round(emi, 2), np.array(bal)


def digital_prob(m, state):
    t = m - mi(START)
    mid = STATES[state][1]
    return 0.15 + 0.65 / (1 + math.exp(-(t - mid) / 5))


def pick_channel(m, state, partial):
    p = digital_prob(m, state) * (0.7 if partial else 1.0)
    if rnd.random() >= p:
        return "CASH"
    t = m - mi(START)
    upi_share = 0.60 + 0.30 * min(t / 35, 1)
    return "UPI" if rnd.random() < upi_share else "BANK_TRANSFER"


def borrower_type(p_default):
    r = rnd.random()
    if r < p_default:
        return "defaulter"
    if r < p_default + 2.2 * p_default:
        return "late"
    return "good"


def amount_paid(btype, k, default_at, total_due, emi):
    r = rnd.random()
    if btype == "good" or (btype == "defaulter" and k < default_at):
        return total_due if r < 0.97 else 0.0
    if btype == "late":
        if r < 0.25:
            return 0.0
        if r < 0.40:
            return 0.5 * total_due
        return total_due
    return 0.0 if r < 0.85 else 0.3 * emi            # defaulted


def simulate():
    branches = build_branches()
    br_state = dict(zip(branches.branch_id, branches.state))
    br_risk = dict(zip(branches.branch_id, branches.risk_factor))
    br_ids = branches.branch_id.tolist()
    br_w = np_rng.uniform(0.6, 1.4, len(br_ids))
    br_w = br_w / br_w.sum()

    n_months = mi(LAST_DISB) - mi(START) + 1
    m_w = np.linspace(1, 2, n_months)
    m_w = m_w / m_w.sum()
    end_m = mi(END)

    loans, status, pays = [], [], []
    pay_seq = 0

    for i in range(1, N_LOANS + 1):
        branch = br_ids[np_rng.choice(len(br_ids), p=br_w)]
        state = br_state[branch]
        prod = PRODUCTS[np_rng.choice(len(PRODUCTS), p=PRODUCT_WEIGHTS)]
        seg = SEGMENTS[np_rng.choice(len(SEGMENTS), p=[s[3] for s in SEGMENTS])]

        d_m = mi(START) + int(np_rng.choice(n_months, p=m_w))
        y, mo = mi_to_ym(d_m)
        d_day = rnd.randint(1, calendar.monthrange(y, mo)[1])
        disb = date(y, mo, d_day)
        due_day = min(d_day, 28)

        amt = round(rnd.uniform(prod[2], prod[3]) / 500) * 500
        n = rnd.choice(prod[4])
        emi, bal = amortization(amt, prod[5], n)

        # credit standards loosen over time, so later cohorts carry more risk
        cohort_risk = 0.6 + 1.4 * (d_m - mi(START)) / (n_months - 1)
        p_def = min(prod[6] * br_risk[branch] * STATES[state][0] * seg[2] * cohort_risk, 0.45)
        btype = borrower_type(p_def)
        default_at = rnd.randint(2, n) if btype == "defaulter" else 10**6

        loan_id = f"LN{i:06d}"
        loans.append(dict(
            loan_id=loan_id, borrower_id=f"CU{rnd.randint(1, 45_000):06d}", branch_id=branch,
            product_id=prod[0], segment_id=seg[0], disbursement_date=disb.isoformat(),
            loan_amount=amt, tenure_months=n, interest_rate=prod[5], emi=emi,
        ))

        cum_due = cum_paid = 0.0
        for k in range(1, n + 13):
            m = d_m + k
            if m > end_m:
                break
            due = emi if k <= n else 0.0
            overdue_open = round(max(cum_due - cum_paid, 0.0), 2)
            total_due = due + overdue_open
            if total_due < 0.01:
                break                                     # loan closed

            paid = round(min(amount_paid(btype, k, default_at, total_due, emi), total_due), 2)
            cum_due += due
            cum_paid += paid

            covered = cum_paid / emi
            outstanding = round(float(np.interp(covered, np.arange(n + 1), bal)), 2)
            oldest_unpaid = int(covered + 1e-9) + 1
            dpd = 0
            if oldest_unpaid <= min(k, n):
                dpd = max(month_end_ord(m) - ord_of(d_m + oldest_unpaid, due_day), 0)

            status.append((loan_id, branch, ym_str(m), k, round(due, 2), overdue_open, paid, outstanding, dpd))

            if paid > 0:
                partial = paid < total_due - 0.01
                parts = [paid]
                if rnd.random() < 0.12 and paid > 200:
                    a = round(paid * rnd.uniform(0.4, 0.7), 2)
                    parts = [a, round(paid - a, 2)]
                for amt_part in parts:
                    lo = max(month_start_ord(m), disb.toordinal() + 1)
                    hi = month_end_ord(m)
                    if due > 0 and not partial:
                        base = ord_of(m, due_day)
                        pd_ord = min(max(base + rnd.randint(-3, 2), lo), hi)
                    else:
                        pd_ord = rnd.randint(lo, hi)
                    pay_seq += 1
                    pays.append((f"PY{pay_seq:08d}", loan_id, branch, date.fromordinal(pd_ord).isoformat(),
                                 amt_part, pick_channel(m, state, partial or len(parts) > 1)))

            if dpd > 360:
                break                                     # written off

    loans = pd.DataFrame(loans)
    status = pd.DataFrame(status, columns=["loan_id", "branch_id", "report_month", "instalment_no", "instalment_due",
                                           "overdue_opening", "amount_paid", "outstanding_principal", "days_past_due"])
    pays = pd.DataFrame(pays, columns=["payment_id", "loan_id", "branch_id", "payment_date", "amount", "channel"])
    return branches, loans, status, pays


def seed_problems(loans, status, pays):
    issues = []

    # 1. missing month for one branch (source extract failed for that branch-month)
    s_mask = (status.branch_id == MISSING_BRANCH) & (status.report_month == MISSING_MONTH)
    p_mask = (pays.branch_id == MISSING_BRANCH) & (pays.payment_date.str[:7] == MISSING_MONTH)
    issues.append(dict(id="SP1", problem="Missing month for one branch",
                       detail=f"All {MISSING_MONTH} rows for branch {MISSING_BRANCH} removed from "
                              f"loan_monthly_status ({int(s_mask.sum())} rows) and repayments ({int(p_mask.sum())} rows)",
                       files=["loan_monthly_status.csv", "repayments_digital.csv", "repayments_cash.csv"]))
    status = status[~s_mask]
    pays = pays[~p_mask]

    # 2. stale reported DPD (servicing snapshot froze DPD at 0 for 50 delinquent loans in 2025-06)
    status = status.copy()
    stale_candidates = status[(status.report_month == STALE_DPD_MONTH) & (status.days_past_due > 30)]
    stale_idx = stale_candidates.sample(N_STALE_DPD, random_state=SEED).index
    status.loc[stale_idx, "days_past_due"] = 0
    issues.append(dict(id="SP6", problem="Stale reported DPD in monthly snapshot",
                       detail=f"{len(stale_idx)} delinquent loans in {STALE_DPD_MONTH} have days_past_due overwritten with 0",
                       files=["loan_monthly_status.csv"]))

    digital = pays[pays.channel != "CASH"].drop(columns="branch_id").copy()
    cash = pays[pays.channel == "CASH"].drop(columns="branch_id").copy()

    # 3. amounts in different units: cash system exports paise
    cash["amount"] = (cash["amount"] * 100).round().astype("int64")
    issues.append(dict(id="SP2", problem="Amounts in different units from one source",
                       detail=f"repayments_cash.csv amounts are in paise (x100); {len(cash)} rows affected",
                       files=["repayments_cash.csv"]))

    # 4. duplicate rows + 5. mixed date formats in loans.csv (DD-MM-YYYY vs ISO YYYY-MM-DD)
    dup_loans = loans.sample(N_DUP_LOANS, random_state=SEED)
    loans = loans.copy()
    non_dup_pool = loans[~loans.loan_id.isin(dup_loans.loan_id)]
    mixed_idx = non_dup_pool.sample(N_MIXED_DATE_LOANS, random_state=SEED).index
    loans.loc[mixed_idx, "disbursement_date"] = pd.to_datetime(
        loans.loc[mixed_idx, "disbursement_date"]
    ).dt.strftime("%d-%m-%Y")
    issues.append(dict(id="SP5", problem="Mixed date formats in loan master",
                       detail=f"{len(mixed_idx)} loans in loans.csv formatted as DD-MM-YYYY instead of YYYY-MM-DD",
                       files=["loans.csv"]))

    loans = pd.concat([loans, dup_loans]).sample(frac=1, random_state=SEED)
    dup_pays = digital.sample(N_DUP_DIGITAL, random_state=SEED)

    # 6. orphan payments referencing nonexistent loan IDs
    orphan_rows = []
    for j in range(1, N_ORPHAN_PAYS + 1):
        pdate = date(2025, rnd.randint(1, 12), rnd.randint(1, 28)).isoformat()
        amt = round(rnd.uniform(1_500, 7_500), 2)
        ch = "UPI" if j % 3 else "BANK_TRANSFER"
        orphan_rows.append((f"PY99{j:06d}", f"LN999{j:03d}", pdate, amt, ch))
    orphans_df = pd.DataFrame(orphan_rows, columns=digital.columns)
    issues.append(dict(id="SP4", problem="Orphan payment transactions",
                       detail=f"{N_ORPHAN_PAYS} payments in repayments_digital.csv reference unknown loan IDs (LN999001-LN999015)",
                       files=["repayments_digital.csv"]))

    digital = pd.concat([digital, dup_pays, orphans_df]).sort_values("payment_date", kind="stable")
    issues.append(dict(id="SP3", problem="Duplicate rows",
                       detail=f"{N_DUP_LOANS} loans duplicated in loans.csv; "
                              f"{N_DUP_DIGITAL} payments duplicated in repayments_digital.csv",
                       files=["loans.csv", "repayments_digital.csv"]))

    # keep seeded_issues.json ordered SP1..SP6
    issues.sort(key=lambda x: x["id"])
    return loans, status.drop(columns="branch_id"), digital, cash.sort_values("payment_date"), issues


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    branches, loans, status, pays = simulate()
    loans, status, digital, cash, issues = seed_problems(loans, status, pays)

    branches.drop(columns="risk_factor").to_csv(OUT / "branches.csv", index=False)
    pd.DataFrame([p[:2] + (p[5],) for p in PRODUCTS], columns=["product_id", "product_name", "interest_rate"]) \
        .to_csv(OUT / "products.csv", index=False)
    pd.DataFrame([s[:2] for s in SEGMENTS], columns=["segment_id", "segment_name"]) \
        .to_csv(OUT / "borrower_segments.csv", index=False)
    loans.to_csv(OUT / "loans.csv", index=False)
    status.to_csv(OUT / "loan_monthly_status.csv", index=False)
    digital.to_csv(OUT / "repayments_digital.csv", index=False)
    cash.to_csv(OUT / "repayments_cash.csv", index=False)
    (OUT / "seeded_issues.json").write_text(json.dumps(issues, indent=2))

    print(f"loans: {len(loans):,}  monthly rows: {len(status):,}  "
          f"digital payments: {len(digital):,}  cash payments: {len(cash):,}")


if __name__ == "__main__":
    main()
