-- SP2 detector on raw data: median payment of each source should be within 5x of the others
{{ config(severity='warn') }}
with med as (
    select 'digital' as src, median(amount) as m from {{ source('raw', 'repayments_digital') }}
    union all
    select 'cash', median(amount) from {{ source('raw', 'repayments_cash') }}
)
select max(m) / min(m) as ratio from med having max(m) / min(m) > 5
