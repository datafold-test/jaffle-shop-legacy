with combined as (
    select
        a,
        b,
        md5(concat(a, '|', b)) as my_key
    from {{ ref('int_thing') }}
)
select * from combined
