-- SP6: audit log of rows where reported DPD disagreed with the contractual FIFO schedule
select
    m.loan_id,
    l.branch_id,
    b.branch_name,
    b.state,
    m.report_month,
    m.instalment_no,
    m.overdue_opening,
    m.instalment_due,
    m.amount_paid,
    m.reported_dpd,
    m.expected_dpd as corrected_dpd,
    m.expected_dpd - m.reported_dpd as discrepancy_days
from {{ ref('stg_loan_monthly') }} m
join {{ ref('stg_loans') }} l using (loan_id)
join {{ ref('dim_branch') }} b using (branch_id)
where m.reported_dpd <> m.expected_dpd
