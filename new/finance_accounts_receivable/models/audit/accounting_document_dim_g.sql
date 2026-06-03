{{ config(enabled=true, materialized='view') }}

-- LAD-filter: inner-join legacy mart to each writer's IA source table,
-- restricted to that writer's source_sys_cd.

-- writer #1: EBS
select dim.*
from {{ source('ebs', 'ia_line_items_with_delta_extraction_ebs') }} as src
inner join eg_prd_prep_db.base_model.accounting_document_dim_g as dim
    on dim.source_sys_cd = 'ECL_EBS'
    and dim.accounting_document_cd = COALESCE(src.accounting_doc_num, 'NOT AVAILABLE')
    and dim.accounting_document_item_cd = COALESCE(CAST(src.line_item_num AS VARCHAR(250)), 'NOT AVAILABLE')
    and dim.fiscal_year_cd = COALESCE(LEFT(src.fiscal_year_dt, 4), 'NOT AVAILABLE')
    and dim.company_cd = COALESCE(src.company_cd, 'NOT AVAILABLE')

union

-- writer #2: NSAP
select dim.*
from {{ source('nsap', 'ia_ar_line_items_nsap') }} as src
inner join eg_prd_prep_db.base_model.accounting_document_dim_g as dim
    on dim.source_sys_cd = 'NLC_SAP'
    and dim.accounting_document_cd = COALESCE(src.doc_num, 'NOT AVAILABLE')
    and dim.accounting_document_item_cd = COALESCE(src.line_item, 'NOT AVAILABLE')
    and dim.fiscal_year_cd = COALESCE(LEFT(src.fiscal_year, 4), 'NOT AVAILABLE')
    and dim.company_cd = COALESCE(src.company_cd, 'NOT AVAILABLE')
