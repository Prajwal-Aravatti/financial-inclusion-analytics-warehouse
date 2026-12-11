# Financial Inclusion Analytics Warehouse

End-to-end synthetic microfinance analytics warehouse built with **DuckDB**, **dbt**, **70 automated data-quality tests**, and an interactive **Streamlit + Plotly** dashboard.

## 1. Project overview

This repository builds a repeatable analytics warehouse for a fictional Indian microfinance lender from deterministically generated raw extracts (`SEED = 42`). It transforms raw loan master records, monthly servicing snapshots, and separate digital/cash repayment feeds into a tested Kimball star schema (`staging` → `qa` → `marts` → `kpi`), computes portfolio risk and digital collection KPIs, verifies every measure independently against the raw CSVs, and serves five interactive dashboard views.

The full-scale deterministic run covers **50,000 unique loans** (`50,250` raw rows with duplicates), **645,022 monthly loan snapshots** across **35 reporting months** (`2023-02` to `2025-12`), and **654,777 accepted repayment transactions** (`655,992` raw payment rows across digital gateway and branch cash feeds). No real borrower or external dataset is used.

## 2. Business context

Microfinance and rural lending institutions need consistent answers to four operational questions:
1. **Portfolio risk:** How much principal sits in `PAR30` and `PAR90`, and how does delinquency vary across states, branches, loan products, and borrower segments?
2. **Collection performance:** How do monthly collections compare against scheduled instalments and opening arrears, and where are source reporting gaps occurring?
3. **Cohort amortization:** How rapidly does each monthly disbursement cohort recover principal over months-on-book (`MOB`) as underwriting mix shifts?
4. **Digital adoption:** How fast are borrowers migrating from cash to `UPI` and `BANK_TRANSFER` by transaction value, transaction count, MoM/YoY growth, and ticket size?

Separating **loan-month snapshot grain** from **payment-event grain** while isolating defective records in an explicit `qa` audit schema keeps portfolio balances, collection efficiency, and channel analytics traceable and mathematically consistent.

## 3. Technology stack

- **Python 3.10+**, **NumPy**, **Pandas** — deterministic synthetic portfolio generation, manifest-blind profiling, and independent raw-to-warehouse KPI validation
- **DuckDB** — local columnar analytical database (`raw`, `staging`, `qa`, `marts`, `kpi` schemas)
- **dbt-core** & **dbt-duckdb** — modular SQL transformations, schema contracts, custom macros, and 70 automated data-quality tests
- **Streamlit** & **Plotly** — interactive 5-tab dashboard with multi-dimensional slicing and CSV exports

## 4. Architecture

```text
generator/generate_data.py (SEED = 42)
        │
        ▼
  data/raw/*.csv ──▶ load/load_raw.py ──▶ raw.* ──▶ load/profile_data.py ──▶ docs/profiling_report.md
                                             │
                                             ▼
                                      dbt: staging (views)
                           ┌─────────────────┴─────────────────┐
                           ▼                                   ▼
                     qa.* (tables)                       marts.* (tables)
              - qa_quarantined_repayments          - fct_loan_monthly (loan × month)
              - qa_dpd_discrepancies               - fct_repayment (payment event)
              - qa_branch_month_completeness       - dim_date, dim_branch, dim_product,
                                                     dim_borrower_segment
                                                               │
                                                               ▼
                                                         kpi.* (tables) ──▶ dashboard/app.py
                                                               ▲
hand_check.py & quality/validate_kpis.py (raw CSVs in pandas) ─┘
```

## 5. Dataset & synthetic portfolio design

All raw files are generated deterministically by `generator/generate_data.py` into `data/raw/`:

- **Geography & segmentation:** **5 states** (`Karnataka`, `Maharashtra`, `Tamil Nadu`, `Uttar Pradesh`, `Bihar`), **25 branches** (`BR01`–`BR25`, 5 per state), **4 loan products** (`JLG Microloan`, `MSME Working Capital`, `Kisan Agri Loan`, `Home Improvement`), and **4 borrower segments** (`Women SHG Member`, `Smallholder Farmer`, `Micro-entrepreneur`, `Informal Salaried`).
- **Realistic repayment dynamics:** Amortization schedules use product-specific ticket sizes, tenures (`12`, `18`, `24`, `36` months), and interest rates (`14%`–`22%`). Default and late-payment probabilities vary by state, branch risk multiplier, product, segment, and disbursement cohort, with FIFO delinquency ageing (`days_past_due`) and write-off after `DPD > 360`.
- **Digital adoption trend:** Repayment channels (`UPI`, `BANK_TRANSFER`, `CASH`) follow state-specific logistic adoption curves so non-cash share grows organically from **17.5%** (`2023-02`) to **74.2%** (`2025-12`), with occasional split payments within a cycle.
- **Raw extracts produced:** `branches.csv`, `products.csv`, `borrower_segments.csv`, `loans.csv`, `loan_monthly_status.csv`, `repayments_digital.csv`, `repayments_cash.csv`, and `seeded_issues.json`.

## 6. Raw profiling, seeded issues & cleaning

`load/profile_data.py` profiles the `raw` schema **without reading `seeded_issues.json`**, comparing its findings against the manifest only at the end (`docs/profiling_report.md`). All six seeded defect classes (`SP1`–`SP6`) were detected blindly:

| ID | Seeded defect | Scope in raw data | Detection | Staging / QA handling |
|---|---|---|---|---|
| **SP1** | Missing branch-month extract | `BR18` (Kanpur, UP), `2024-08`: 936 status rows & 980 payments removed | Branch-month coverage profiler & dbt coverage warnings | Preserved blank (not imputed); logged in `qa.qa_branch_month_completeness` and shown as a blank cell on the dashboard |
| **SP2** | Mixed currency units | `repayments_cash.csv`: all 284,717 rows stored in paise (`×100`) | Median cash / median digital ratio (`92.4×`) & raw unit test | Converted to INR (`/ 100.0`) in `staging.stg_repayments` |
| **SP3** | Duplicate records | 250 duplicate loans in `loans.csv`; 1,200 duplicate payments in `repayments_digital.csv` | Key & full-row duplicate profiling + source uniqueness warnings | Deduplicated via `qualify row_number() = 1` in `stg_loans` and `stg_repayments` |
| **SP4** | Orphan payment transactions | 15 payments in `repayments_digital.csv` referencing unknown `loan_id`s (`LN999001`–`LN999015`) | Loan anti-join check & `raw_orphan_payments` warning | Excluded from `marts.fct_repayment` and quarantined in `qa.qa_quarantined_repayments` |
| **SP5** | Mixed date formats | 350 loans in `loans.csv` formatted as `DD-MM-YYYY` instead of `YYYY-MM-DD` | ISO regex check & `raw_loan_date_format` warning | Normalized to ISO `DATE` in `staging.stg_loans` |
| **SP6** | Stale reported DPD | 50 delinquent `2025-06` rows with `days_past_due` reset to `0` | Independent FIFO schedule DPD comparison | Corrected in `staging.stg_loan_monthly`; audit trail saved in `qa.qa_dpd_discrepancies` |

## 7. Star schema & grain decisions

![Star schema diagram](docs/schema_diagram.png)

Two fact tables share four conformed dimensions (`dim_date`, `dim_branch` with `state`, `dim_product`, and `dim_borrower_segment`):

- **`marts.fct_loan_monthly`** (*grain: one row per loan per month-end*, `645,022` rows) — captures month-end `outstanding_principal`, `instalment_due`, `overdue_opening`, `amount_paid`, `principal_repaid`, `days_past_due`, and `dpd_bucket` to support PAR30/90, collection efficiency, and vintage curves.
- **`marts.fct_repayment`** (*grain: one row per accepted payment transaction*, `654,777` rows) — preserves `payment_date`, `channel`, `is_digital`, `source_system`, and INR-normalized `amount_inr` because channel attributes and split intra-month payments only exist at transaction grain.

## 8. Data-quality testing & ablation diagnostics

The dbt suite contains **70 automated tests** (`62 PASS`, `8 WARN`, `0 FAIL`), combining generic schema tests (`unique`, `not_null`, `relationships`, `accepted_values`, custom `non_negative`) and singular SQL tests covering reconciliation (`loan_count_reconciles_to_raw`, `repayment_count_reconciles_to_raw`, `repayment_total_reconciles_to_raw`, `quarantine_reconciles_to_raw`, `loan_month_paid_matches_transactions`), domain invariants (`paid_not_above_due`, `outstanding_within_loan_amount`, `par90_not_above_par30`, `collection_efficiency_bounds`, `vintage_monotonic_and_capped`, `payment_after_disbursement`, `fct_dpd_matches_schedule`), and raw anomaly detectors (`WARN`).

`quality/catch_matrix.py` also runs diagnostic builds with each staging fix turned off individually (`fix_units`, `fix_duplicates`, `fix_orphans`, `fix_dates`, `fix_dpd`) and records every broken test in `docs/test_results.md`:
- Disabling deduplication (`SP3`) breaks **9 tests** and fans out into `3,237` duplicate loan-months.
- Leaving cash amounts in paise (`SP2`) breaks **4 tests**, including `loan_month_paid_matches_transactions` across `260,514` loan-months.
- Disabling orphan quarantine (`SP4`) breaks **7 tests**; disabling `DD-MM-YYYY` parsing (`SP5`) breaks **4 tests** (`4,376` null cohort months, `4,438` payment date errors); disabling FIFO DPD repair (`SP6`) fails `fct_dpd_matches_schedule` on `50` rows.
- `SP1` (missing `BR18` `2024-08`) passes `68 of 70` generic/reconciliation tests because data is absent from both feeds—proving why dedicated branch-month coverage tests are required.

## 9. KPI methodology & headline results (Dec-2025)

Exact formulas are documented in [docs/kpi_definitions.md](docs/kpi_definitions.md). Every numerator and denominator is stored at granular slice level (`kpi_par`, `kpi_collection_efficiency`) so filtered roll-ups remain weighted and exact:

| KPI | Definition | Dec-2025 / Endpoint Result |
|---|---|---|
| **PAR30 / PAR90** | `Σ outstanding_principal (DPD > 30 or > 90) / Σ outstanding_principal` | **7.534283%** PAR30 · **3.611805%** PAR90 (`₹187.0 Cr` active across `32,328` loans) |
| **Collection efficiency** | Scheduled-demand: `Σ amount_paid / Σ instalment_due` · Total-demand: `Σ amount_paid / Σ (instalment_due + overdue_opening)` | **95.53%** scheduled-demand · **69.05%** total-demand (`₹15.91 Cr` collected vs `₹16.65 Cr` scheduled) |
| **Repayment vintage** | `Σ cumulative principal_repaid(c, m) / Σ disbursed_loan_amount(c)` | **53.7%** portfolio average at `MOB 12` (`630` cohort × MOB cells, up to `97.7%` at `MOB 35`) |
| **Digital share & growth** | Non-cash (`UPI` + `BANK_TRANSFER`) share by value & count; MoM/YoY of both share and digital volume | **17.53% → 74.23%** (value), **16.97% → 71.94%** (count); Dec-2025 Share MoM **+0.7%**, Share YoY **+22.3%**, Volume YoY **+66.4%** |
| **Avg payment size by channel** | `Σ amount_inr(channel) / count(channel)` (after paise → INR conversion) | `UPI`: **₹4,933.55** · `BANK_TRANSFER`: **₹4,933.42** · `CASH`: **₹4,580.31** |

## 10. Interactive dashboard

`dashboard/app.py` connects to `warehouse.duckdb` (`marts.*`, `kpi.*`, `qa.*`) and provides interactive **State**, **Branch**, **Loan product**, **Borrower segment**, and **Snapshot month** filters plus CSV downloads across five tabs:

1. **Portfolio health:** PAR30/PAR90 KPI cards with MoM deltas, trend line, PAR by state and loan product, DPD bucket distribution (`0`, `1-30`, `31-60`, `61-90`, `90+`), and borrower segment table.
2. **Collection efficiency:** Scheduled-demand and total-demand CE, state trend lines, branch snapshot rankings, and a 25-branch × 35-month heatmap explicitly showing the `UP · Kanpur` `2024-08` gap as blank.
3. **Vintage curves:** Cohort cumulative principal recovery curves dynamically sliceable by State, Branch, Product, and Segment, plus cohort × MOB matrix.
4. **Digital collections:** Digital value/count shares, channel stacked collections, toggleable share vs. volume MoM/YoY growth, and channel ticket-size averages.
5. **Data quality & QA:** Audit summary of all 6 detected defects, missing feed gaps, quarantined orphan payments, and corrected DPD records.

## 11. Independent raw-to-warehouse validation

- **Required PAR30 hand check (`hand_check.py`):** Recomputes Dec-2025 PAR30 independently in Pandas directly from `data/raw/loans.csv` and `data/raw/loan_monthly_status.csv`: `₹140,909,945.91 / ₹1,870,250,206.57 = 7.534283%`, matching `kpi.kpi_par` with **0.00e+00** difference ([docs/hand_check.md](docs/hand_check.md)).
- **Full KPI cross-check (`quality/validate_kpis.py`):** Independently verifies PAR30, PAR90, both collection efficiency definitions, all `630` vintage cells, all `35` months of digital share and MoM/YoY growth, channel averages, and QA counts against DuckDB, with maximum numeric difference `<= 3.55e-15` ([docs/kpi_validation.md](docs/kpi_validation.md)).

## 12. Reproduce the project

Run from the project root with Python 3.10+:

```bash
pip install -r requirements.txt
python run_pipeline.py             # ~3 min: generate, load, profile, dbt build + ablation tests, KPI validation, hand check
streamlit run dashboard/app.py     # opens http://localhost:8501
```

## 13. Project structure

```text
.
├── Project_Writeup.docx           # Half-page assignment write-up
├── README.md
├── requirements.txt
├── run_pipeline.py                # Cross-platform end-to-end pipeline runner
├── hand_check.py                  # Independent Pandas PAR30 hand check
├── generator/                     # Deterministic synthetic dataset & seeded defects
├── load/                          # DuckDB raw loader & manifest-blind raw profiler
├── dbt_project/                   # dbt staging, qa, marts, kpi models & 70 automated tests
├── quality/                       # Diagnostic catch-matrix runner & full KPI validator
├── dashboard/                     # 5-tab Streamlit + Plotly analytics application
├── docs/                          # KPI formulas, profiling, test matrix, validation & schema PNG
└── screenshots/                   # 7 dashboard screenshots (full views + filtered slices)
```

## 14. Assumptions & limits

- All borrower, loan, branch, and transaction records are synthetic (`SEED = 42`).
- The missing Kanpur (`BR18`) `2024-08` extract is intentionally left blank across servicing and payment tables rather than imputed so downstream CE and coverage reports remain faithful to source availability.
- Generated raw CSVs (`data/raw/`) and `warehouse.duckdb` are excluded from version control to keep the repository lightweight; `python run_pipeline.py` rebuilds them identically.

## 15. Deliverables & visual evidence

- **Executive Write-Up:** [Project_Writeup.docx](Project_Writeup.docx)
- **KPI Definitions & Exact Formulas:** [docs/kpi_definitions.md](docs/kpi_definitions.md)
- **Schema Diagram:** [docs/schema_diagram.png](docs/schema_diagram.png)
- **Seeded Issues & Profiling:** [docs/seeded_issues.md](docs/seeded_issues.md) · [docs/profiling_report.md](docs/profiling_report.md)
- **Automated Test Matrix & KPI Validation:** [docs/test_results.md](docs/test_results.md) · [docs/kpi_validation.md](docs/kpi_validation.md) · [docs/hand_check.md](docs/hand_check.md)
- **Dashboard Screenshots:**
  - [Portfolio health](screenshots/dashboard_1_portfolio_health.png)
  - [Collection efficiency & BR18 gap](screenshots/dashboard_2_collection_efficiency.png)
  - [Repayment vintage curves](screenshots/dashboard_3_vintage_curves.png)
  - [Digital collections & channel averages](screenshots/dashboard_4_digital_collections.png)
  - [Data quality & QA audit](screenshots/dashboard_5_data_quality_qa.png)
  - [Filtered portfolio slice (Kisan Agri Loan)](screenshots/dashboard_6_filtered_portfolio.png)
  - [Filtered vintage slice (Kisan Agri Loan + JLG Microloan)](screenshots/dashboard_7_filtered_vintage.png)
