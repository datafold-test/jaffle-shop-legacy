-- We used to compute md5(concat(a, b)) by hand; now we use the macro.
/* Old code:
       md5(concat(a, b)) as my_key
*/
{# Jinja comment mentioning md5(a) too. #}
with combined as (
    select
        a,
        b,
        {{ dbt_utils.generate_surrogate_key(['a', 'b']) }} as my_key
    from {{ ref('int_thing') }}
)
select * from combined
