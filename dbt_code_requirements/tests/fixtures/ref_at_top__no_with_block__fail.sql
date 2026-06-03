select
    a,
    b
from {{ ref('stg_foo') }}
