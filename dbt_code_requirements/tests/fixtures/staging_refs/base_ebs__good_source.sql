select * from {{ source('ebs', 'foo_ebs') }}
union all
select * from {{ source('ebs', 'foo_delete_ebs') }}
