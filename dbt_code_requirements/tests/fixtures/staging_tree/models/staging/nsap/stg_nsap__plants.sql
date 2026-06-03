with source as (
    select * from {{ source('nsap', 'ia_plants_nsap') }}
)
select * from source
