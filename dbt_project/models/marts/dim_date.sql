with days as (
    select range::date as d
    from range(date '2023-01-01', date '2026-01-01', interval 1 day)
)
select
    cast(strftime(d, '%Y%m%d') as integer) as date_key,
    d                                      as full_date,
    year(d)                                as year,
    quarter(d)                             as quarter,
    month(d)                               as month,
    strftime(d, '%b')                      as month_name,
    strftime(d, '%Y-%m')                   as year_month,
    date_trunc('month', d)::date           as month_start,
    d = last_day(d)                        as is_month_end
from days
