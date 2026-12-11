# Financial Inclusion Analytics Warehouse

Synthetic microfinance loan portfolio → DuckDB → dbt star schema (`staging` / `qa` / `marts` / `kpi`) → 70 automated data-quality tests → KPI validation → interactive Streamlit dashboard.
All data is invented deterministically by `generator/generate_data.py` (`SEED = 42`).

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py             # generate, load, profile, dbt build + tests, KPI validation, hand check
streamlit run dashboard/app.py     # opens http://localhost:8501
```

`data/` and `warehouse.duckdb` are excluded from the repository to keep it lightweight. `python run_pipeline.py` regenerates them identically.

## Architecture

```
generator/generate_data.py → data/raw/*.csv → load/load_raw.py → raw.* ──profile_data.py──> docs/profiling_report.md
                                                                   │
                            dbt: staging (clean) ──> qa (quarantine & discrepancy logs)
                                       │
                                     marts (2 facts + 4 conformed dims) ──> kpi.* ──> Streamlit dashboard
                                                                              │
hand_check.py & validate_kpis.py: raw CSVs ─────── independent pandas ────────┘
```

## Project layout

| path | purpose |
|---|---|
| `run_pipeline.py` | End-to-end pipeline runner (generate, load, profile, dbt build/tests, KPI validation, hand check) |
| `generator/generate_data.py` | Generates 50,000 loans (5 states, 25 branches, 4 products, 4 segments), 35 months of loan status and payments, and 6 seeded issues (`SP1`–`SP6`) |
| `load/load_raw.py` | Loads raw CSVs untouched into the `raw` schema of `warehouse.duckdb` |
| `load/profile_data.py` | Manifest-blind raw profiling (duplicates, dates, units, branch-month coverage, orphans, FIFO DPD) → `docs/profiling_report.md` |
| `dbt_project/models/staging` | Cleaning & normalization: deduplication, paise → INR, `DD-MM-YYYY` → ISO `date`, orphan exclusion, FIFO schedule DPD repair |
| `dbt_project/models/qa` | Audit tables: `qa_quarantined_repayments`, `qa_dpd_discrepancies`, `qa_branch_month_completeness` |
| `dbt_project/models/marts` | Kimball star schema: `fct_loan_monthly`, `fct_repayment`, `dim_date`, `dim_branch`, `dim_product`, `dim_borrower_segment` |
| `dbt_project/models/kpi` | `kpi_par`, `kpi_collection_efficiency`, `kpi_vintage`, `kpi_digital_share`, `kpi_payment_size_by_channel` |
| `dbt_project/tests` + `*.yml` | 70 automated dbt tests (generic + singular raw detectors & model invariants) |
| `quality/catch_matrix.py` | Diagnostic dbt runs disabling each fix individually → `docs/test_results.md` |
| `quality/validate_kpis.py` | Independent pandas cross-check of every KPI and QA audit table → `docs/kpi_validation.md` |
| `hand_check.py` | Independent pandas PAR30 calculation from raw CSVs for Dec-2025 → `docs/hand_check.md` |
| `dashboard/app.py` | 5-tab Streamlit dashboard with State, Branch, Product, Segment & Month filters + CSV exports |

## Deliverables

| deliverable | file |
|---|---|
| Half-page write-up | `Project_Writeup.docx` |
| One-page KPI definitions & exact formulas | `docs/kpi_definitions.md` |
| Star schema diagram | `docs/schema_diagram.png` |
| Seeded issues & test coverage | `docs/seeded_issues.md`, `docs/test_results.md`, `docs/profiling_report.md` |
| PAR30 hand check & full KPI validation | `docs/hand_check.md`, `docs/kpi_validation.md` |
| Dashboard & screenshots | `dashboard/app.py`, `screenshots/dashboard_1..7_*.png` |
