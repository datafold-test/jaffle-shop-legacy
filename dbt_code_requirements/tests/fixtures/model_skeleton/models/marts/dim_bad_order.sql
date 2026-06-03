-- models/marts/dim_bad_order.sql

with

-- transformations
x as (
    select 1 as a
),

-- imports
y as (
    select * from {{ source('s', 't') }}
)

-- final select
select * from x
