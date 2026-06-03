**Table of contents**

- [Hotfix](#hotfix)
  - [Steps](#steps)
  - [Diagram](#diagram)
- [Rollback](#rollback)
  - [Description](#description)
  - [Decision table: materialization -\> rollback action](#decision-table%3A-materialization--%3E-rollback-action)
  - [Rollback runbook](#rollback-runbook)
    - [Purpose](#purpose)
    - [Preconditions](#preconditions)
    - [Rollback steps](#rollback-steps)
    - [Key Principles](#key-principles)

---

# Hotfix

**Use this hotfix workflow only when `dev` already contains unreleased changes** that must wait for the normal release window, but an urgent production fix is required.  
If `dev` and `main` are already synchronized and `dev` contains only the fix, use the standard release process instead—**do not use this hotfix workflow**.

## Steps

1. Create a `hotfix` branch from `dev`.
2. Implement the hotfix and validate it (tests, dbt runs, checks as required).
3. Commit and sync your changes to the remote `hotfix` branch.
4. Open a pull request from `hotfix` into `dev` and merge it.
5. Create a `release/hotfix` branch from `main`.
6. Cherry‑pick the hotfix commit from `dev` into `release/hotfix`.
7. Open a pull request from `release/hotfix` into `main`.
8. After approval, merge the PR into `main` (this deploys the hotfix to production).
9. To keep branches aligned, open and merge a pull request from `main` back into `dev`.

## Diagram

![hotfix workflow](assets/screenshots/hotfix_workflow.png)

# Rollback

All production releases are implicitly reversible at the code level via Git. However, data rollback strategy is evaluated per incident based on model materialization type and business impact.

## Description

Because our dbt Production environment is tied to the `main` branch, any merge to `main` is effectively a production release.

Therefore, the primary rollback mechanism is a Git rollback: restore `main` to the last known‑good commit by reverting the production merge commit. 

This approach is simple, auditable, and fast because it returns production to a previously reviewed and validated state. Any additional remediation depends on the model materialization (for example, views vs. stateful tables).

If required, rollback may additionally involve:

- Full-refresh of affected incremental models
- Manual table restoration (backup/clone) in Snowflake
- Targeted re-runs using `--full-refresh` or model selection

## Decision table: materialization -> rollback action

| Materialization | Rollback meaning | Rollback Action | Data Impact | When this is sufficient |
|---|---|---|---|---|
| View | Restore previous SQL logic | Revert `main` to last known‑good commit, then rerun the production job so view is recreated with the prior definition. | None | Most incidents where the issue is purely logic/SQL and no persisted table data needs cleanup. |
| Table | Restore previous SQL logic and rebuild the table | Revert `main` to last known‑good commit, then rerun the production job so table is recreated with the prior definition and fully loaded with current data. | Medium | When table can be safely rebuilt from source and you don’t need to preserve a mutated state. |
| Incremental | Restore logic and evaluate data already written | Revert `main` to last known‑good commit, then choose the safest data correction option: (a) rebuild affected incrementals, or (b) restore from a known‑good Snowflake copy/backup if the release introduced bad data changes. | High | When the incident is limited to logic and you can confidently correct/replace the mutated incremental state. |
| Ephemeral | Restore compiled SQL of downstream models | Revert `main` to last known‑good commit, then rerun the production job so downstream models are recreated with the prior definition. | None | Always sufficient. Ephemeral models are stateless and have no independent runtime footprint. |

## Rollback runbook

### Purpose

Provide a fast, auditable rollback path to restore production to a last known‑good state if a dbt production release causes issues.

### Preconditions

- Issue confirmed to be caused by the most recent merge to `main`
- A previously validated commit on `main` is identified as the rollback target
- Rollback decision approved by Release Owner / Tech Lead

### Rollback steps

1. Identify rollback target
   - Locate the merge commit that introduced the production issue
   - Identify the previous known‑good commit on `main`

2. Revert production code
   - Create a Git revert of the production merge commit (via PR, per branch policy)
   - Merge the revert PR into `main`

   > This restores the production codebase to the prior reviewed and approved state.

3. Trigger production rebuild
   - Allow the dbt Cloud Production job (tied to `main`) to run automatically
   - Monitor job execution until completion

4. Data handling (if applicable)
   - Views / Ephemeral: No additional action required (definitions are recreated)
   - Tables / Incremental models:
     - Assess whether data written by the failed release must be corrected
     - If required, rebuild affected models or restore from a known‑good Snowflake copy per incident scope

5. Validate recovery
   - Confirm dbt production job success
   - Validate critical downstream models / dashboards
   - Confirm issue is no longer present

6. Communicate & document
   - Notify stakeholders that production has been rolled back
   - Record:
     - Root cause
     - Rollback commit
     - Any data remediation performed
   - Create follow‑up work items if needed

### Key Principles

- `main` represents Production
- Rollback = revert to last known‑good commit
- Git provides the primary rollback mechanism
- Data remediation is evaluated per model materialization and impact
