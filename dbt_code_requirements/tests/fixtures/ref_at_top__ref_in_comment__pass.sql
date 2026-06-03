-- This model used to use {{ ref('legacy_thing') }} directly in the body,
-- but that's no longer allowed. See {{ ref('docs') }}.
with stg_foo as (
    select * from {{ ref('stg_foo') }}
)

select * from stg_foo
