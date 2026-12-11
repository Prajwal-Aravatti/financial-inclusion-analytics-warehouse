select
    (select count(distinct loan_id) from {{ source('raw', 'loans') }}) as raw_loans,
    (select count(*) from {{ ref('stg_loans') }})                     as model_loans
where raw_loans <> model_loans
