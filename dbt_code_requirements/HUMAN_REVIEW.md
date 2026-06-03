# Human PR-review check loop

> **Audience:** the human reviewer pulling a Thunderbolt-authored migration branch locally before merging. The Thunderbolt v2 agent's contract is in `AGENT_BRIEF.md` (§0–§10); this file documents the validation gate that runs *after* the agent's PR is open. The agent does not (and cannot) run any of these commands — it has no shell.
>
> CI runs two workflows on every PR (draft or not): `Precommit checks` (`make check`) and `dbt project evaluator` (`make check-dpe`). `make check-db` is the local one-shot equivalent (= `check` + `check-dpe`). Use this local loop when iterating on a failing CI run.

All commands are run from the workspace root (`~/GitHub/dma-ecolab-dbt/` locally, or `/data/<your-username>/dma-ecolab-dbt/` on the DMA pod). Set the target project with `BUNDLE=<name>` (shorthand for `new/<name>`) or `DBT_DIR=<relative path>` for projects outside `new/`. The examples below use `BUNDLE=<name>` for the common case.

## Prerequisites

`.env` with Snowflake credentials and `$ADO_PAT_FILE` (PAT for the private `edp_utils` package). See the workspace README. Verify with `make ado-check`.

## Set up (or refresh) the bundle

```bash
make check-init BUNDLE=<name>
```

Idempotent. Creates `new/<name>/.venv` if missing, copies the canonical check suite from `dbt_code_requirements/` into `new/<name>/`, installs the git hooks. Re-run any time the suite changes.

## Per-iteration: fast checks on files you just touched

```bash
make check BUNDLE=<name> FILES="models/staging/ebs/stg_ebs__foo.sql models/staging/ebs/_ebs__sources.yml"
```

`FILES` paths are relative to `new/<name>/`. `check` also auto-fixes trailing whitespace, missing EOF newlines, and sqlfluff style violations in-place — the lint output left over is what couldn't be repaired automatically.

## Fast checks across the whole bundle

```bash
make check BUNDLE=<name>
```

## Auto-fix only (no lint output)

```bash
make check-fix BUNDLE=<name>
```

## Full check including the DB-bound evaluator (matches CI)

```bash
make check-db BUNDLE=<name>
```

The hook IDs are listed in `.pre-commit-config.yaml`. Each violation prints in the form:

```
<file>:<line>: <human-readable message>
```

## The fix loop

```
1. Generate / edit SQL + YAML.
2. make check BUNDLE=<name> FILES="<files>"
3. If non-zero exit, patch every reported violation in place and go to 2.
4. Cap at 3 passes; if violations remain, list them for a human reviewer.
```

CI runs `make check-db`, which is `make check` + `dbt build --select package:dbt_project_evaluator dbt_project_evaluator_exceptions` at `severity=error`. The evaluator catches DAG-level issues (unused sources, source fanout, rejoining of upstream concepts, missing PK tests) that pre-commit can't see. Evaluator failures usually point at the `ref()` graph — re-check AGENT_BRIEF §3 and §4.
