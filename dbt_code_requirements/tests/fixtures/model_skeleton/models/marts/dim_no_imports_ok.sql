-- models/marts/dim_no_imports_ok.sql

with

-- transformations
unioned as (

    {{
        dbt_utils.union_relations(
            relations=[ref('int_a'), ref('int_b')]
        )
    }}

)

-- final select
select * from unioned
