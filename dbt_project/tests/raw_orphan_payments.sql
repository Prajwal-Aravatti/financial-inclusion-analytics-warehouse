-- SP4 detector on raw data: payments referencing unknown loan_ids
{{ config(severity='warn') }}
select payment_id, loan_id, payment_date, amount, channel
from (
    select payment_id, loan_id, payment_date, amount, channel from {{ source('raw', 'repayments_digital') }}
    union all
    select payment_id, loan_id, payment_date, amount, channel from {{ source('raw', 'repayments_cash') }}
) p
where loan_id not in (select loan_id from {{ source('raw', 'loans') }})
