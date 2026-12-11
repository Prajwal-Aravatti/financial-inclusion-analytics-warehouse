-- cumulative repayment can only rise with months on book and never exceed 100%
select *
from (
    select *, lag(repayment_rate) over (partition by cohort_month order by months_on_book) as prev_rate
    from {{ ref('kpi_vintage') }}
)
where repayment_rate > 1.0001 or repayment_rate < prev_rate - 0.0001
