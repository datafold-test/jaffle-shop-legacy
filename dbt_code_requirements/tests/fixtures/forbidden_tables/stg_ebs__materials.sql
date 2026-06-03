with source as (
    select * from {{ source('ebs', 'ia_materials_ebs') }}
)
select * from source
