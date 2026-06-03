-- models/marts/dim_redundant_final_cte.sql

with

-- transformations
renamed as (
    select a as b from {{ ref('y') }}
),

final as (
    select * from renamed
)

-- final select
select * from final
