-- SP6: validate reported DPD against contractual FIFO schedule and correct stale rows
with loans_ref as (
    select
        loan_id,
        max(disbursement_date) as disbursement_date,
        max(tenure_months)     as tenure_months,
        max(emi)               as emi
    from {{ ref('stg_loans') }}
    group by loan_id
),

base as (
    select
        m.loan_id,
        strptime(m.report_month || '-01', '%Y-%m-%d')::date as report_month,
        cast(m.instalment_no as integer)                   as instalment_no,
        cast(m.instalment_due as decimal(14, 2))           as instalment_due,
        cast(m.overdue_opening as decimal(14, 2))          as overdue_opening,
        cast(m.amount_paid as decimal(14, 2))              as amount_paid,
        cast(m.outstanding_principal as decimal(14, 2))    as outstanding_principal,
        cast(m.days_past_due as integer)                   as reported_dpd,
        l.disbursement_date,
        l.tenure_months,
        l.emi
    from {{ source('raw', 'loan_monthly_status') }} m
    left join loans_ref l using (loan_id)
    qualify row_number() over (partition by m.loan_id, m.report_month order by m.instalment_no) = 1
),

calc as (
    select
        *,
        least(day(disbursement_date), 28) as due_day,
        date_trunc('month', disbursement_date)::date as disb_month,
        least(instalment_no, tenure_months) as max_due_inst,
        cast(floor(((emi::double * least(instalment_no, tenure_months)
            - (overdue_opening + instalment_due - amount_paid)::double) / emi::double) + 1e-9) as integer) + 1 as oldest_unpaid
    from base
),

with_expected as (
    select
        *,
        case
            when disbursement_date is null then null
            when oldest_unpaid <= max_due_inst then
                greatest(
                    datediff(
                        'day',
                        make_date(
                            year(disb_month + oldest_unpaid * interval 1 month)::integer,
                            month(disb_month + oldest_unpaid * interval 1 month)::integer,
                            due_day
                        ),
                        last_day(report_month)
                    ),
                    0
                )
            else 0
        end as expected_dpd
    from calc
)

select
    loan_id,
    report_month,
    instalment_no,
    instalment_due,
    overdue_opening,
    amount_paid,
    outstanding_principal,
    reported_dpd,
    expected_dpd,
    {% if var('fix_dpd', true) %}
    coalesce(expected_dpd, reported_dpd) as days_past_due
    {% else %}
    reported_dpd as days_past_due
    {% endif %}
from with_expected
