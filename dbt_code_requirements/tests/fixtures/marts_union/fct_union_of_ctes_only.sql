-- Manual `union all` exists but only one ref(); not a manual-union-of-refs case.
with src as (
    select * from {{ ref('int_orders__final') }}
),

active as (
    select * from src where is_active
),

archived as (
    select * from src where not is_active
)

select * from active
union all
select * from archived
