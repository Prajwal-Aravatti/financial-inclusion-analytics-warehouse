-- average payment size = total INR collected via channel / number of payments via channel
select
    payment_month,
    channel,
    count(*)                       as payments,
    sum(amount_inr)                as value_inr,
    sum(amount_inr) / count(*)     as avg_payment_inr
from {{ ref('fct_repayment') }}
group by 1, 2
