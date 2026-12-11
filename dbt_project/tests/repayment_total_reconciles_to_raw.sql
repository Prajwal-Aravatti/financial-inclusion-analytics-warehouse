-- fact total = valid raw total after removing exact duplicates, excluding orphans, and converting paise to INR
with valid_loans as (select distinct loan_id from {{ source('raw', 'loans') }}),
raw_total as (
    select
        (select sum(amount) from (select distinct * from {{ source('raw', 'repayments_digital') }}) where loan_id in (select loan_id from valid_loans))
      + (select sum(amount) / 100.0 from (select distinct * from {{ source('raw', 'repayments_cash') }}) where loan_id in (select loan_id from valid_loans))
        as amt
),
fct_total as (select sum(amount_inr) as amt from {{ ref('fct_repayment') }})
select r.amt as raw_amt, f.amt as fct_amt
from raw_total r, fct_total f
where abs(r.amt - f.amt) > 1
