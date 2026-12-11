select * from {{ ref('kpi_digital_share') }}
where digital_share_value not between 0 and 1 or digital_share_count not between 0 and 1
