-- source() targets a *_stm table.
select * from {{ source('ebs', 'foo_stm') }}
