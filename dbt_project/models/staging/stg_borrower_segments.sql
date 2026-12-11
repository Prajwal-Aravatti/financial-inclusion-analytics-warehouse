select segment_id, segment_name
from {{ source('raw', 'borrower_segments') }}
