{{ config(enabled=true, materialized='view') }}

select dim.*
from {{ source('manual', 'ia_aging_bucket_manual') }} as src
inner join eg_prd_prep_db.base_model.aging_bucket_dim_g as dim
    on dim.source_sys_cd = 'ECL_EBS'
    and dim.aging_bucket_cd = src.aging_bucket_id
