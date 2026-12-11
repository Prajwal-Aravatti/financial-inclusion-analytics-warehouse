-- fact days_past_due must match the contractual FIFO schedule
select f.loan_id, f.report_month, f.days_past_due, s.expected_dpd
from {{ ref('fct_loan_monthly') }} f
join {{ ref('stg_loan_monthly') }} s using (loan_id, report_month)
where s.expected_dpd is null or f.days_past_due <> s.expected_dpd
