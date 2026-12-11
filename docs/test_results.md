# Data-quality test results

70 automated dbt tests. Final pipeline: **62 pass, 8 warn, 0 fail**. The 8 warnings are the raw detectors for the seeded problems plus the preserved feed-coverage gap; they are set to `warn` so the build completes and records them.

## Seeded problems: caught, missed, handled

| seeded problem | caught on raw data by | tests that fail if the fix is removed | tests that did not notice it | action |
|---|---|---|---|---|
| **SP1** Missing month for one branch<br>All 2024-08 rows for branch BR18 removed from loan_monthly_status (936 rows) and repayments (980 rows) | `raw_branch_month_coverage` (1 rows)<br>`branch_month_coverage` (1 rows) | none (no fix applied) | 68 of 70 | Not imputed. Gap kept and flagged (warning test + `qa.qa_branch_month_completeness`), shown blank on the dashboard. |
| **SP2** Amounts in different units from one source<br>repayments_cash.csv amounts are in paise (x100); 284717 rows affected | `raw_payment_units_consistent` (1 rows) | `loan_month_paid_matches_transactions`, `payment_size_in_inr_range`, `quarantine_reconciles_to_raw`, `repayment_total_reconciles_to_raw` | 65 of 70 | `stg_repayments` divides `branch_cash_system` amounts by 100 so every amount is in INR. |
| **SP3** Duplicate rows<br>250 loans duplicated in loans.csv; 1200 payments duplicated in repayments_digital.csv | `source_unique_raw_loans_loan_id` (250 rows)<br>`source_unique_raw_repayments_digital_payment_id` (1,200 rows) | `loan_count_reconciles_to_raw`, `loan_month_paid_matches_transactions`, `loan_month_unique`, `quarantine_reconciles_to_raw`, `repayment_count_reconciles_to_raw`, `repayment_total_reconciles_to_raw`, `unique_fct_repayment_payment_id`, `unique_stg_loans_loan_id`, `unique_stg_repayments_payment_id` | 59 of 70 | `stg_loans` and `stg_repayments` keep one canonical row per `loan_id` / `payment_id` (`qualify row_number() = 1`). |
| **SP4** Orphan payment transactions<br>15 payments in repayments_digital.csv reference unknown loan IDs (LN999001-LN999015) | `raw_orphan_payments` (15 rows) | `loan_month_paid_matches_transactions`, `not_null_fct_repayment_branch_id`, `not_null_fct_repayment_product_id`, `not_null_fct_repayment_segment_id`, `quarantine_reconciles_to_raw`, `repayment_count_reconciles_to_raw`, `repayment_total_reconciles_to_raw` | 62 of 70 | `stg_repayments` excludes unknown `loan_id`s; `qa.qa_quarantined_repayments` logs all 15 rows with `quarantine_reason`. |
| **SP5** Mixed date formats in loan master<br>350 loans in loans.csv formatted as DD-MM-YYYY instead of YYYY-MM-DD | `raw_loan_date_format` (350 rows) | `fct_dpd_matches_schedule`, `not_null_fct_loan_monthly_disbursement_month`, `not_null_stg_loans_disbursement_date`, `payment_after_disbursement` | 65 of 70 | `stg_loans` parses mixed `DD-MM-YYYY` and ISO `YYYY-MM-DD` strings into a single `date` column. |
| **SP6** Stale reported DPD in monthly snapshot<br>50 delinquent loans in 2025-06 have days_past_due overwritten with 0 | `raw_dpd_matches_schedule` (50 rows) | `fct_dpd_matches_schedule` | 68 of 70 | `stg_loan_monthly` recomputes FIFO schedule DPD; `qa.qa_dpd_discrepancies` logs all 50 stale rows. |

## Full test list

Status in the final delivered pipeline (`PASS` / `WARN`) and across diagnostic runs with each staging fix disabled.

| test | final | no_units | no_dedup | no_orphans | no_dates | no_dpd |
|---|---|---|---|---|---|---|
| `accepted_values_fct_repayment_channel__UPI__BANK_TRANSFER__CASH` | PASS | PASS | PASS | PASS | PASS | PASS |
| `branch_month_coverage` | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) |
| `collection_efficiency_bounds` | PASS | PASS | PASS | PASS | PASS | PASS |
| `digital_share_between_0_and_1` | PASS | PASS | PASS | PASS | PASS | PASS |
| `fct_dpd_matches_schedule` | PASS | PASS | PASS | PASS | FAIL (4,376) | FAIL (50) |
| `loan_count_reconciles_to_raw` | PASS | PASS | FAIL (1) | PASS | PASS | PASS |
| `loan_month_paid_matches_transactions` | PASS | FAIL (260,514) | FAIL (7,111) | FAIL (15) | PASS | PASS |
| `loan_month_unique` | PASS | PASS | FAIL (3,237) | PASS | PASS | PASS |
| `non_negative_fct_loan_monthly_amount_paid` | PASS | PASS | PASS | PASS | PASS | PASS |
| `non_negative_fct_loan_monthly_days_past_due` | PASS | PASS | PASS | PASS | PASS | PASS |
| `non_negative_fct_loan_monthly_instalment_due` | PASS | PASS | PASS | PASS | PASS | PASS |
| `non_negative_fct_loan_monthly_outstanding_principal` | PASS | PASS | PASS | PASS | PASS | PASS |
| `non_negative_fct_repayment_amount_inr` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_dim_borrower_segment_segment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_dim_branch_branch_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_dim_date_date_key` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_dim_product_product_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_branch_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_disbursement_month` | PASS | PASS | PASS | PASS | FAIL (4,376) | PASS |
| `not_null_fct_loan_monthly_loan_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_month_key` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_product_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_report_month` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_loan_monthly_segment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_repayment_branch_id` | PASS | PASS | PASS | FAIL (15) | PASS | PASS |
| `not_null_fct_repayment_loan_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_repayment_payment_date_key` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_repayment_payment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_fct_repayment_product_id` | PASS | PASS | PASS | FAIL (15) | PASS | PASS |
| `not_null_fct_repayment_segment_id` | PASS | PASS | PASS | FAIL (15) | PASS | PASS |
| `not_null_kpi_digital_share_payment_month` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_qa_quarantined_repayments_payment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_stg_loans_disbursement_date` | PASS | PASS | PASS | PASS | FAIL (350) | PASS |
| `not_null_stg_loans_loan_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_stg_repayments_loan_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `not_null_stg_repayments_payment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `outstanding_within_loan_amount` | PASS | PASS | PASS | PASS | PASS | PASS |
| `paid_not_above_due` | PASS | PASS | PASS | PASS | PASS | PASS |
| `par90_not_above_par30` | PASS | PASS | PASS | PASS | PASS | PASS |
| `payment_after_disbursement` | PASS | PASS | PASS | PASS | FAIL (4,438) | PASS |
| `payment_size_in_inr_range` | PASS | FAIL (1) | PASS | PASS | PASS | PASS |
| `quarantine_reconciles_to_raw` | PASS | FAIL (1) | FAIL (1) | FAIL (1) | PASS | PASS |
| `raw_branch_month_coverage` | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) |
| `raw_dpd_matches_schedule` | WARN (50) | WARN (50) | WARN (50) | WARN (50) | WARN (50) | WARN (50) |
| `raw_loan_date_format` | WARN (350) | WARN (350) | WARN (350) | WARN (350) | WARN (350) | WARN (350) |
| `raw_orphan_payments` | WARN (15) | WARN (15) | WARN (15) | WARN (15) | WARN (15) | WARN (15) |
| `raw_payment_units_consistent` | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) | WARN (1) |
| `relationships_fct_loan_monthly_branch_id__branch_id__ref_dim_branch_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_loan_monthly_month_key__date_key__ref_dim_date_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_loan_monthly_product_id__product_id__ref_dim_product_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_loan_monthly_segment_id__segment_id__ref_dim_borrower_segment_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_repayment_branch_id__branch_id__ref_dim_branch_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_repayment_payment_date_key__date_key__ref_dim_date_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_repayment_product_id__product_id__ref_dim_product_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `relationships_fct_repayment_segment_id__segment_id__ref_dim_borrower_segment_` | PASS | PASS | PASS | PASS | PASS | PASS |
| `repayment_count_reconciles_to_raw` | PASS | PASS | FAIL (1) | FAIL (1) | PASS | PASS |
| `repayment_total_reconciles_to_raw` | PASS | FAIL (1) | FAIL (1) | FAIL (1) | PASS | PASS |
| `source_unique_raw_loans_loan_id` | WARN (250) | WARN (250) | WARN (250) | WARN (250) | WARN (250) | WARN (250) |
| `source_unique_raw_repayments_cash_payment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `source_unique_raw_repayments_digital_payment_id` | WARN (1,200) | WARN (1,200) | WARN (1,200) | WARN (1,200) | WARN (1,200) | WARN (1,200) |
| `unique_dim_borrower_segment_segment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_dim_branch_branch_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_dim_date_date_key` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_dim_product_product_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_fct_repayment_payment_id` | PASS | PASS | FAIL (4,465) | PASS | PASS | PASS |
| `unique_kpi_digital_share_payment_month` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_qa_quarantined_repayments_payment_id` | PASS | PASS | PASS | PASS | PASS | PASS |
| `unique_stg_loans_loan_id` | PASS | PASS | FAIL (250) | PASS | PASS | PASS |
| `unique_stg_repayments_payment_id` | PASS | PASS | FAIL (1,200) | PASS | PASS | PASS |
| `vintage_monotonic_and_capped` | PASS | PASS | PASS | PASS | PASS | PASS |
