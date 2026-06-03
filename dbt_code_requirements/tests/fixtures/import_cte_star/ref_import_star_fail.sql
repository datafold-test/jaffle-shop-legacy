-- Import CTE that uses ref() instead of source() — star still forbidden.
with base as (
    select * from {{ ref('base_ebs__foo') }}
)
select * from base
