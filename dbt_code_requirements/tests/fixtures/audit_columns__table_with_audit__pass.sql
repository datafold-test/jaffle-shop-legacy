{{ config(materialized='table') }}

with stg_foo as (
    select * from {{ ref('stg_foo') }}
),

final as (
    select
        a,
        b,
        {{ edp_utils.add_audit_columns() }}
    from stg_foo
)

select * from final
