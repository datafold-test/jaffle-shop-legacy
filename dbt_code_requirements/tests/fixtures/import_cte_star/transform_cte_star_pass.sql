-- Star is OK in transformation CTEs; only banned in import CTEs.
with source as (
    select a, b from {{ source('ebs', 'foo') }}
),

passthrough as (
    select * from source
)
select * from passthrough
