-- after unit conversion every source should have an average payment within a plausible INR range
select source_system, avg(amount_inr) as avg_inr
from {{ ref('fct_repayment') }}
group by 1
having avg(amount_inr) not between 500 and 50000
