-- grain: one row per loan per calendar month (month-end snapshot)
with s as (
    select
        m.loan_id,
        m.report_month,
        m.instalment_no,
        m.instalment_due,
        m.overdue_opening,
        m.amount_paid,
        m.outstanding_principal,
        m.days_past_due,
        l.branch_id,
        l.product_id,
        l.segment_id,
        l.disbursement_month,
        l.loan_amount,
        lag(m.outstanding_principal) over (partition by m.loan_id order by m.report_month) as prev_outstanding
    from {{ ref('stg_loan_monthly') }} m
    join {{ ref('stg_loans') }} l using (loan_id)
)

select
    loan_id,
    cast(strftime(last_day(report_month), '%Y%m%d') as integer) as month_key,
    report_month,
    branch_id,
    product_id,
    segment_id,
    disbursement_month,
    datediff('month', disbursement_month, report_month)         as months_on_book,
    loan_amount,
    instalment_no,
    instalment_due,
    overdue_opening,
    amount_paid,
    outstanding_principal,
    coalesce(prev_outstanding, loan_amount) - outstanding_principal as principal_repaid,
    days_past_due,
    case
        when days_past_due = 0  then '0'
        when days_past_due <= 30 then '1-30'
        when days_past_due <= 60 then '31-60'
        when days_past_due <= 90 then '61-90'
        else '90+'
    end as dpd_bucket
from s
