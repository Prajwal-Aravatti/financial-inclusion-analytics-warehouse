select * from {{ ref('kpi_par') }} where par90 > par30 or par30 > 1 or par90 < 0
