-- digital = UPI + bank transfer. Reports both share growth and digital collection volume growth
with monthly as (
    select
        payment_month,
        sum(amount_inr)                                 as total_value,
        sum(amount_inr) filter (where is_digital)       as digital_value,
        count(*)                                        as total_count,
        count(*) filter (where is_digital)              as digital_count
    from {{ ref('fct_repayment') }}
    group by 1
),

shares as (
    select *,
        digital_value / total_value                     as digital_share_value,
        digital_count::double / total_count             as digital_share_count
    from monthly
)

select
    s.*,
    s.digital_share_value / lag(s.digital_share_value, 1)  over w - 1 as share_value_mom_growth,
    s.digital_share_value / lag(s.digital_share_value, 12) over w - 1 as share_value_yoy_growth,
    s.digital_share_count / lag(s.digital_share_count, 1)  over w - 1 as share_count_mom_growth,
    s.digital_share_count / lag(s.digital_share_count, 12) over w - 1 as share_count_yoy_growth,
    s.digital_value / nullif(lag(s.digital_value, 1)  over w, 0) - 1  as digital_value_mom_growth,
    s.digital_value / nullif(lag(s.digital_value, 12) over w, 0) - 1  as digital_value_yoy_growth,
    s.digital_count::double / nullif(lag(s.digital_count, 1)  over w, 0) - 1 as digital_count_mom_growth,
    s.digital_count::double / nullif(lag(s.digital_count, 12) over w, 0) - 1 as digital_count_yoy_growth
from shares s
window w as (order by s.payment_month)
