select f.loan_id, f.report_month, f.outstanding_principal, l.loan_amount
from {{ ref('fct_loan_monthly') }} f
join {{ ref('stg_loans') }} l using (loan_id)
where f.outstanding_principal > l.loan_amount
