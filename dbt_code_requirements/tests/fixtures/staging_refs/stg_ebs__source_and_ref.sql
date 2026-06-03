with a as (
    select * from {{ source('ebs', 'foo') }}
),

b as (
    select * from {{ ref('base_ebs__bar') }}
)
select * from a inner join b on a.id = b.id
