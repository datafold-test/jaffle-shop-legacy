{{ config(materialized='incremental', unique_key='id') }}

with stg_foo as (
    select * from {{ ref('stg_foo') }}
),

final as (
    select id, value from stg_foo
)

select * from final
