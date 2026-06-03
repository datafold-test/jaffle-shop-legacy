-- Source references an ib_ table.
with source as (
    select * from {{ source('ebs', 'ib_billing_type') }}
)
select * from source
