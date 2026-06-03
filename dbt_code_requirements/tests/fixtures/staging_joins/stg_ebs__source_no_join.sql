with source as (
    select * from {{ source('ebs', 'foo') }}
)
select * from source
