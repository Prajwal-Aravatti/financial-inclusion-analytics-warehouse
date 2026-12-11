# Hand check: portfolio PAR30, 2025-12

Recomputed from the raw CSVs with pandas (`hand_check.py`), independent of dbt.

| step | value |
|---|---|
| loan status rows for 2025-12 | 33,394 |
| loans with DPD > 30 | 2,346 |
| outstanding principal, DPD > 30 (numerator) | ₹140,909,945.91 |
| total outstanding principal (denominator) | ₹1,870,250,206.57 |
| **PAR30 by hand** | **7.534283%** |
| PAR30 from kpi.kpi_par (dashboard) | 7.534283% |
| difference | 0.00e+00 |
| result | **MATCH** |
