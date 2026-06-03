-- count(*) is an aggregate, not `select *`; should not be flagged.
with source as (
    select count(*) as row_count from {{ source('ebs', 'foo') }}
)
select * from source
