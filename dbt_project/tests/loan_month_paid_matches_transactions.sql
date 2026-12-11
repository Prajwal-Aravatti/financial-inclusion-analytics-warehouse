-- amount_paid in the monthly snapshot must equal the sum of payment transactions for that loan-month
with tx as (
    select loan_id, payment_month as report_month, sum(amount_inr) as tx_amt
    from {{ ref('fct_repayment') }}
    group by 1, 2
)
select f.loan_id, f.report_month, f.amount_paid, tx.tx_amt
from {{ ref('fct_loan_monthly') }} f
full join tx using (loan_id, report_month)
where abs(coalesce(f.amount_paid, 0) - coalesce(tx.tx_amt, 0)) > 0.05
