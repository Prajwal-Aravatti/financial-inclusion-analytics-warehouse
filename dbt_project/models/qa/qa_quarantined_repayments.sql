-- SP4: payments referencing unknown loan_ids quarantined out of fact tables
with all_raw as (
    select payment_id, loan_id, cast(payment_date as date) as payment_date,
           cast(amount as decimal(14, 2)) as amount_inr,
           upper(channel) as channel, 'digital_gateway' as source_system
    from {{ source('raw', 'repayments_digital') }}
    union all
    select payment_id, loan_id, cast(payment_date as date) as payment_date,
           cast(amount / 100.0 as decimal(14, 2)) as amount_inr,
           upper(channel) as channel, 'branch_cash_system' as source_system
    from {{ source('raw', 'repayments_cash') }}
)

select
    r.*,
    'orphan_loan_id' as quarantine_reason
from all_raw r
left join {{ ref('stg_loans') }} l using (loan_id)
where l.loan_id is null
qualify row_number() over (partition by r.payment_id order by r.source_system) = 1
