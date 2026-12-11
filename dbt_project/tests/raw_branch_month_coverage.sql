-- SP1 detector on raw data: every branch must report every month between its first and last month
{{ config(severity='warn') }}
with bm as (
    select l.branch_id, s.report_month
    from {{ source('raw', 'loan_monthly_status') }} s
    join (select distinct loan_id, branch_id from {{ source('raw', 'loans') }}) l using (loan_id)
    group by 1, 2
),
bounds as (select branch_id, min(report_month) lo, max(report_month) hi from bm group by 1),
months as (select distinct report_month from {{ source('raw', 'loan_monthly_status') }})
select b.branch_id, m.report_month
from bounds b
join months m on m.report_month between b.lo and b.hi
left join bm on bm.branch_id = b.branch_id and bm.report_month = m.report_month
where bm.branch_id is null
