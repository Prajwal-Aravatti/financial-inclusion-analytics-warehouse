select branch_id, branch_name, state
from {{ ref('stg_branches') }}
