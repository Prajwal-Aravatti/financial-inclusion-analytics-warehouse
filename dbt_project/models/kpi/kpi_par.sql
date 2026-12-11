-- PAR30 = outstanding principal of loans with DPD > 30 / total outstanding principal (same for 90)
-- numerators and denominators are kept at branch x product x segment grain so any roll-up stays exact
select
    f.report_month,
    b.state,
    f.branch_id,
    b.branch_name,
    f.product_id,
    p.product_name,
    f.segment_id,
    s.segment_name,
    count(*) filter (where f.outstanding_principal > 0)                  as active_loans,
    sum(f.outstanding_principal)                                         as outstanding_total,
    sum(f.outstanding_principal) filter (where f.days_past_due > 30)     as outstanding_dpd30,
    sum(f.outstanding_principal) filter (where f.days_past_due > 90)     as outstanding_dpd90,
    coalesce(sum(f.outstanding_principal) filter (where f.days_past_due > 30), 0)
        / nullif(sum(f.outstanding_principal), 0)                        as par30,
    coalesce(sum(f.outstanding_principal) filter (where f.days_past_due > 90), 0)
        / nullif(sum(f.outstanding_principal), 0)                        as par90
from {{ ref('fct_loan_monthly') }} f
join {{ ref('dim_branch') }} b using (branch_id)
join {{ ref('dim_product') }} p using (product_id)
join {{ ref('dim_borrower_segment') }} s using (segment_id)
group by all
