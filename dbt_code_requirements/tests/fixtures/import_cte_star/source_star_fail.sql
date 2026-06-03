with source as (
    select * from {{ source('ebs', 'foo') }}
),

renamed as (
    select a as alpha from source
)
select * from renamed
