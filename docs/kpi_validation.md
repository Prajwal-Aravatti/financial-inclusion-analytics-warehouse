# Independent end-to-end KPI validation

All metrics recalculated in Pandas directly from `data/raw/*.csv` and compared against `warehouse.duckdb` (`kpi.*` and `qa.*`).

| KPI / check | raw pandas | warehouse | max abs diff |
|---|---|---|---|
| PAR30 (Dec-2025) | 7.534283% | 7.534283% | 0.00e+00 |
| PAR90 (Dec-2025) | 3.611805% | 3.611805% | 6.94e-18 |
| Collection efficiency vs scheduled due (Dec-2025) | 95.533851% | 95.533851% | 2.22e-16 |
| Total collection efficiency incl. opening arrears (Dec-2025) | 69.045151% | 69.045151% | 1.11e-16 |
| Vintage curves (630 cohort x MOB cells) | all cells | all cells | 2.22e-16 |
| Digital shares & MoM/YoY series (35 months) | 74.23% val / 71.94% cnt | 74.23% / 71.94% | 3.55e-15 |
| Average payment size by channel (UPI / BANK_TRANSFER / CASH) | BANK_TRANSFER: ₹4,933.42, CASH: ₹4,580.31, UPI: ₹4,933.55 | BANK_TRANSFER: ₹4,933.42, CASH: ₹4,580.31, UPI: ₹4,933.55 | 0.00e+00 |
| QA orphan payments quarantined | 15 | 15 | 0 |
| QA stale DPD discrepancies caught & corrected | 50 | 50 | 0 |
