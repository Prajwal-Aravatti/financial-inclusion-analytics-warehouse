-- instalments paid never exceed what was due (current instalment + opening overdue)
select *
from {{ ref('fct_loan_monthly') }}
where amount_paid > instalment_due + overdue_opening + 0.01
