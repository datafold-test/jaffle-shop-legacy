-- Anti-pattern: refs should be in CTEs, not used directly in the final select.
select * from {{ ref('stg_foo') }}
