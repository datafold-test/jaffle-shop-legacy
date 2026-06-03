select
    a,
    b,
    sha2(a || '|' || b) as my_key
from {{ ref('int_thing') }}
