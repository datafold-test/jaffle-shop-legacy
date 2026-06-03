with combined as (
    {{ dbt_utils.union_relations(
        relations=[
            ref('int_product_sales__ebs_dimension_ready'),
            ref('int_product_sales__nsap_dimension_ready')
        ],
        source_column_name=None
    ) }}
)
select * from combined
