-- SP5 detector on raw data: disbursement dates not formatted as ISO YYYY-MM-DD
{{ config(severity='warn') }}
select loan_id, disbursement_date
from {{ source('raw', 'loans') }}
where not regexp_matches(cast(disbursement_date as varchar), '^\d{4}-\d{2}-\d{2}$')
