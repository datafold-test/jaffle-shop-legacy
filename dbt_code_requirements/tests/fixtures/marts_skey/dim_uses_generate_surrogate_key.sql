with combined as (
    select
        a,
        b,
        c,
        {{ dbt_utils.generate_surrogate_key(['a', 'b', 'c']) }} as my_key
    from {{ ref('int_thing') }}
)
select * from combined
