with stg_foo as (
    select * from {{ ref('stg_foo') }}
),

stg_bar as (
    select * from {{ ref('stg_bar') }}
),

stg_baz as (
    select * from {{ source('raw', 'baz') }}
),

joined as (
    select
        f.id,
        b.value,
        z.flag
    from stg_foo as f
    inner join stg_bar as b on f.id = b.id
    inner join stg_baz as z on f.id = z.id
)

select * from joined
