# Seeded data problems

Injected deterministically by `generator/generate_data.py` (`data/raw/seeded_issues.json`).
Full test-by-test evidence: `docs/test_results.md`. Manifest-blind raw profiling: `docs/profiling_report.md`.

| # | problem | where | found by profiling | caught by tests | handling |
|---|---|---|---|---|---|
| SP1 | Missing month for one branch | Branch `BR18` (Kanpur, UP), Aug-2024: 936 loan-status rows and 980 payments removed | Yes | **Caught**: `raw_branch_month_coverage`, `branch_month_coverage` | Not imputed. Preserved as a gap in `qa.qa_branch_month_completeness` and shown blank on the dashboard. |
| SP2 | Amounts in different units from one source | `repayments_cash.csv`: all 284,717 amounts in paise (×100) | Yes (cash median 92.4× digital) | **Caught**: `raw_payment_units_consistent`; breaks 4 model tests without fix | Divided by 100 in `staging.stg_repayments`. |
| SP3 | Duplicate rows | 250 loans in `loans.csv`, 1,200 payments in `repayments_digital.csv` | Yes | **Caught**: `source_unique_raw_loans_loan_id`, `source_unique_raw_repayments_digital_payment_id`; breaks 9 model tests without fix | Deduplicated on `loan_id` / `payment_id` in staging (`qualify row_number() = 1`). |
| SP4 | Orphan payment transactions | 15 payments in `repayments_digital.csv` referencing unknown `loan_id`s (`LN999001`–`LN999015`) | Yes | **Caught**: `raw_orphan_payments`; breaks 7 model tests without quarantine | Excluded from `marts.fct_repayment` and preserved in `qa.qa_quarantined_repayments`. |
| SP5 | Mixed date formats in loan master | 350 loans in `loans.csv` formatted as `DD-MM-YYYY` instead of `YYYY-MM-DD` | Yes | **Caught**: `raw_loan_date_format`; breaks 4 model tests without normalization | Normalized to ISO `DATE` in `staging.stg_loans`. |
| SP6 | Stale reported DPD in monthly snapshot | 50 delinquent loans in `2025-06` overwritten with `days_past_due = 0` | Yes | **Caught**: `raw_dpd_matches_schedule`; breaks `fct_dpd_matches_schedule` without recomputation | Recomputed from contractual FIFO schedule in `staging.stg_loan_monthly`; audit log saved in `qa.qa_dpd_discrepancies`. |

**Coverage note:** No seeded problem was missed by profiling or the 70-test dbt suite. However, SP1 was missed by all 68 generic and reconciliation tests (`unique`, `not_null`, `relationships`, raw-to-fact totals) because data is absent symmetrically from both monthly servicing and payment feeds; only the dedicated branch-month coverage tests detect it.
