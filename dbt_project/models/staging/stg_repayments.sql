-- one row per accepted payment from both source systems, all amounts in INR
with digital as (
    select payment_id, loan_id, cast(payment_date as date) as payment_date,
           cast(amount as decimal(14, 2)) as amount_inr,
           upper(channel) as channel, 'digital_gateway' as source_system
    from {{ source('raw', 'repayments_digital') }}
),

cash as (
    -- SP2: cash system exports paise, convert to rupees
    select payment_id, loan_id, cast(payment_date as date) as payment_date,
           cast(amount / {{ 100.0 if var('fix_units', true) else 1 }} as decimal(14, 2)) as amount_inr,
           upper(channel) as channel, 'branch_cash_system' as source_system
    from {{ source('raw', 'repayments_cash') }}
),

unioned as (
    select * from digital
    union all
    select * from cash
),

deduped as (
    -- SP3: exact duplicate payments are dropped
    select *
    from unioned
    {% if var('fix_duplicates', true) %}
    qualify row_number() over (partition by payment_id order by source_system) = 1
    {% endif %}
)

-- SP4: orphan payments (unknown loan_id) are quarantined in qa.qa_quarantined_repayments
select d.*
from deduped d
{% if var('fix_orphans', true) %}
where exists (
    select 1 from {{ ref('stg_loans') }} l where l.loan_id = d.loan_id
)
{% endif %}
