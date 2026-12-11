"""
Profiles the raw schema before any modelling and writes docs/profiling_report.md.
The checks are written blind (they do not read seeded_issues.json); the comparison
with the seeded list is done only at the end.
"""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "warehouse.duckdb"), read_only=True)
q = lambda sql: con.execute(sql).fetchall()
one = lambda sql: con.execute(sql).fetchone()[0]

KEYS = {"loans": ["loan_id"], "loan_monthly_status": ["loan_id", "report_month"],
        "repayments_digital": ["payment_id"], "repayments_cash": ["payment_id"],
        "branches": ["branch_id"], "products": ["product_id"], "borrower_segments": ["segment_id"]}

lines, found = ["# Data profiling report (raw schema)\n"], []


def section(title):
    lines.append(f"\n## {title}\n")


section("Row counts, nulls and duplicates")
lines.append("| table | rows | null cells | fully duplicated rows | duplicated keys |")
lines.append("|---|---|---|---|---|")
for t, key in KEYS.items():
    cols = [r[0] for r in q(f"describe raw.{t}")]
    rows = one(f"select count(*) from raw.{t}")
    nulls = one("select " + " + ".join(f"count(*) - count({c})" for c in cols) + f" from raw.{t}")
    full_dups = rows - one(f"select count(*) from (select distinct * from raw.{t})")
    k = ", ".join(key)
    key_dups = rows - one(f"select count(*) from (select distinct {k} from raw.{t})")
    lines.append(f"| {t} | {rows:,} | {nulls} | {full_dups:,} | {key_dups:,} |")
    if full_dups:
        found.append(f"Duplicate rows in raw.{t}: {full_dups:,} exact copies")

section("Date format consistency")
non_iso_loans = one("""
    select count(*) from raw.loans
    where not regexp_matches(cast(disbursement_date as varchar), '^\\d{4}-\\d{2}-\\d{2}$')
""")
lines.append(f"- Non-ISO (`YYYY-MM-DD`) disbursement dates in `raw.loans`: {non_iso_loans:,}")
if non_iso_loans:
    found.append(f"Mixed date formats in raw.loans: {non_iso_loans:,} rows not in YYYY-MM-DD format")

section("Value ranges")
neg = one("select count(*) from raw.loan_monthly_status where amount_paid < 0 or instalment_due < 0") \
    + one("select count(*) from raw.repayments_digital where amount <= 0") \
    + one("select count(*) from raw.repayments_cash where amount <= 0")
over = one("select count(*) from raw.loan_monthly_status where amount_paid > instalment_due + overdue_opening + 0.01")
lines.append(f"- Zero or negative amounts: {neg}")
lines.append(f"- Months where paid exceeds instalment due plus overdue: {over}")
lines.append(f"- Report months: {one('select min(report_month) from raw.loan_monthly_status')} to "
             f"{one('select max(report_month) from raw.loan_monthly_status')}")
lines.append(f"- Payment dates: {one('select min(payment_date) from raw.repayments_digital')} to "
             f"{one('select max(payment_date) from raw.repayments_digital')}")

section("Payment size by source (units check)")
lines.append("| source | payments | median amount | mean amount |")
lines.append("|---|---|---|---|")
med = {}
for t in ["repayments_digital", "repayments_cash"]:
    n, m, a = con.execute(f"select count(*), median(amount), avg(amount) from raw.{t}").fetchone()
    med[t] = m
    lines.append(f"| {t} | {n:,} | {m:,.2f} | {a:,.2f} |")
ratio = med["repayments_cash"] / med["repayments_digital"]
lines.append(f"\nMedian cash / median digital = **{ratio:.1f}x**. Loan EMIs are 1k to 18k INR, "
             f"so a ratio near 100 means the cash source is in paise.")
if ratio > 10:
    found.append(f"Unit mismatch: cash payments are about {ratio:.0f}x larger than digital ones (likely paise)")

section("Branch-month coverage")
gaps = q("""
    with bm as (
        select l.branch_id, s.report_month, count(*) n
        from raw.loan_monthly_status s
        join (select distinct loan_id, branch_id from raw.loans) l using (loan_id)
        group by 1, 2),
    bounds as (select branch_id, min(report_month) lo, max(report_month) hi from bm group by 1),
    months as (select distinct report_month from raw.loan_monthly_status)
    select b.branch_id, m.report_month
    from bounds b join months m on m.report_month between b.lo and b.hi
    left join bm on bm.branch_id = b.branch_id and bm.report_month = m.report_month
    where bm.n is null order by 1, 2""")
if gaps:
    lines.append("Branch-months with no loan status rows inside the branch's active range:\n")
    for b, m in gaps:
        expected = one(f"""select round(avg(n)) from (select s.report_month, count(*) n from raw.loan_monthly_status s
                          join (select distinct loan_id, branch_id from raw.loans) l using (loan_id)
                          where l.branch_id = '{b}' and s.report_month in
                          (strftime(strptime('{m}', '%Y-%m') - interval 1 month, '%Y-%m'),
                           strftime(strptime('{m}', '%Y-%m') + interval 1 month, '%Y-%m')) group by 1)""")
        lines.append(f"- {b} {m} (neighbouring months have about {expected:,.0f} rows)")
        found.append(f"Missing month: branch {b} has no data for {m}")
else:
    lines.append("No gaps.")

section("Referential checks")
orphan = one("""select count(*) from (select loan_id from raw.repayments_digital union all
                select loan_id from raw.repayments_cash) p
                where loan_id not in (select loan_id from raw.loans)""")
early = one("""select count(*) from (select loan_id, payment_date from raw.repayments_digital union all
               select loan_id, payment_date from raw.repayments_cash) p
               join (select distinct loan_id,
                            coalesce(try_cast(disbursement_date as date), try_strptime(cast(disbursement_date as varchar), '%d-%m-%Y')::date) as disbursement_date
                     from raw.loans) l using (loan_id)
               where cast(p.payment_date as date) <= l.disbursement_date""")
lines.append(f"- Payments with unknown loan_id: {orphan}")
lines.append(f"- Payments on or before disbursement date: {early}")
if orphan:
    found.append(f"Orphan payments in raw repayments: {orphan:,} rows referencing unknown loan_id")

section("Schedule-derived DPD audit")
stale_dpd = one("""
    with loans_clean as (
        select distinct loan_id,
               coalesce(try_cast(disbursement_date as date), try_strptime(cast(disbursement_date as varchar), '%d-%m-%Y')::date) as disb_date,
               cast(tenure_months as integer) as tenure_months,
               cast(emi as double) as emi
        from raw.loans
    ),
    calc as (
        select m.days_past_due as reported_dpd,
               least(day(l.disb_date), 28) as due_day,
               date_trunc('month', l.disb_date)::date as disb_month,
               strptime(m.report_month || '-01', '%Y-%m-%d')::date as rep_month,
               least(cast(m.instalment_no as integer), l.tenure_months) as max_due_inst,
               (l.emi * least(cast(m.instalment_no as integer), l.tenure_months)
                - (m.overdue_opening + m.instalment_due - m.amount_paid)::double) as cum_paid_implied,
               l.emi
        from raw.loan_monthly_status m
        join loans_clean l using (loan_id)
    ),
    dpd_cmp as (
        select reported_dpd,
               case
                   when cast(floor((cum_paid_implied / emi) + 1e-9) as integer) + 1 <= max_due_inst then
                       greatest(
                           datediff('day',
                               make_date(
                                   year(disb_month + (cast(floor((cum_paid_implied / emi) + 1e-9) as integer) + 1) * interval 1 month)::integer,
                                   month(disb_month + (cast(floor((cum_paid_implied / emi) + 1e-9) as integer) + 1) * interval 1 month)::integer,
                                   due_day),
                               last_day(rep_month)), 0)
                   else 0
               end as expected_dpd
        from calc
    )
    select count(*) from dpd_cmp where reported_dpd <> expected_dpd
""")
lines.append(f"- Loan-month rows where reported DPD disagrees with contractual FIFO schedule: {stale_dpd:,}")
if stale_dpd:
    found.append(f"Stale reported DPD in raw.loan_monthly_status: {stale_dpd:,} rows disagree with FIFO schedule")

section("Issues found by profiling")
lines += [f"{i}. {f}" for i, f in enumerate(found, 1)]

section("Comparison with the seeded list")
seeded = json.loads((ROOT / "data" / "raw" / "seeded_issues.json").read_text(encoding="utf-8"))
keywords = {
    "SP1": "Missing month",
    "SP2": "Unit mismatch",
    "SP3": "Duplicate rows",
    "SP4": "Orphan payments",
    "SP5": "Mixed date formats",
    "SP6": "Stale reported DPD",
}
lines.append("| seeded | problem | found by profiling |")
lines.append("|---|---|---|")
for s in seeded:
    hit = any(f.startswith(keywords[s["id"]]) for f in found)
    lines.append(f"| {s['id']} | {s['problem']} | {'yes' if hit else 'NO'} |")

out = ROOT / "docs" / "profiling_report.md"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
