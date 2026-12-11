with valid_loans as (select distinct loan_id from {{ source('raw', 'loans') }}),
raw_n as (
    select
        (select count(distinct payment_id) from {{ source('raw', 'repayments_digital') }} where loan_id in (select loan_id from valid_loans))
      + (select count(distinct payment_id) from {{ source('raw', 'repayments_cash') }} where loan_id in (select loan_id from valid_loans)) as n
)
select r.n as raw_n, (select count(*) from {{ ref('fct_repayment') }}) as fct_n
from raw_n r
where r.n <> (select count(*) from {{ ref('fct_repayment') }})
