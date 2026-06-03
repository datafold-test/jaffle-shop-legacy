{{ config(materialized='view') }}

-- TODO(translation): replace with real SQL.
with placeholder as (
    select cast(null as integer) as placeholder_col
)

select * from placeholder
