with stg_foo as (
    select * from {{ ref('stg_foo') }}
),

joined as (
    select
        f.id,
        (select max(value) from {{ ref('stg_bar') }}) as max_value
    from stg_foo as f
)

select * from joined
