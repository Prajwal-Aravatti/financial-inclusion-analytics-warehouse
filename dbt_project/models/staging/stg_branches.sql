select branch_id, branch_name, state
from {{ source('raw', 'branches') }}
