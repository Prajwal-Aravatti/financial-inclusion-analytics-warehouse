-- collection efficiency = amount collected in month / scheduled instalments due in month
-- total_collection_efficiency includes opening arrears in the denominator (capped <= 100%)
select
    f.report_month,
    b.state,
    f.branch_id,
    b.branch_name,
    f.product_id,
    p.product_name,
    f.segment_id,
    s.segment_name,
    sum(f.instalment_due)                                               as scheduled_due,
    sum(f.overdue_opening)                                              as overdue_opening,
    sum(f.amount_paid)                                                  as collected,
    sum(f.amount_paid) / nullif(sum(f.instalment_due), 0)               as collection_efficiency,
    sum(f.amount_paid) / nullif(sum(f.instalment_due + f.overdue_opening), 0) as total_collection_efficiency
from {{ ref('fct_loan_monthly') }} f
join {{ ref('dim_branch') }} b using (branch_id)
join {{ ref('dim_product') }} p using (product_id)
join {{ ref('dim_borrower_segment') }} s using (segment_id)
group by all
