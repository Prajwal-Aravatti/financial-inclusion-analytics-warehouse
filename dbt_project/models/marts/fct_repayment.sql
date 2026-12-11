-- grain: one row per accepted payment transaction
select
    r.payment_id,
    cast(strftime(r.payment_date, '%Y%m%d') as integer) as payment_date_key,
    r.payment_date,
    date_trunc('month', r.payment_date)::date          as payment_month,
    r.loan_id,
    l.branch_id,
    l.product_id,
    l.segment_id,
    r.channel,
    r.channel <> 'CASH'                                as is_digital,
    r.amount_inr,
    r.source_system
from {{ ref('stg_repayments') }} r
left join {{ ref('stg_loans') }} l using (loan_id)
