{{ config(enabled=true, materialized='view') }}

-- LAD-filter: inner-join legacy mart to each writer's IA source table,
-- restricted to that writer's source_sys_cd.

-- writer #1: EBS
select dim.*
from {{ source('ebs', 'ia_reason_code_payments_text_ebs') }} as src
inner join eg_prd_prep_db.base_model.reason_code_payment_dim_g as dim
    on dim.source_sys_cd = 'ECL_EBS'
    and dim.company_cd = NVL(src.company_cd, 'NOT AVAILABLE')
    and dim.payment_reason_cd = NVL(src.payment_reason_cd, 'NOT AVAILABLE')

union

-- writer #2: GetPaid
select dim.*
from {{ source('getpaid', 'ia_reason_code_getpaid') }} as src
inner join eg_prd_prep_db.base_model.reason_code_payment_dim_g as dim
    on dim.source_sys_cd = 'GETPAID'
    and dim.company_cd = NVL(src.comp_cd, 'NOT AVAILABLE')
    and dim.payment_reason_cd = NVL(src.pcode, 'NOT AVAILABLE')

union

-- writer #3: NSAP
select dim.*
from {{ source('nsap', 'ia_reason_code_text_nsap') }} as src
inner join eg_prd_prep_db.base_model.reason_code_payment_dim_g as dim
    on dim.source_sys_cd = 'NLC_SAP'
    and dim.company_cd = NVL(src.company_cd, 'NOT AVAILABLE')
    and dim.payment_reason_cd = NVL(src.reason_cd, 'NOT AVAILABLE')
