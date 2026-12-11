select loan_id, report_month, count(*) n
from {{ ref('fct_loan_monthly') }}
group by 1, 2
having count(*) > 1
