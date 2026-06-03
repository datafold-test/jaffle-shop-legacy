-- models/marts/dim_missing_transformations.sql

with

-- imports
x as (
    select a as b from {{ ref('y') }}
)

-- final select
select * from x
