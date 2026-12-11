# Data profiling report (raw schema)


## Row counts, nulls and duplicates

| table | rows | null cells | fully duplicated rows | duplicated keys |
|---|---|---|---|---|
| loans | 50,250 | 0 | 250 | 250 |
| loan_monthly_status | 645,022 | 0 | 0 | 0 |
| repayments_digital | 371,275 | 0 | 1,200 | 1,200 |
| repayments_cash | 284,717 | 0 | 0 | 0 |
| branches | 25 | 0 | 0 | 0 |
| products | 4 | 0 | 0 | 0 |
| borrower_segments | 4 | 0 | 0 | 0 |

## Date format consistency

- Non-ISO (`YYYY-MM-DD`) disbursement dates in `raw.loans`: 350

## Value ranges

- Zero or negative amounts: 0
- Months where paid exceeds instalment due plus overdue: 0
- Report months: 2023-02 to 2025-12
- Payment dates: 2023-02-01 to 2025-12-31

## Payment size by source (units check)

| source | payments | median amount | mean amount |
|---|---|---|---|
| repayments_digital | 371,275 | 3,668.75 | 4,932.89 |
| repayments_cash | 284,717 | 338,935.00 | 458,031.18 |

Median cash / median digital = **92.4x**. Loan EMIs are 1k to 18k INR, so a ratio near 100 means the cash source is in paise.

## Branch-month coverage

Branch-months with no loan status rows inside the branch's active range:

- BR18 2024-08 (neighbouring months have about 926 rows)

## Referential checks

- Payments with unknown loan_id: 15
- Payments on or before disbursement date: 0

## Schedule-derived DPD audit

- Loan-month rows where reported DPD disagrees with contractual FIFO schedule: 50

## Issues found by profiling

1. Duplicate rows in raw.loans: 250 exact copies
2. Duplicate rows in raw.repayments_digital: 1,200 exact copies
3. Mixed date formats in raw.loans: 350 rows not in YYYY-MM-DD format
4. Unit mismatch: cash payments are about 92x larger than digital ones (likely paise)
5. Missing month: branch BR18 has no data for 2024-08
6. Orphan payments in raw repayments: 15 rows referencing unknown loan_id
7. Stale reported DPD in raw.loan_monthly_status: 50 rows disagree with FIFO schedule

## Comparison with the seeded list

| seeded | problem | found by profiling |
|---|---|---|
| SP1 | Missing month for one branch | yes |
| SP2 | Amounts in different units from one source | yes |
| SP3 | Duplicate rows | yes |
| SP4 | Orphan payment transactions | yes |
| SP5 | Mixed date formats in loan master | yes |
| SP6 | Stale reported DPD in monthly snapshot | yes |
