# finance_accounts_receivable

dbt bundle scaffolded 2026-05-25 by `make scaffold BUNDLE=finance_accounts_receivable`.

See `../dbt_code_requirements/AGENT_BRIEF.md` for the rules every model in this bundle must satisfy.

## Check workflow

Run from the repo root (`BUNDLE=` resolves to `new/finance_accounts_receivable/`, which is only meaningful there):

```bash
make check BUNDLE=finance_accounts_receivable                    # fast lint + auto-fix
make check BUNDLE=finance_accounts_receivable FILES="path/to/x.sql"   # scoped
make check-db BUNDLE=finance_accounts_receivable                 # full, incl. dbt_project_evaluator (needs Snowflake)
```
