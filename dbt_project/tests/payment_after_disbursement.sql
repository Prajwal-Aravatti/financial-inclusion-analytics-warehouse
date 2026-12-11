select r.payment_id, r.payment_date, l.disbursement_date
from {{ ref('fct_repayment') }} r
join {{ ref('stg_loans') }} l using (loan_id)
where l.disbursement_date is null or r.payment_date <= l.disbursement_date
