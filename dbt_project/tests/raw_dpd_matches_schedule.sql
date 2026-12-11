-- SP6 detector on raw data: reported days_past_due disagrees with FIFO schedule
{{ config(severity='warn') }}
select loan_id, report_month, reported_dpd, expected_dpd
from {{ ref('stg_loan_monthly') }}
where expected_dpd is not null and reported_dpd <> expected_dpd
