{{ config(enabled=true, materialized='view') }}

-- LAD-filter: inner-join legacy mart to each writer's IA source table,
-- restricted to that writer's source_sys_cd.

-- writer #1: EBS
select dim.*
from {{ source('ebs', 'ia_dunning_block_text_ebs') }} as src
inner join eg_prd_prep_db.base_model.dunning_block_dim_g as dim
    on dim.source_sys_cd = 'ECL_EBS'
    and dim.dunning_block_cd = CASE WHEN COALESCE(TRIM(src.dunning_block), '') = '' THEN 'NOT AVAILABLE' ELSE src.dunning_block END

union

-- writer #2: NSAP
select dim.*
from {{ source('nsap', 'ia_dunning_block_reason_descriptions_nsap') }} as src
inner join eg_prd_prep_db.base_model.dunning_block_dim_g as dim
    on dim.source_sys_cd = 'NLC_SAP'
    and dim.dunning_block_cd = CASE WHEN COALESCE(TRIM(src.dunning_block), '') = '' THEN 'NOT AVAILABLE' ELSE src.dunning_block END
