-- accepted payments + quarantined payments must reconcile to all distinct raw payments
with raw_all as (
    select
        (select count(distinct payment_id) from {{ source('raw', 'repayments_digital') }})
      + (select count(distinct payment_id) from {{ source('raw', 'repayments_cash') }}) as raw_n,
        (select sum(amount) from (select distinct * from {{ source('raw', 'repayments_digital') }}))
      + (select sum(amount) / 100.0 from (select distinct * from {{ source('raw', 'repayments_cash') }})) as raw_amt
),
wh as (
    select
        (select count(*) from {{ ref('fct_repayment') }})
      + (select count(*) from {{ ref('qa_quarantined_repayments') }}) as wh_n,
        (select coalesce(sum(amount_inr), 0) from {{ ref('fct_repayment') }})
      + (select coalesce(sum(amount_inr), 0) from {{ ref('qa_quarantined_repayments') }}) as wh_amt
)
select *
from raw_all, wh
where raw_n <> wh_n or abs(raw_amt - wh_amt) > 1
