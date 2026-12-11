select product_id, product_name, interest_rate
from {{ ref('stg_products') }}
