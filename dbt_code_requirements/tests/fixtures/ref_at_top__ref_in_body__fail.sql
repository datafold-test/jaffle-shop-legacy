with stg_foo as (
    select * from {{ ref('stg_foo') }}
)

select
    f.id,
    b.value
from stg_foo as f
inner join {{ ref('stg_bar') }} as b on f.id = b.id
