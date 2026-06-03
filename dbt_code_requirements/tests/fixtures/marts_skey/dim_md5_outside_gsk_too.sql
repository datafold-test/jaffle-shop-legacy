with combined as (
    select
        a,
        b,
        {{ dbt_utils.generate_surrogate_key(['a', 'b']) }} as my_key,
        md5(c) as extra_hash
    from {{ ref('int_thing') }}
)
select * from combined
