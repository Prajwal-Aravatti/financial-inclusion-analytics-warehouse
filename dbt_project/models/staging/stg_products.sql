select product_id, product_name, cast(interest_rate as double) as interest_rate
from {{ source('raw', 'products') }}
