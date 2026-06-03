with src as (
    select * from {{ ref('int_product_sales__foo') }}
)
select * from src
