-- One ref, no union — passes (nothing to union).
select * from {{ ref('int_orders__final') }}
