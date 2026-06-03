with a as (
    select * from {{ source('ebs', 'foo') }}
),

b as (
    select * from {{ source('ebs', 'bar') }}
)
select * from a inner join b on a.id = b.id
