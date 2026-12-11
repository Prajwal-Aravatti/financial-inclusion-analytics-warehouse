-- collection efficiency non-negative, and total CE (including opening arrears) never above 100%
select *
from {{ ref('kpi_collection_efficiency') }}
where collection_efficiency < 0
   or total_collection_efficiency < 0
   or total_collection_efficiency > 1.0001
