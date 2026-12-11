-- same coverage rule on the fact table; the gap is kept (not imputed), so this stays as a warning
{{ config(severity='warn') }}
with bm as (
    select branch_id, report_month from {{ ref('fct_loan_monthly') }} group by 1, 2
),
bounds as (select branch_id, min(report_month) lo, max(report_month) hi from bm group by 1),
months as (select distinct report_month from {{ ref('fct_loan_monthly') }})
select b.branch_id, m.report_month
from bounds b
join months m on m.report_month between b.lo and b.hi
left join bm on bm.branch_id = b.branch_id and bm.report_month = m.report_month
where bm.branch_id is null
