with source as (
    select
        a,
        b
    from {{ source('ebs', 'foo') }}
),

renamed as (
    select a as alpha, b as beta from source
)
select * from renamed
