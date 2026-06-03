{{
    config(
        materialized='incremental',
        unique_key='id',
        on_schema_change='append_new_columns'
    )
}}

with stg_foo as (
    select * from {{ ref('stg_foo') }}
),

final as (
    select id, value, {{ edp_utils.add_audit_columns() }} from stg_foo
)

select * from final
