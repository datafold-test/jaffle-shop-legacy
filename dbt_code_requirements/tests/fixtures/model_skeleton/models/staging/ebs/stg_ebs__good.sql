-- models/staging/ebs/stg_ebs__good.sql

with

-- imports
source as (

    select *
    from {{ source('ebs', 'ia_x_ebs') }}

),

-- transformations
renamed as (

    select
        client_cd as customer_cd,
        language_key_cd

    from source

)

-- final select
select * from renamed
