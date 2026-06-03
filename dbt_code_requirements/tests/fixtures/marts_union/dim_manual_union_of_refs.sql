select * from {{ ref('int_product_sales__ebs_dimension_ready') }}
union all
select * from {{ ref('int_product_sales__nsap_dimension_ready') }}
