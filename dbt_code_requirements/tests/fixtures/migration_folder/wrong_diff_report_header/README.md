# _migration

- `legacy/` — original legacy SQL for each migrated model.
- `legacy_to_dbt_mapping.csv` — source-to-dbt code mapping.
- `diff_report.csv` — row-level diff / reconciliation report comparing dbt output to the production table.
- `reconciliation_report.md` — validation document with TPO sign-off.
