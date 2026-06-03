{{ config(
    tags=['daily', 'materialized'],
    alias='customers_table'
) }}

with stg_foo as (
    select * from {{ ref('stg_foo') }}
)
select * from stg_foo
