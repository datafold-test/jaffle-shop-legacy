## checks for AI model

### code

- make sure that all JOINS have ON clause (if ON clause is not there for example for INNER JOIN this join will behave as CROSS JOIN and will be generating a cartesian product of 2 tables)
- prohibit the use of CROSS joins (not sure if we have a real use case for CROSS joins, but we could prohibit for now, or at least the Reviewer should be informed of it and explicitly check the code with CROSS join). Snowflake optimizer is changing any CROSS join with WHERE condition into INNER join with ON clause in most of the cases, but using INNER join is clearer and does not depend on data warehouse optimizer.
- model names (SQL files under models folder) should be plural
- column renames should only be done in staging models in location `/models/staging/*` with file names `stg_*.sql`
- do not import tables in CTEs that are not used
- do not join tables that are not used
- in intermediate models (`/models/intermediate/*`, `int_*.sql`) and marts models (`/models/marts/*`, `dim_*.sql`, `fct_*.sql`), in import CTEs select only fields being used
- in intermediate models (`/models/intermediate/*`, `int_*.sql`) and marts models (`/models/marts/*`, `dim_*.sql`, `fct_*.sql`), filter early directly in import CTEs before joining tables to reduce data volume scanned during joins
- if a non-staging model has complex transformation (multiple steps after import CTEs), split it into multiple intermediate models (single transformation step per intermediate model)
