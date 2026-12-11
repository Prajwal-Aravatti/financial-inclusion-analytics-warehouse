-- SP3: exact duplicate loan rows are dropped, one row per loan_id kept
-- SP5: DD-MM-YYYY disbursement dates normalized to ISO date
with parsed as (
    select
        loan_id,
        borrower_id,
        branch_id,
        product_id,
        segment_id,
        {% if var('fix_dates', true) %}
        coalesce(
            try_cast(disbursement_date as date),
            try_strptime(cast(disbursement_date as varchar), '%d-%m-%Y')::date
        ) as disbursement_date,
        {% else %}
        try_cast(disbursement_date as date) as disbursement_date,
        {% endif %}
        cast(loan_amount as decimal(14, 2)) as loan_amount,
        cast(tenure_months as integer)      as tenure_months,
        cast(interest_rate as double)       as interest_rate,
        cast(emi as decimal(14, 2))         as emi
    from {{ source('raw', 'loans') }}
)

select
    loan_id,
    borrower_id,
    branch_id,
    product_id,
    segment_id,
    disbursement_date,
    date_trunc('month', disbursement_date)::date as disbursement_month,
    loan_amount,
    tenure_months,
    interest_rate,
    emi
from parsed
{% if var('fix_duplicates', true) %}
qualify row_number() over (partition by loan_id order by disbursement_date) = 1
{% endif %}
