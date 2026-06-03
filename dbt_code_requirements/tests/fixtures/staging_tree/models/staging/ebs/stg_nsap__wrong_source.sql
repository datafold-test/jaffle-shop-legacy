with source as (
    select * from {{ source('nsap', 'ia_customers_nsap') }}
)
select * from source
