-- repayment vintage = cumulative principal repaid by month-on-book m / principal disbursed, per cohort
with cohort as (
    select disbursement_month, count(*) as loans, sum(loan_amount) as disbursed
    from {{ ref('stg_loans') }}
    group by 1
),

by_mob as (
    select disbursement_month, months_on_book, sum(principal_repaid) as principal_repaid
    from {{ ref('fct_loan_monthly') }}
    group by 1, 2
)

select
    m.disbursement_month                    as cohort_month,
    m.months_on_book,
    c.loans,
    c.disbursed,
    sum(m.principal_repaid) over w          as cum_principal_repaid,
    sum(m.principal_repaid) over w / c.disbursed as repayment_rate
from by_mob m
join cohort c using (disbursement_month)
window w as (partition by m.disbursement_month order by m.months_on_book)
