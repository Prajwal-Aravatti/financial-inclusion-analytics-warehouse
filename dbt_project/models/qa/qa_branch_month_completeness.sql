-- SP1: branch x month completeness matrix (missing feeds flagged, never imputed)
with bm_status as (
    select l.branch_id, m.report_month, count(*) as status_rows, sum(m.amount_paid) as servicing_paid_inr
    from {{ ref('stg_loan_monthly') }} m
    join {{ ref('stg_loans') }} l using (loan_id)
    group by 1, 2
),
bm_tx as (
    select l.branch_id, date_trunc('month', r.payment_date)::date as report_month,
           count(*) as payment_rows, sum(r.amount_inr) as payment_paid_inr
    from {{ ref('stg_repayments') }} r
    join {{ ref('stg_loans') }} l using (loan_id)
    group by 1, 2
),
bounds as (
    select branch_id, min(report_month) as first_month, max(report_month) as last_month
    from bm_status
    group by 1
),
months as (
    select distinct report_month from {{ ref('stg_loan_monthly') }}
)

select
    b.branch_id,
    d.branch_name,
    d.state,
    m.report_month,
    coalesce(s.status_rows, 0) as status_rows,
    coalesce(t.payment_rows, 0) as payment_rows,
    coalesce(s.servicing_paid_inr, 0) as servicing_paid_inr,
    coalesce(t.payment_paid_inr, 0) as payment_paid_inr,
    coalesce(s.status_rows, 0) > 0 and coalesce(t.payment_rows, 0) > 0 as is_complete
from bounds b
join {{ ref('dim_branch') }} d using (branch_id)
join months m on m.report_month between b.first_month and b.last_month
left join bm_status s on s.branch_id = b.branch_id and s.report_month = m.report_month
left join bm_tx t on t.branch_id = b.branch_id and t.report_month = m.report_month
