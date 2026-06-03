with final as (
    select 1 as id, true as is_active
)

select * from final
where is_active
