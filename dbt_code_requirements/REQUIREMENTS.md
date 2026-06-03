# dbt Code Requirements — Automation Reference

> **Purpose:** Reference doc for the humans maintaining the FDM dbt code standards. Catalogues every requirement, says which are auto-enforced (pre-commit / CI) vs reviewer-only, and tracks the wiki page each rule comes from. For the *migration agent*'s short upfront brief, see `AGENT_BRIEF.md`.

## Source of truth

The authoritative requirements live in **Azure DevOps**. This folder is a snapshot of *what is automated*, *how it is automated*, and *what still requires human review*. If anything below conflicts with the wiki, the wiki wins.

- **Onboarding wiki — start here:** <https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/320/000-start-here>
- **Reference architecture (real dbt project we mirror):** <https://ecolabdev.visualstudio.com/EDP-DBT/_git/fdm_product> — a local snapshot is at `../reference/fdm_product/`
- **Vendored raw docs:** verbatim copies of the customer's onboarding chapters and the AI-checks spec live under `raw/` (`raw/documentation/dbt_onboarding/*.md`, `raw/tool__domain_provisioning/ai_checks.md`). The rules below distil those; when a rule cites a chapter, the raw copy is the local source.

Specific wiki pages are linked from the **Wiki source codes** table below.

## Wiki source codes

Every rule in this folder is labelled with the wiki page it came from. When adding a rule from a new page, append it here and tag the rule with the short code.

| Code | Wiki page |
|---|---|
| `clean-code` | [020 — Clean code principles for dbt projects](https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects) |
| `staging-layer` | [030 — Staging layer](https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer) |
| `intermediate-layer` | [040 — Intermediate layer](https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/323/040-intermediate-layer) |
| `marts-layer` | [050 — Marts layer](https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer) |
| `sources-yml` | "Requirements discussion Datafold with Tomasz" — wiki link TBD. Source/models YAML minimum tests: freshness warn ≤ 25h, unique, ≥ 1 `not_null`, `data_type` per column. |
| `fdm-structure` | "Requirements discussion Datafold with Tomasz" — wiki link TBD. Internal FDM-project folder spec: intermediate requires `<target>/` subfolder, marts has no subfolders, `models/audit/` holds the LAD-filtered diff baselines, and `_migration/` follows the standard structure. |
| `base-model-migration` | [01 — Base model migration](https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Projects%20Wiki/328/01_base_model_migration) |
| `materialization` | 060 — Materialization. Local copy: `raw/documentation/dbt_onboarding/060-materialization.md` |
| `snapshots` | 080 — Snapshots / SCD type-2 dims. Local copy: `raw/documentation/dbt_onboarding/080-snapshots-type2-dims.md` |
| `production-release` | 090 — Production release (hotfix flow, rollback). Local copy: `raw/documentation/dbt_onboarding/090-production-release.md` |
| `developer-workflow` | 010 — Developer workflow. Local copy: `raw/documentation/dbt_onboarding/010-developer-workflow.md` |
| `ai-checks` | AI-specific review checks. Local copy: `raw/tool__domain_provisioning/ai_checks.md` |
| `datafold` | Internal Datafold / dbt Cloud integration requirements (not from Ecolab wiki). |

## How to use this folder

Canonical configs/scripts live here; the workspace-level `Makefile` at `/data/lennart/dma-ecolab-dbt/Makefile` runs them against any dbt project. Set the target project with `BUNDLE=<name>` (shorthand for `new/<name>`) or `DBT_DIR=<relative path>` for anything not under `new/`:

```bash
make check-init BUNDLE=<name>                    # set up (or refresh) the suite — idempotent
make check BUNDLE=<name>                         # lint + auto-fix whitespace/EOF/sqlfluff style; no DB
make check BUNDLE=<name> FILES="path/to/x.sql"   # same, scoped to files
make check-fix BUNDLE=<name>                     # auto-fix hooks only (no lint output)
make check-db BUNDLE=<name>                      # + dbt_project_evaluator (needs Snowflake)
make check DBT_DIR=reference/fdm_product         # arbitrary folder, not under new/
make check-clean BUNDLE=<name>                   # undo check-init (rm .venv, .git, synced suite)
```

`make check` auto-fixes trailing whitespace, missing EOF newlines, and sqlfluff style violations in-place; the lint output that remains is what couldn't be fixed automatically (e.g. semantic findings from the custom `scripts/` checks).

**Env vars for the dbt templater:** sqlfluff's dbt templater compiles `profiles.yml`, which references env vars like `ECOLAB_SNOWFLAKE_ACCOUNT`. The Makefile sources `$(ENV_FILE)` (default `.env` at repo root) before each check command. Copy `.env.example` → `.env` to set up; pass `ENV_FILE=path` to point at a different file.

**Azure DevOps PAT (workspace prerequisite, not per-bundle):** the bundle's `packages.yml` declares `edp_utils` as `local: ../../private_deps/edp_utils` (resolving to the workspace-level vendored artifact), so `make check-init`'s `dbt deps` resolves it offline — no PAT needed. The PAT is needed only for `make refresh-vendored-deps` (workspace prereq: refreshes the vendored `edp_utils` artifact from ADO at the pinned revision) and for `dbt deps` against a bundle that has been swapped back to `private:` form via `make prepare-for-ado` (the pre-push state). Set `ADO_PAT_FILE` in `.env` to point at a user-local file holding a PAT with `Code (Read)` on `EDP-DBT`; see the workspace README's "Azure DevOps PAT" and "Private package vendoring" sections. Verify with `make ado-check`.

`make check-db` is what CI runs (`azure-pipelines.yml`). Locally, `make check BUNDLE=<name> FILES="..."` is the per-iteration command. After editing anything in this folder, re-run `make check-init BUNDLE=<name>` to refresh the bundle's copy.

---

## Coverage matrix

Each row is a rule from a wiki page (the `Source` column links it back). Status legend:

- 🟢 **Auto** — caught by a pre-commit hook in this folder (fails locally before commit/push)
- 🟢 **Auto (CI)** — caught only at CI gate time (typically by `dbt_project_evaluator`, since the rule needs the parsed dbt manifest)
- 🟡 **Partial** — tooling catches the common case but misses edge cases
- 🔴 **Manual** — no automation feasible; PR review only

### General

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| `profiles.yml` at project root contains a profile named `default` with a `target` resolving to an entry in `outputs` | `datafold` | 🟢 Auto | `scripts/project/check_profiles_yml.py` — well-known profile name lets the Datafold / dbt Cloud integration invoke dbt without discovering the name from dbt_project.yml |
| No Snowflake streams | `clean-code` | 🟢 Auto | `scripts/project/check_no_snowflake_streams.py` (grep) |
| No technical tables (`_STM`, `_STAGE`, `_TEMP`, `_KEY_MAP`) as sources or targets — hard constraint, slated for decommissioning | `clean-code` / `base-model-migration` | 🟢 Auto | `scripts/project/check_forbidden_models.py` — filename + `source()` refs + `config(alias=...)` + source-YAML `tables: name:` |
| No `ib_` (integration-base) tables as sources or targets — hard constraint | `base-model-migration` | 🟢 Auto | `scripts/project/check_no_ib_tables.py` — filename + `source()` refs + `config(alias=...)` + source-YAML `sources/tables: name:` |
| Keep `sources.yml` / `models.yml` up to date | `clean-code` | 🟡 Partial (CI) | `dbt_project_evaluator` flags undocumented sources/models |
| Document all sources and models | `clean-code` | 🟡 Partial (CI) | `dbt_project_evaluator` `fct_undocumented_*` rules |
| Use trusted hub packages or the vendored `edp_utils` artifact | `clean-code` | 🔴 Manual | Reviewer checks `packages.yml` — `dbt_utils` / `dbt_project_evaluator` resolve via dbt Hub; `edp_utils` is vendored at workspace-level under `private_deps/edp_utils/` (see workspace README "Private package vendoring") and referenced via `local: ../../private_deps/edp_utils`. No other private packages allowed. |
| `private_deps/<pkg>/` is read-only — fixes land upstream | `fdm-structure` | 🔴 Manual | Reviewer rejects any hand-edit under `private_deps/`. Refresh-from-upstream is `make refresh-vendored-deps`; bundles pick up the new artifact on next `dbt deps`. |
| Reuse `edp_utils` macros | `clean-code` | 🔴 Manual | Reviewer checks; `dispatch` config gives `edp_utils` priority where used |
| Use `dbt_utils.generate_surrogate_key` for hashed keys | `clean-code` | 🟢 Auto (marts) / 🔴 Manual elsewhere | `scripts/marts/check_marts_no_manual_surrogate_key.py` enforces this in `models/marts/`; elsewhere is reviewer-only |
| Use `dbt_utils.union_relations` in marts | `clean-code` | 🟢 Auto | `scripts/marts/check_marts_no_manual_union.py` |
| Staging models: select all source columns, no business filters | `clean-code` + Tomasz | 🔴 Manual | Reviewer. Wiki nuance (and refined in conversation with Tomasz): `where` is allowed and encouraged for dropping invalid rows / restricting to relevant subsets; `case when` is allowed for bucketing. The structural giveaways of business logic — joins and aggregations — are caught by `check_staging_no_joins.py` and `check_staging_no_aggregations.py`. A SQL grep can't draw the line, so this is left to review. |
| Filters in import CTEs, only needed columns | `clean-code` | 🔴 Manual | Reviewer |
| Renamed columns at start of `select` | `clean-code` | 🔴 Manual | Reviewer |
| Audit columns via `edp_utils.add_audit_columns` on table/incremental | `clean-code` | 🟢 Auto | `scripts/model/check_audit_columns.py` |

### Models

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Pluralized model names | `clean-code` | 🟡 Partial (CI) | `dbt_project_evaluator` `fct_model_naming_conventions` |
| Each model has a primary key | `clean-code` | 🟢 Auto (CI) | `dbt_project_evaluator` `fct_missing_primary_key_tests` |
| Underscores in model names (no dots) | `clean-code` | 🟢 Auto | dbt itself rejects dots; covered by parser |
| Consistent field names across models | `clean-code` | 🔴 Manual | Reviewer |
| Keys named `<entity>_key` (a key to `customers` is `customer_key`, not `id`) | `clean-code` | 🔴 Manual | Reviewer (semantic) |
| No abbreviations (`cust`, `o`) | `clean-code` | 🔴 Manual | Reviewer (high false-positive rate to automate) |
| General-purpose models live in `models/utilities/` (e.g. a `date_spine` from `dbt_utils`) | `staging-layer` | 🔴 Manual | Reviewer — folder convention, not a code rule |
| Avoid reserved words as column names | `clean-code` | 🟢 Auto | sqlfluff `references.keywords` (RF06) — **enabled here** |
| Timestamp columns `<event>_at` in UTC | `clean-code` | 🔴 Manual | Reviewer (semantic; tz not introspectable) |
| Event names in past tense | `clean-code` | 🔴 Manual | Reviewer |
| Price/revenue in decimal currency (else `_in_cents` suffix) | `clean-code` | 🔴 Manual | Reviewer |
| `snake_case` schema/table/column names | `clean-code` | 🟢 Auto | sqlfluff `capitalisation.identifiers` + `references.special_chars` |
| Business terminology over source terminology | `clean-code` | 🔴 Manual | Reviewer (needs glossary) |
| Versioned models use `_v1`, `_v2` | `clean-code` | 🔴 Manual | Reviewer |
| Column ordering by type (ids → strings → numerics → booleans → dates → timestamps) | `clean-code` | 🔴 Manual | Reviewer (could be tested against `information_schema` after run — not currently automated) |

### SQL

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Jinja comments `{# #}` for non-emitted comments | `clean-code` | 🔴 Manual | Reviewer |
| Trailing commas | `clean-code` | 🟢 Auto | sqlfluff `layout.commas` |
| 4-space indent | `clean-code` | 🟢 Auto | sqlfluff `layout.indent` |
| Line length ≤ 120 | `clean-code` | 🟢 Auto | sqlfluff `max_line_length = 120` |
| Lowercase keywords, identifiers, functions, literals, types | `clean-code` | 🟢 Auto | sqlfluff `capitalisation.*` |
| Explicit `as` aliasing | `clean-code` | 🟢 Auto | sqlfluff `aliasing.forbid` (force_enable) |
| Fields stated before aggregates/window functions | `clean-code` | 🔴 Manual | Reviewer |
| Aggregations/filters as early as possible | `clean-code` | 🔴 Manual | Reviewer |
| `group by 1, 2` (positional) preferred | `clean-code` | 🟢 Auto | sqlfluff `ambiguous.column_references` (implicit) |
| `union all` over `union` | `clean-code` | 🟢 Auto | sqlfluff `ambiguous.set_columns` + `scripts/model/check_union_all.py` (catches the cases sqlfluff misses) |
| Prefix columns with table name when joining 2+ tables | `clean-code` | 🟢 Auto | sqlfluff `references.qualification` (RF02) — **enabled in this folder's `.sqlfluff`** |
| Explicit `inner join` (not bare `join`) | `clean-code` | 🟢 Auto | sqlfluff `ambiguous.join` (AM06) — **enabled here** |
| Avoid table aliases in joins | `clean-code` | 🔴 Manual | Reviewer (sqlfluff actively prefers aliases; would conflict) |
| Left-to-right joins (no `right join`) | `clean-code` | 🟢 Auto | sqlfluff `convention.left_join` (custom rule, enabled here) |
| All `{{ ref() }}` in CTEs at top of file | `clean-code` | 🟢 Auto | `scripts/model/check_ref_at_top.py` |
| Import CTEs named after referenced table | `clean-code` | 🟡 Partial | Same script warns on obvious mismatches |
| Limit columns/rows in CTEs | `clean-code` | 🔴 Manual | Reviewer |
| CTE = single logical unit of work | `clean-code` | 🔴 Manual | Reviewer (subjective) |
| Verbose CTE names | `clean-code` | 🔴 Manual | Reviewer. **Scope:** every non-import CTE in intermediate + marts models. The name describes the *state of the data after the transformation*, not the action (`joined`, `unioned`, `feeder`, `keyed`, `final` in an intermediate/mart model — all reject). The staging `source` / `renamed` / `final` triplet is the one exception; AGENT_BRIEF §6 lists good / bad examples. |
| Duplicated CTEs → intermediate models | `clean-code` | 🔴 Manual | Reviewer |
| Last line is `select * from <final_cte>` | `clean-code` | 🟢 Auto | `scripts/model/check_select_star_final.py` |
| File-path header comment on line 1 (`-- models/...`) + `-- imports` / `-- transformations` / `-- final select` section markers, in order. `-- transformations` and `-- final select` are required; `-- imports` is optional (a model whose first CTE is already a transformation, e.g. `dbt_utils.union_relations`, has no separate import section). Canonical marker is `-- final select` (the wiki rule); Tomasz's ADO 166355 said `final query`, read as a select/query transposition. | `clean-code` / `staging-layer` / ADO #37208 (166352/166353/166354/166355) | 🟢 Auto | `scripts/model/check_model_skeleton.py` |
| No redundant pass-through final CTE — end with `-- final select` + `select * from <real_cte>`, **not** `final as (select * from <real_cte>)` followed by `select * from final` (adding the marker above the pass-through does **not** make it acceptable). Keys off the final select's CTE being a bare `select * from <one cte>`, so it rejects the no-op regardless of the CTE's name; a `final` CTE that does real work is fine. | `clean-code` / ADO #37208 (166351) | 🟢 Auto | `scripts/model/check_model_skeleton.py` |
| No `select *` in import CTEs — list the specific columns | `sources-yml` | 🟢 Auto | `scripts/model/check_no_select_star_in_import_cte.py`. **Slight deviation from Ecolab spec:** the original Tomasz rule is "`select *` is OK *if all columns are genuinely needed*"; we enforce the stricter, mechanically simple form "no `select *` in any import CTE" — the agent must always list columns explicitly. |
| Model-specific configs in the model | `clean-code` | 🔴 Manual | Reviewer |
| Directory-wide configs in `dbt_project.yml` | `clean-code` | 🔴 Manual | Reviewer |
| Format in-model config clearly | `clean-code` | 🔴 Manual | Reviewer |
| Every join has an `on` / `using` clause — no accidental `cross join` / cartesian product | `ai-checks` | 🔴 Manual | Reviewer (AI check) — an unqualified `join`/`,` with no `on` is a cartesian product; sqlfluff `ambiguous.join` (AM05) is not enabled in our `rules` set, so this is reviewer-caught for now |
| No `cross join` (or flag explicitly for the reviewer) | `ai-checks` | 🔴 Manual | Reviewer (AI check) — prohibited for now |
| No imported (`ref()`/`source()`) table left unused; no joined table left unreferenced | `ai-checks` | 🔴 Manual | Reviewer (AI check) — `check_ref_at_top.py` places imports in CTEs but does not detect *unused* ones |
| Import CTEs select only the fields actually used downstream | `ai-checks` | 🟡 Partial | `check_no_select_star_in_import_cte.py` forces explicit column lists; "only *used* columns" is reviewer-checked |
| Filter early (before joins) to reduce scanned volume | `ai-checks` / `clean-code` | 🔴 Manual | Reviewer (same intent as "aggregations/filters as early as possible") |
| Column renames confined to staging `stg_*` (1:1) — no renaming in intermediate/marts | `ai-checks` | 🟡 Partial | The 1:1 staging contract + source-macro location are enforced; "no renames outside staging" itself is reviewer-checked |

### YML

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| 2-space indent | `clean-code` | 🟢 Auto | yamllint |
| Block sequences indented one level (2 spaces) under their parent key | `clean-code` + Tomasz | 🟢 Auto | yamllint `indent-sequences: true`, with the `format-yaml` ruamel auto-fix hook before yamllint. Wiki phrasing "indented list items" is ambiguous; `reference/fdm_product/` mixes styles, so we picked the dbt-community default (indented) per the Tomasz refinement. |
| Single-entry lists as explicit list | `clean-code` | 🔴 Manual | Reviewer |
| Newline between dict list items | `clean-code` | 🟢 Auto | yamllint `empty-lines` |
| Line length ≤ 120 | `clean-code` | 🟢 Auto | yamllint `line-length` |

### Jinja

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Spaces inside Jinja delimiters (`{{ this }}`) | `clean-code` | 🟢 Auto | sqlfluff `jinja.padding` (JJ01) — **enabled here** |
| Newlines between logical Jinja blocks | `clean-code` | 🔴 Manual | Reviewer |
| 4-space indent inside Jinja blocks | `clean-code` | 🟡 Partial | sqlfluff `layout.indent` covers most; some edge cases manual |

### Git

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Branch names `feature/...`, `fix/...`, `refactor/...` (plus `hotfix/...`, `release/...` incl. `release/hotfix` for the production-release flow) | `clean-code` / `production-release` | 🟢 Auto | `scripts/project/check_branch_name.py` (pre-commit `pre-push` hook) + Azure Repos branch policy regex |
| Imperative commit messages | `clean-code` | 🟢 Auto | `scripts/project/check_commit_message.py` (commit-msg hook) |
| Commit early & often | `clean-code` | 🔴 Manual | Cultural; unenforceable |
| Feature branches cut from `dev`; PRs target `dev` (not `main`) | `developer-workflow` | 🔴 Manual | Human Git workflow — out of scope for the migration agent's code output; Azure Repos policy enforces server-side |

### Pull requests

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| One logical piece of work per PR | `clean-code` | 🔴 Manual | Reviewer |
| Body explains context | `clean-code` | 🟡 Partial | Azure Repos PR template (in reference project) |
| Links / screenshots / breaking-change notes | `clean-code` | 🔴 Manual | Reviewer |

### Staging layer

*Purpose: standardize one source table 1:1 — rename, cast, drop invalid rows — so downstream layers can trust shape and types. Rules below enforce the 1:1 contract and forbid business logic creeping in.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Subfolders organized by source system (not by domain/loader) | `staging-layer` | 🟡 Partial | `scripts/staging/check_staging_filename.py` — flags known-bad folder names (`finance`, `marketing`, `fivetran`, ...) |
| Each source-system folder has `_<src>__docs.md`, `_<src>__models.yml`, `_<src>__sources.yml` | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_required_yml_files.py` (always-run hook) |
| Filename pattern `stg_<source>__<entity>.sql` (double underscore) | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_filename.py` |
| Base models in `base/` subdir named `base_<source>__<entity>.sql` | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_filename.py` |
| Filename source matches parent directory | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_filename.py` |
| Plural entity names | `staging-layer` | 🔴 Manual | Wiki itself inconsistent (`stg_ebs__division_text.sql`) — reviewer-only |
| `{{ source() }}` only used in `models/staging/**` | `staging-layer` | 🟢 Auto | `scripts/staging/check_source_macro_outside_staging.py` |
| 1:1 staging↔source — exactly one `source()` per stg model, or only `ref('base_...')` | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_model_refs.py` |
| Base models use `source()` only, no `ref()` | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_model_refs.py` |
| No joins in staging (allowed only when composing base models) | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_no_joins.py` |
| No joins in base models | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_no_joins.py` |
| No aggregations in staging (`group by`, `having`, `sum/count/avg/min/max(...)`) | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_no_aggregations.py` |
| Materialized as view (not table/incremental/ephemeral) | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_view_materialization.py` |
| Standard `source`/`renamed` CTE pattern | `staging-layer` | 🔴 Manual | Too brittle to enforce; reviewer-only |
| Retain all source columns | `staging-layer` | 🔴 Manual | Needs source-schema introspection; reviewer-only |
| Use `codegen` to generate boilerplate | `staging-layer` | 🔴 Manual | Workflow recommendation, not a code rule |
| Use `insight_clean` schema until FDMs land (Q3 2026) | `staging-layer` | 🔴 Manual | Sourcing choice, not enforceable in code |

### Models YAML (per folder, all layers)

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| `_<src>__models.yml` per staging source-system folder | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_required_yml_files.py` (already wired) |
| `_int_<grouping>__models.yml` per intermediate grouping folder | `intermediate-layer` | 🟢 Auto | `scripts/intermediate/check_intermediate_required_yml_file.py` (already wired) |
| `models/marts/_marts__models.yml` exists when marts SQL exists | `sources-yml` | 🟢 Auto | `scripts/marts/check_marts_required_yml_file.py` |
| Each model has a `unique` test (column-level or table-level `dbt_utils.unique_combination_of_columns`) | `sources-yml` | 🟢 Auto | `scripts/model/check_models_yml.py` |
| Each model has ≥ 1 column with a `not_null` test | `sources-yml` | 🟢 Auto | `scripts/model/check_models_yml.py` |
| Every column declared in YAML has `data_type` | `sources-yml` | 🟢 Auto | `scripts/model/check_models_yml.py` |
| `data_type` values are lowercase | ADO #37208 (166358) | 🟢 Auto | `scripts/model/check_lowercase_data_types.py` |
| `combination_of_columns` as a block list (not inline `[...]`) | ADO #37208 (166364) | 🟢 Auto | `scripts/model/check_combination_of_columns_block.py` (gateable now that the `format-yaml` auto-fixer preserves block lists; yamlfix used to revert them) |
| Model `description` states business meaning/grain — no materialization type or migration history | ADO #37208 (166385) | 🟢 Auto | `scripts/model/check_description_no_materialization.py` |
| Column-level descriptions | `sources-yml` | 🔴 Manual | Explicitly left blank per current spec |

### Source YAML (per source-system folder)

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| One `_<src>__sources.yml` per source-system folder | `staging-layer` | 🟢 Auto | `scripts/staging/check_staging_required_yml_files.py` (already wired) |
| Each source table has `freshness.warn_after = {count: 25, period: hour}` (table-level or inherited from source) | `sources-yml` | 🟢 Auto | `scripts/staging/check_staging_sources_yml.py` |
| Each source table has a `unique` test (column-level `unique` or table-level `dbt_utils.unique_combination_of_columns`) | `sources-yml` | 🟢 Auto | `scripts/staging/check_staging_sources_yml.py` |
| Each source table has ≥ 1 column with a `not_null` test | `sources-yml` | 🟢 Auto | `scripts/staging/check_staging_sources_yml.py` |
| Every column declared in YAML has `data_type` | `sources-yml` | 🟢 Auto | `scripts/staging/check_staging_sources_yml.py` |
| `data_type` values are lowercase | ADO #37208 (166358) | 🟢 Auto | `scripts/model/check_lowercase_data_types.py` |
| No redundant `identifier` (equal to the table name) | ADO #37208 (166357) | 🟢 Auto | `scripts/staging/check_no_redundant_identifier.py` |
| `combination_of_columns` as a block list (not inline `[...]`) | ADO #37208 (166364) | 🟢 Auto | `scripts/model/check_combination_of_columns_block.py` (gateable now that the `format-yaml` auto-fixer preserves block lists; yamlfix used to revert them) |
| Column-level descriptions | `sources-yml` | 🔴 Manual | Explicitly left blank per current spec |
| No source declared but never referenced (zero-staging-model) | `sources-yml` | 🟢 Auto (CI) | `dbt_project_evaluator` rule `fct_unused_sources` — enforced at `severity=error` in `azure-pipelines.yml` |
| No source referenced by more than one staging model (1:1 from the source side) | `sources-yml` | 🟢 Auto (CI) | `dbt_project_evaluator` rule `fct_source_fanout` — enforced at `severity=error` in `azure-pipelines.yml` |

### Intermediate layer

*Purpose: break a complex dim/fact into a chain of reviewable single-step transformations. Rules below enforce the chain shape (one folder per target, ephemeral until the final view) and keep the layer off the source/mart boundaries.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Filenames start with `int_<grouping>` where `<grouping>` matches parent dir | `intermediate-layer` | 🟢 Auto | `scripts/intermediate/check_intermediate_filename.py` |
| Every intermediate model lives in a `<target>/` subfolder (no flat files) — overrides wiki's "folders optional" | `fdm-structure` | 🟢 Auto | `scripts/intermediate/check_intermediate_filename.py` |
| Each `<grouping>/` has `_int_<grouping>__models.yml` | `intermediate-layer` | 🟢 Auto | `scripts/intermediate/check_intermediate_required_yml_file.py` (always-run hook) |
| Materialized as `ephemeral` (default) or `view` (last in chain) — never table/incremental | `intermediate-layer` | 🟢 Auto | `scripts/intermediate/check_intermediate_materialization.py` |
| `{{ source() }}` not used in intermediate | `intermediate-layer` | 🟢 Auto | `scripts/staging/check_source_macro_outside_staging.py` (already wired) |
| Each intermediate model handles one transformation step | `intermediate-layer` | 🔴 Manual | Subjective; reviewer-only |
| Chain pattern (each int model's primary input is the previous) | `intermediate-layer` | 🟡 Partial (CI) | Out of scope for pre-commit; `dbt_project_evaluator` covers some of this |
| Last model in chain is the `view` (others ephemeral) | `intermediate-layer` | 🔴 Manual | Needs DAG to identify "last"; reviewer-only |
| Reserve the layer for complex logic (skip when staging → marts is enough) | `intermediate-layer` | 🔴 Manual | Workflow recommendation |
| Folders reflect **business groupings**, not source systems (contrast staging, which is by source) | `intermediate-layer` | 🟡 Partial | `<target>/` subfolder is enforced; "business grouping" semantics are reviewer-checked |
| Not exposed to end users / not in production schemas | `intermediate-layer` | 🔴 Manual | Reviewer (ephemeral/view-in-restricted-schema; semantic) |
| Group related entities (≈4–6) per intermediate; don't overload the final mart with joins | `intermediate-layer` | 🔴 Manual | Reviewer (heuristic) |
| Narrow the DAG, widen the tables — many inputs into a model is fine; avoid many outputs | `intermediate-layer` | 🔴 Manual | Reviewer (DAG shape) |

### Marts layer

*Purpose: the business-facing dim/fact surface that BI queries directly. Rules below enforce naming (`dim_` / `fct_`), composition from staging/intermediate via package macros, and audit/key conventions so every mart is consistent for consumers.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Filename starts with `dim_` or `fct_` | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_filename.py` |
| Legacy `_DIM_G` / `_FACT_G` suffix forbidden | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_filename.py` |
| No subfolders under `models/marts/` (each dim/fact is a single .sql at the marts root) | `fdm-structure` | 🟢 Auto | `scripts/marts/check_marts_filename.py` |
| Materialized as `table` (default) or `incremental` (not view/ephemeral) | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_materialization.py` |
| `edp_utils.add_audit_columns` on every marts model | `marts-layer` | 🟢 Auto | `scripts/model/check_audit_columns.py` (already wired; marts inherits table/incremental) |
| Use `dbt_utils.union_relations` — not manual `union all` of refs | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_no_manual_union.py` |
| Every mart model declares `config.access: public` + `config.contract.enforced: true` | `marts-layer` / ADO #37208 (166394, "major") | 🟢 Auto | `scripts/marts/check_marts_contract.py` |
| Hashed surrogate key via `dbt_utils.generate_surrogate_key` | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_no_manual_surrogate_key.py` — flags `md5/sha1/sha2/sha2_binary/hash(...)` outside `generate_surrogate_key(...)`. Scoped to `models/marts/`, so audit-column and CDC patterns elsewhere are not affected. |
| Marts compose from staging/intermediate, not other dims/facts | `marts-layer` | 🟡 Partial (CI) | `dbt_project_evaluator` `fct_rejoining_of_upstream_concepts` is the nearest auto-check; "simple description lookup" exception is undetectable. **Note:** the wiki also permits *thoughtful* mart-on-mart reuse (e.g. aggregating orders into a customer mart) avoiding circular deps; our default stance is stricter (compose upstream) — relax in review when a mart-on-mart genuinely avoids recompute. |
| Incremental "only when needed for performance" | `marts-layer` | 🔴 Manual | Subjective; reviewer |
| Name marts by entity / core concept (`customers`, `orders`); avoid time dimensions in pure marts (those are metrics) | `marts-layer` | 🔴 Manual | Reviewer (semantic) |
| Wide & denormalized; one core grain per mart; break overly-joined marts into intermediate models | `marts-layer` | 🔴 Manual | Reviewer (the "too many joins" threshold is subjective) |
| No department-specific marts (`finance_orders` / `marketing_orders`); use concept names (`tax_revenue`, `revenue`) | `marts-layer` | 🔴 Manual | Reviewer (semantic) |

#### Reporting layer (`rpt_`)

*A presentation model built on top of a `dim_`/`fct_` mart, used only when case-sensitive (camelCase) column names are unavoidable (e.g. Power BI). Apply the case-sensitive naming only in this final step.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Reporting model prefixed `rpt_` (built on a `dim_`/`fct_` mart) | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_filename.py` — `rpt_` allowed alongside `dim_`/`fct_` |
| `rpt_*` materialized as a `view` | `marts-layer` | 🟢 Auto | `scripts/marts/check_marts_materialization.py` — `rpt_*` exempt from the table/incremental rule (views by design) |
| Case-sensitive / camelCase column names confined to the `rpt_` step | `marts-layer` | 🔴 Manual | Reviewer (prefer unquoted `snake_case` everywhere else — see FAQ) |

### Audit layer

*Purpose: hold the row-level diff baselines used to validate each translated mart against the legacy Snowflake code. Each `models/audit/<legacy_table>.sql` is a specialised view of the legacy `base_model.<legacy_table>` filtered to in-scope rows by inner-joining to the current `{{ source() }}` tables — the legacy table retains history the sources have since dropped (Late Arriving Data), and diffing against raw legacy would surface those LAD-only rows as false positives. Per the reference project, audit models are disabled at the project level so they only compile on demand for diff validation, not on every `dbt run`.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Every mart has a corresponding `models/audit/<legacy_table>.sql` baseline view (`dim_<X>.sql` → `<X>_dim_g.sql`, `fct_<X>.sql` → `<X>_fact_g.sql`) | `fdm-structure` | 🟢 Auto | `scripts/marts/check_marts_audit_baseline.py` |
| Audit models inner-join `base_model.<legacy_table>` to in-scope `{{ source() }}` tables and return the legacy table's columns — no business logic, no aggregations | `fdm-structure` | 🔴 Manual | Reviewer; automation pending |
| `models/audit/` disabled at the project level (`audit: +enabled: false` in `dbt_project.yml`) — audit models compile on demand, not on every `dbt run` | `fdm-structure` | 🔴 Manual | Reviewer checks `dbt_project.yml` |
| `models/audit/` excluded from `dbt_project_evaluator` (`vars.exclude_paths_from_project: ["models/audit/", "analyses/audit/"]`) so project-shape checks don't flag the audit models | `fdm-structure` | 🔴 Manual | Reviewer checks `dbt_project.yml` |

### Materialization & incremental models

*Cross-layer materialization guidance (`materialization`). Per-layer defaults live in the layer sections above; this captures the incremental-model mechanics, which no check enforces.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Escalate materialization only as needed: `view` → `table` → `incremental` | `materialization` | 🔴 Manual | Workflow |
| Layer defaults set via `+materialized` in `dbt_project.yml` (cascades; override per-model) | `materialization` | 🔴 Manual | Reviewer |
| Incremental models declare a `unique_key` | `materialization` | 🔴 Manual | Reviewer |
| Incremental cutoff filter wrapped in `{% if is_incremental() %}` | `materialization` | 🔴 Manual | Reviewer |
| Cutoff pattern `where updated_at > (select max(updated_at) from {{ this }})` | `materialization` | 🔴 Manual | Reviewer |
| Late-arriving facts: subtract a lookback window from `max(updated_at)` | `materialization` | 🔴 Manual | Reviewer |
| Full refresh to realign (`dbt build --full-refresh -s <model>`); schedule during low-activity windows | `materialization` | 🔴 Manual | Workflow |
| Ephemeral only for light, early-DAG transforms used in ≤ 1–2 downstream models, not queried directly | `materialization` | 🔴 Manual | Reviewer |

### Snapshots / SCD type-2

*Slowly-Changing-Dimension history capture (`snapshots`). Not currently produced by the migration agent — documented so the conventions exist before snapshots are adopted. No pre-commit checks yet; the `source()`-location check now exempts the `snapshots/` directory because snapshots build on `source()` by design.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Snapshot built on a `source()` relation, not a transformed model | `snapshots` | 🔴 Manual | Reviewer. `check_source_macro_outside_staging.py` exempts `snapshots/`. |
| Clean/transform via an ephemeral model first, then snapshot that | `snapshots` | 🔴 Manual | Reviewer |
| Snapshotting a model is an exception — document why it's stable; avoid row churn | `snapshots` | 🔴 Manual | Reviewer |
| Prefer `strategy: timestamp`; use `check` only without a reliable `updated_at`, with minimal `check_cols` (no volatile cols) | `snapshots` | 🔴 Manual | Reviewer |
| `unique_key` truly unique in the snapshotted relation | `snapshots` | 🔴 Manual | Reviewer |
| `unique` + `not_null` tests on the key at the **source** level, before snapshotting | `snapshots` | 🔴 Manual | Reviewer |
| Materialize all snapshots in a dedicated `snapshots` schema | `snapshots` | 🔴 Manual | Reviewer |
| Defined in a YML config file `<entity>_snapshot.yml`; snapshot name `<entity>_snapshot` (never a legacy `.sql`) | `snapshots` | 🔴 Manual | Reviewer |
| Snapshot query deterministic — no joins / volatile columns | `snapshots` | 🔴 Manual | Reviewer |
| Document grain, strategy reasoning, change frequency; align source-sync / snapshot-run / business-change cadences | `snapshots` | 🔴 Manual | Reviewer + business owners |

### Release & rollback (process)

*`production-release` — the human release/hotfix/rollback process. Out of scope for the migration agent's code output; documented for completeness. The branch-name check allows the `hotfix/` and `release/` prefixes this flow uses.*

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| `main` = Production; any merge to `main` is a production release | `production-release` | 🔴 Manual | Process |
| Hotfix flow: `hotfix/<x>` from `dev` → PR into `dev`; `release/hotfix` from `main`, cherry-pick the fix → PR into `main`; then PR `main` → `dev` to realign | `production-release` | 🔴 Manual | Process (branch names allowed by `check_branch_name.py`) |
| Rollback = git-revert the production merge commit (via PR per branch policy) to last known-good | `production-release` | 🔴 Manual | Process |
| Rollback action by materialization: view → revert+rerun; table → revert+rebuild; incremental → revert+rebuild/restore; ephemeral → revert+rerun downstream | `production-release` | 🔴 Manual | Process |

### Migration folder

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| `_migration/legacy/` exists with ≥ 1 `.sql` file | `fdm-structure` | 🟢 Auto | `scripts/project/check_migration_folder_structure.py` |
| `_migration/diff_report.csv` exists | `fdm-structure` | 🟢 Auto | `scripts/project/check_migration_folder_structure.py` |
| `_migration/reconciliation_report.md` exists | `fdm-structure` | 🟢 Auto | `scripts/project/check_migration_folder_structure.py` |
| `_migration/legacy_to_dbt_mapping.csv` exists | `fdm-structure` | 🟢 Auto | `scripts/project/check_migration_folder_structure.py` |
| `_migration/README.md` exists and mentions each artifact | `fdm-structure` | 🟢 Auto | `scripts/project/check_migration_folder_structure.py` |

#### Artifact content schemas

`check_migration_folder_structure.py` enforces existence + the README-mentions-each rule, not column or section structure. The schemas below are reviewer-checked; drift surfaces in PR review. All `_migration/` artifacts are authored by the translation goal.

**`_migration/legacy/`** — verbatim copies of the legacy SQL files this bundle translates, preserving the original filenames from `old/<scope>/<Domain>/<Topic>/`. One file per legacy operation. No edits.

**Per-mart `MigrationArtifact`** — attached to each per-mart developer ticket via `attach_migration_artifact`. Carries the per-mart diff result and the developer agent's interpretation. The lead's finalize ticket aggregates one row per `MigrationArtifact` into `diff_report.csv` (below).

Fields (listed in **emit order** — fill them in this sequence when constructing
the artifact; raw evidence first, derived score next, final verdict last):

| Field | Value |
|---|---|
| `asset_path` | 3-tuple `(database, schema, table)` — the legacy mart's FQN (preferred) or the translated mart's FQN. |
| `validation` | Array of `DataDiffValidation` entries (each carrying a `datadiff_id`) and/or `DbtUnitTestValidation` entries. **Raw evidence — emit FIRST.** |
| `match_notes` | Per-column counts + justifications + row-count explanations describing how the migrated output compares to the source — what matches, what differs and why it's acceptable. Derived from the `validation` entries. **Write this BEFORE deciding `matches_source`.** Unconditional — fill it whether the diff is clean or not. Content rules below. |
| `matches_source` | `true` iff the diff is empty within tolerance AND row counts identical. `false` otherwise — including when the diff is non-empty but every difference is justified. **Set after laying out `validation` and `match_notes` above.** |
| `confidence` | One of `very_high` / `high` / `medium` / `low` / `very_low`. **Overall verdict — set LAST**, once the evidence + analysis + matches_source are filled. Semantics below. |

The emit order is load-bearing: LLM agents authoring this artifact stream
field values token-by-token, so each field's value is conditioned on what
was already written. Filling `matches_source` or `confidence` first would
make every subsequent field a justification of an already-committed
verdict rather than the cause of one. `DbtUnitTestValidation` follows the
same rule — its `notes` field is emitted before `passed`.

**`match_notes` content rules** (load-bearing):

1. **Per-column counts must come from a query, not the sample.** `retrieve_data_diff_results` returns a row-level sample (~1,000 rows) plus exclusive-row dumps; it does **not** return a per-column aggregate. Counts inferred from the sample are extrapolations and may be off by an order of magnitude or more. For every column the agent claims differs on N rows, that N MUST come from an explicit query of the form:

   ```sql
   select count(*) as differing_rows
   from <translated_mart_fqn> t
   join <legacy_audit_view_fqn> l using (<pk_columns>)
   where t.<col> is distinct from l.<col>;
   ```

   The query and its numerical result MUST appear earlier in the same ticket's activity (as a `run_query` call), so the reviewer can re-run the same query for verification.

2. **Per-column-completeness gate.** Whenever the diff in `validation` shows ≥ 1 column with non-zero differing rows (visible either in the diff's column-level diffs or in any exclusive-row dump), the agent MUST — before deciding `matches_source` and `confidence` — enumerate every such column. For each, the agent MUST either:
   - (a) cite a verified per-column count from rule 1 AND an explanation in `match_notes`, OR
   - (b) lower `confidence` to `low` (or below) AND explicitly note the column as "unverified" in `match_notes`.

   Silently omitting a differing column from `match_notes` is forbidden. The failure mode it produces: a dominant-regression column (e.g. one differing on a large fraction of rows) goes unmentioned because no sampled rows happened to surface it, and the artifact ships with `confidence: high` based on the few columns that *were* sampled.

3. **Row-count differences must be justified.** Any non-zero exclusive-row count on either side (`rows_added` / `rows_removed` in the diff's `cache_stats`) MUST be explained in `match_notes` — name the rows by PK or by a shared shape (e.g. `product_cd = '#REF!'` outliers, soft-deleted rows with `deletion_flg = 'X'`), AND name the SQL mechanism producing them (e.g. "translated mart reads the full base IA table per AGENT_BRIEF §2; the legacy CDC stream had filtered these rows out").

**`confidence` semantics** (load-bearing — every `MigrationArtifact` carries a value):

- `very_high`: empty diff (no `include_columns` differences) AND identical row counts. Reserved for byte-for-byte matches.
- `high`: **every** column with non-zero differences has been (a) named in `match_notes`, (b) cited with a verified per-column count from an explicit query per rule 1 above (sample-derived counts do not satisfy this), AND (c) explained by a documented cause — upstream drift with invariant-5 evidence, translation choice with justification, or known dbt-only enrichment. Row-count differences are justified per rule 3.
- `medium`: at least one column-group is query-verified and explained, but at least one differing column-group remains unverified. Reviewer must run the missing verification queries before merge.
- `low`: only sample-based reasoning was performed; per-column counts are extrapolations. Reviewer must rerun verification before merge.
- `very_low`: verification not feasible (translation incomplete, dbt run failed, source unreachable, retention window expired and column reconstruction impossible). Escalate.

**Any `confidence` ≥ `medium` requires at least one query-verified per-column count cited in `match_notes`.** A `MigrationArtifact` with `matches_source: false` and `confidence: high` whose `match_notes` cites no per-column query MUST be rejected by the reviewer and bounced back to the developer ticket.

**`_migration/diff_report.csv`** — one row per translated mart.

| Column | Value |
|---|---|
| `mart_name` | Translated mart filename without extension, e.g. `dim_product_sales`. |
| `legacy_fqn` | 3-part FQN of the legacy mart this translation replaces, e.g. `eg_prd_prep_db.base_model.product_sales_dim_g`. |
| `audit_view_path` | Path to the LAD-filtered baseline relative to bundle root, e.g. `models/audit/product_sales_dim_g.sql`. |
| `data_diff_url` | Datafold diff URL the translation goal recorded for this mart. |
| `data_diff_id` | Numeric `DataDiff.id` the URL points at. |
| `status` | `pass` (empty diff within tolerance) / `fail` (non-empty, unjustified) / `escalated` (non-empty, justified or escalated to a human). |
| `notes` | Short free-text — `match_notes` excerpt for non-pass rows, blank otherwise. |

**`_migration/reconciliation_report.md`** — fixed-template markdown. Authored by the translation goal; signed off by the human PR reviewer in the final section. **Audience: the customer's data lead.** Every divergence the mart-side diff surfaces must trace back to a concrete origin — a source-table change, a transformation choice, a known dbt-only enrichment — with enough evidence that the reviewer can approve without re-deriving the trace themselves. Evidence shape is fixed by invariant 5 below.

**Seven invariants the report must respect** (load-bearing — surface in PR review):

1. **Quantification in every column heading.** Each `#### Column:` sub-subsection's heading must carry both an absolute count and a percentage of total mart rows: `~<count> mart rows (<pct>% of mart)`. The count is the **mart-side** row-difference count (per the per-mart diff). If a source-side diff has a different cardinality than the mart (e.g. a lookup-table-keyed diff vs. a row-of-mart diff), the row-blast-radius factor goes in the Origin paragraph; never replace the mart-side count with the source-side count in the heading. `## Summary` must additionally cite the aggregate **rows-fully-matching-across-all-included-columns** count + percentage so the customer reads magnitude before details.
2. **Impact-ordered sub-subsections.** Sub-subsections under each mart's `### <mart_name>` block are ordered by **descending mart-rows-affected**; ties broken alphabetically by column name.
3. **Shared caveats hoisted to the mart block.** Caveats that apply to every per-column diff for a mart live in a single `**Caveats (apply to all per-column diffs below):**` paragraph at the top of each `### <mart_name>` subsection. Per-column sub-subsections may NOT repeat those caveats; they may only add caveats genuinely specific to that one column.
4. **Why-first framing.** `## Summary` leads with *why* (root cause + evidence summary, including any retention/feasibility caveat that limits the strength of the evidence) and *how much* (NK completeness + fully-matching aggregate + affected column-groups in impact order), before any per-column details. Each per-column block leads with a one-line "What changed" (concrete before/after value) before Origin.
5. **Source-drift evidence sufficiency.** "The upstream source changed" is a strong claim, and a diff of `current IA` vs `legacy mart joined back to IA key` does **not** prove it on its own — that diff conflates three independent things: actual IA drift between the legacy refresh time and now, any transformation the legacy chain (`IA → IB → legacy mart`) applies to the column, and any asymmetry between the legacy chain and the translated chain. Each per-column block must establish source drift using **one** of the three methods below, chosen by which preconditions hold; pick the strongest method available, and never embed only the soft-proxy diff and assert drift.

   **Method 1 — Snowflake Time Travel** (preferred when retention covers the legacy refresh timestamp). Diff `<ia_source_table> AT(TIMESTAMP => '<legacy_refresh_ts>')` vs current `<ia_source_table>`, filtered to the diverging column(s) and the NKs that show divergence in the mart. Preconditions: (a) the legacy mart's refresh timestamp is recoverable — typically from the legacy mart's `aud_sf_*` audit columns on a row that exhibits the divergence; (b) the source database's `DATA_RETENTION_TIME_IN_DAYS` covers that timestamp — verify with `SELECT 1 FROM <ia_table> AT(TIMESTAMP => '<legacy_refresh_ts>') LIMIT 1;` and confirm it returns a row.

   **Method 2 — Legacy-chain pass-through proof.** When Time Travel isn't available, prove that the legacy chain does not transform the diverging column — every hop from `IA → IB → legacy mart` passes the column through unchanged (no rename to a different semantic name, no cast that changes representation, no `COALESCE`/`CASE`/regex/string-op, no lookup-based substitution). Only when pass-through holds at *every* hop does the soft-proxy diff (`current IA` vs `legacy mart`) reduce to source drift. The block must enumerate, in execution order, every legacy hop the column flows through and cite the artifact you inspected at each hop to confirm pass-through (legacy SQL file + line range, DKG `:Transformation` node id, or vendor migration doc). If pass-through fails at any hop, do NOT use Method 2 — fall through to Method 3.

   **Method 3 — Two-hop decomposition** (only when neither Method 1 nor Method 2 holds). Run two diffs: `current IA vs current IB` (hop 1) AND `current IB vs legacy mart joined back to IA key` (hop 2). This localizes where the divergence enters but does **not** prove source drift — a nonzero hop-1 diff is also consistent with IB applying transformation logic to a stable IA. The per-column block must downgrade the Origin claim language from "upstream IA refreshed" to "consistent with source drift; transformation cause in the legacy chain not independently excluded", AND the mart row in `## Per-mart results` escalates from `pass` to `escalated` for the affected columns regardless of mart-row magnitude.

6. **Customer voice.** The body must not contain agent-internal identifiers (ticket UUIDs, goal UUIDs, remediation commit SHAs), materialized-alias suffixes (write `dim_product_sales`, not `DIM_PRODUCT_SALES_91F5F050`), references to `AGENT_BRIEF` / `REQUIREMENTS` / "Method N" / "invariant N", or agent role names (`developer`, `lead`, `reviewer`). Restate reasoning in plain English — e.g. "every hop is a bare column alias, so the divergence cannot be a translation defect" rather than "Method 2 — legacy-chain pass-through proof".
7. **One representation per fact.** Each `#### Column:` block uses a fixed five-step shape: *What changed* (concrete before/after) → *Why it changed* (name the source column) → *Why it isn't a translation defect* (one-line bare-column proof) → *Verify* (count query) → *Lineage* (Mermaid only when the chain has more than two hops). No prose "hops walked" enumeration, no per-hop citation list — pick one representation per block. The Mermaid is canonical when present; otherwise the bare-column-proof sentence carries the chain.

````markdown
# Reconciliation report — <bundle>

## Summary

Two paragraphs. **First — why** (root cause + evidence summary, including any retention/feasibility caveat that limits the strength of the evidence): a one- to two-sentence statement of *why* the non-pass marts diverge from the legacy ones, plus the evidence that supports the claim. **Second — how much**: NK completeness (rows on both sides / rows missing), aggregate "rows fully matching across all included columns" count + percentage, and the affected column-groups enumerated in **descending order of mart rows affected**. The customer reads magnitude here without opening any diff URL.

## Per-mart results
| Mart | NK match | Rows fully matching | Column deltas | Status | Audit view | Diff URL |
|---|---|---|---|---|---|---|
| <mart_name> | <matching_nk> / <total_nk> (<pct>%) | <fully_matching_rows> / <total_nk> (<pct>%) | <count of column-groups with non-trivial deltas, or "—" if pass> | <pass/fail/escalated> | `models/audit/<legacy_table>.sql` | <url> |
| … | … | … | … | … | … | … |

`Status` sits **after** the supporting metrics on purpose: when an LLM
authors this table row-by-row, it streams `NK match` and `Rows fully
matching` before writing the verdict — so the verdict cell can condition
on the numbers in front of it instead of being committed first and
justified afterwards. Mirrors the field-order discipline on the per-mart
`MigrationArtifact` above.

## Deltas + anomalies

For every mart with status ≠ pass: one subsection per mart. Inside, **one sub-subsection per column-group** with a non-trivial delta. Omit the §Deltas block entirely if every mart passed.

### `<mart_name>` — <status>

Diff URL: <mart-side diff url>
Headline: <one sentence — overall shape of the divergence in this mart>

**Caveats (apply to all per-column diffs below):** <one paragraph listing every blanket reservation that applies across this mart's sub-subsections. Per-column sub-subsections must NOT repeat caveats stated here; they may only add caveats genuinely specific to that one column.>

<Sub-subsections that follow are ordered by descending mart-rows-affected. Ties alphabetical by column name. The row count + percentage appears in the heading itself so a reader scanning the H4 outline immediately sees magnitude.>

#### Column: `<delta_column>` — ~<row-count> mart rows (<pct>% of mart)

**What changed.** <One line — concrete before/after value, e.g. translated `<new_value>` vs. legacy `<old_value>` plus a short description of the difference.>

**Origin.** <One paragraph: which source column(s) feed this mart column, and why the values diverge from the legacy mart. Concrete — name the table, column, and the nature of the change. If the source-side row count differs from the mart-side row count (lookup-table cardinality vs row-of-mart cardinality), explain the blast-radius factor here.>

**Verification queries** (executed against the current state of the source — copy/paste-able by the customer):

```sql
-- <one or more SELECTs against the upstream source(s) that return the
-- current value(s) supporting the Origin claim, plus a comment line
-- stating the expected result.>
```

**Column lineage** (from the DKG, target mart column ← source columns):

```mermaid
graph LR
  src["<source_db.schema.table>.<column>"] --> stg["<staged_fqn>.<column>"]
  stg --> int["<intermediate_fqn>.<column>"]
  int --> mart["<mart_fqn>.<column>"]
  legacy_src["<source_db.schema.table>.<column>"] --> legacy_mart["<legacy_mart_fqn>.<column>"]
```

The two paths (translated mart / legacy mart) share the same source — that's the evidence the translation reproduces the legacy lineage. The divergence is data-side, not logic-side.

**Source-drift evidence** (one method only — pick the strongest available per invariant 5; never embed only a `current IA vs legacy mart` soft proxy and assert drift):

- Method: <`Time Travel` | `Legacy-chain pass-through proof` | `Two-hop decomposition`>

If **Method 1 — Time Travel**:

- Legacy refresh timestamp: <ISO-8601 timestamp + the legacy-row source field it came from, e.g. `aud_sf_updated_at` on a row exhibiting the divergence>
- Retention verification: <one line — the `AT(TIMESTAMP => '<ts>') LIMIT 1` query and that it returned a row, confirming the source database's retention covers the timestamp>
- Diff URL (IA `AT(TIMESTAMP => '<ts>')` vs current IA): <url>
- Diff ID: <numeric `DataDiff.id`>

If **Method 2 — Legacy-chain pass-through proof**:

- Bare-column proof: <one line stating that the column passes through every legacy hop unchanged (no rename to a different semantic name, no cast that changes representation, no `COALESCE`/`CASE`/regex/string-op, no lookup substitution), with one inline citation per hop — legacy SQL file + line range, DKG `:Transformation` node id, or vendor migration doc. The Mermaid lineage above is the canonical representation of the chain; don't re-enumerate the hops here in prose.>
- Cardinality note (only if it applies to *this* column — otherwise omit): <e.g. "Source-side cardinality is <source-key>-level (N rows); mart-side blast radius via the <key> join is ~Nk rows.">

The per-mart diff URL in `## Per-mart results` already provides the soft-proxy diff against the legacy mart; do not re-link or re-attach a separate diff here — the bare-column proof + that mart-level URL is the evidence pair.

If **Method 3 — Two-hop decomposition**:

- Hop 1 (`current IA vs current IB`): URL <url>, Diff ID <id>
- Hop 2 (`current IB vs legacy mart`, joined back to IA key): URL <url>, Diff ID <id>
- Downgrade applied: confirm that this column's mart row in `## Per-mart results` is `escalated` (not `pass`) and that the §Summary claim language reads "consistent with source drift; transformation cause in the legacy chain not independently excluded" (not "upstream IA refreshed").

(Repeat per column-group in descending impact order — biggest mart-rows-affected first. Group columns that share the same origin under one source-trace block when natural.)

#### Excluded columns

For every column dropped from `include_columns`, name it and the reason in one line each. Typical exclusions for an Ecolab mart:

- The mart's surrogate key (`<mart>_key`) — emitted by `dbt_utils.generate_surrogate_key`; hash output not byte-for-byte compatible with the legacy `IB_*_DIM_KEY_MAP` routine on the source side.
- `aud_created_at` / `aud_updated_at` / `aud_dbt_invocation_id` / `aud_dbt_run_started_at` — emitted by `edp_utils.add_audit_columns()` on the translated mart only; no counterpart on the legacy mart.
- Legacy `aud_sf_*` columns — exist only on the legacy side by design; the translated mart does not reproduce them.
- Anything else dbt-only on the translated mart that has no counterpart on the legacy mart.

## Sign-off
<Blank — populated by the human PR reviewer on approval.>
````

**Constructing the column lineage from the DKG.** The DKG holds the legacy column-lineage graph: `(:Column)-[:FEEDS_INTO]->(:Column)` edges chain raw-source columns through IB writers to the legacy mart's columns. The translated chain reproduces the same edges in dbt. For each delta column, query:

```cypher
MATCH path = (src:Column)-[:FEEDS_INTO*1..6]->(tgt:Column {id: 'col:<legacy_mart_fqn>.<column>'})
RETURN [n IN nodes(path) | {id: n.id, name: n.name}] AS chain,
       length(path) AS hops
ORDER BY hops
LIMIT 50
```

Render the shortest chain as a Mermaid `graph LR` — that's the **legacy-side**, column-level. Build the parallel **translated-side** chain by reading the bundle's dbt SQL one column at a time: start at the translated mart's delta column, find the `ref()` in its model and the projection (`select <upstream_col> as <this_col>` or the same name if no rename), open that upstream model, repeat. Stop at the `source()` call — its column is the IA leaf. Import CTEs use explicit column lists (no `select *`), so each hop is a literal projection you read off the SQL. `legacy_to_dbt_mapping.csv` is intentionally body-empty until DKG `MAPS_TO` edges land — don't read from it.

**`_migration/legacy_to_dbt_mapping.csv`** — many-to-many mapping between legacy SQL files and translated dbt models. One row per `(legacy file, dbt model)` edge: a legacy file split across multiple dbt models produces multiple rows; multiple legacy files consolidated into one dbt model produces multiple rows.

| Column | Value |
|---|---|
| `legacy_sql_file` | Relative path under `old/<scope>/<Domain>/<Topic>/`, e.g. `output/Finance/Accounts Receivable/upd_dim_dunning_dim_g.sql`. |
| `legacy_fqn` | 3-part FQN of the legacy target the file writes (the MERGE target, or the table the file otherwise produces), e.g. `eg_prd_prep_db.base_model.dunning_dim_g`. |
| `translated_model_path` | Relative path under `new/<bundle>/models/`, e.g. `marts/dim_dunning.sql` or `intermediate/dunning/int_dunning__base.sql`. |
| `translated_dbt_fqn` | 3-part FQN the translated model materializes to in the target warehouse. |

**`_migration/README.md`** — table of contents. Must mention each artifact above by name (the structure check enforces this). One-line description per artifact is sufficient.

### Project compliance (dbt_project_evaluator)

| Rule | Source | Status | Mechanism |
|---|---|---|---|
| Full project-evaluator suite | `clean-code` | 🟢 Auto | CI runs `dbt build --select package:dbt_project_evaluator dbt_project_evaluator_exceptions` with `DBT_PROJECT_EVALUATOR_SEVERITY=error` |
| Exceptions tracked | `clean-code` | 🟢 Auto | `seeds/dbt_project_evaluator_exceptions.csv` |
| Exceptions to `dbt_project_evaluator` rules require approval before implementation | `clean-code` | 🔴 Manual | Process — approve with the EDP-DBT owners (Ryan Knudson / Tomasz Kaczmarek) before adding a row to the exceptions seed |

---

## What is *not* covered and why

The following requirements have **no automation in this folder** and require PR review:

- **Semantic naming choices** — pluralization beyond evaluator's partial check, abbreviation policing, business-vs-source terminology, past-tense events, `_v1` versioning, `<event>_at` UTC suffix, decimal-currency vs `_in_cents` — all require business/glossary context.
- **SQL micro-style inside a select** — field/aggregate ordering, "aggregations as early as possible", CTE scope, verbose CTE naming, table-alias avoidance, "renamed columns at start of select", column-type ordering — subjective or fights the linter.
- **Package usage** — use of `dbt_utils.generate_surrogate_key`, `dbt_utils.union_relations`, `edp_utils.add_audit_columns`. The audit-columns case **is** automated; the others are reviewer-only.
- **PR shape** — one-logical-unit, screenshots, validation queries, breaking-change communication.
- **Commit cadence** — "commit early & often" is cultural.

When adding a new rule from the wiki, update the matrix above and add (or extend) a check under `scripts/`.

---

## Files in this folder

### Configs

| File | What it does |
|---|---|
| `.sqlfluff` | sqlfluff config — superset of the reference project's, with `RF02`, `AM06`, `JJ01`, `RF06`, and `convention.left_join` enabled |
| `.yamllint.yml` | yamllint rules matching the wiki's YML style (2-space indent, ≤120 char lines, …) |
| `.pre-commit-config.yaml` | Wires sqlfluff, yamllint, and all `scripts/*.py` into pre-commit |
| `azure-pipelines.yml` | CI gate — runs pre-commit + `dbt_project_evaluator` at `severity=error` |
| *(Makefile lives at workspace root)* | The workspace-level `Makefile` at `/data/lennart/dma-ecolab-dbt/Makefile` provides `make check-init / check / check-db / check-clean BUNDLE=<name>` (or `DBT_DIR=<path>`). |

### Scripts — general / cross-layer

| File | What it does |
|---|---|
| `scripts/project/check_no_snowflake_streams.py` | Fails on `create stream`, `stream on`, `system$stream_*` |
| `scripts/project/check_forbidden_models.py` | Fails on `_STM` / `_STAGE` / `_TEMP` / `_KEY_MAP` tables — filenames, `source()` refs, `config(alias=...)`, source-YAML table names |
| `scripts/project/check_no_ib_tables.py` | Fails on `ib_` (integration-base) tables — filenames, `source()` refs, `config(alias=...)`, source-YAML names |
| `scripts/model/check_audit_columns.py` | Fails when a `table`/`incremental` model omits `edp_utils.add_audit_columns` |
| `scripts/model/check_ref_at_top.py` | Fails when `{{ ref() }}` appears outside a top-of-file import CTE |
| `scripts/model/check_select_star_final.py` | Fails when the last statement isn't `select * from <cte>` |
| `scripts/model/check_model_skeleton.py` | Fails on a missing/incorrect file-path header, missing/misordered/misspelled `-- imports` / `-- transformations` / `-- final select` markers, or a redundant `final as (select * from x)` pass-through final CTE. Skips `TODO(translation):` placeholders. |
| `scripts/model/check_no_select_star_in_import_cte.py` | Fails on `select *` inside any import CTE (a top-level CTE that contains a `source()` or `ref()` call). Stricter than the original spec; see matrix note. |
| `scripts/model/check_union_all.py` | Fails on bare `union` (catches cases sqlfluff misses) |
| `scripts/staging/check_source_macro_outside_staging.py` | Fails on `{{ source() }}` outside `models/staging/**`. Exempts files under a `snapshots/` directory (snapshots build on `source()` by design). |

### Scripts — staging layer

| File | What it does |
|---|---|
| `scripts/staging/check_staging_filename.py` | Bad staging filenames, mismatched source dir, forbidden folder names |
| `scripts/staging/check_staging_required_yml_files.py` | Source-system folder missing `_<src>__docs.md` / `_<src>__models.yml` / `_<src>__sources.yml` |
| `scripts/staging/check_staging_model_refs.py` | `source()` / `ref()` patterns in `stg_*` and `base_*` |
| `scripts/staging/check_staging_no_joins.py` | Joins in staging (unless composing base models) and any join in base |
| `scripts/staging/check_staging_no_aggregations.py` | `group by` / `having` / `sum(...)` / etc. in staging |
| `scripts/staging/check_staging_view_materialization.py` | Staging file overrides to `table` / `incremental` / `ephemeral` |
| `scripts/staging/check_staging_no_business_logic.py` | _Disabled._ Flagged `where` / `case when` indiscriminately; commented out in `.pre-commit-config.yaml`. See matrix row + script header for rationale. |
| `scripts/staging/check_staging_sources_yml.py` | `_<src>__sources.yml` contents: freshness 25h, `unique`, ≥ 1 `not_null`, `data_type` on every column |

### Scripts — intermediate layer

| File | What it does |
|---|---|
| `scripts/intermediate/check_intermediate_filename.py` | Filename mismatch with parent dir, or flat file under `models/intermediate/` |
| `scripts/intermediate/check_intermediate_required_yml_file.py` | Missing `_int_<grouping>__models.yml` |
| `scripts/intermediate/check_intermediate_materialization.py` | Override to `table` / `incremental` |

### Scripts — marts layer

| File | What it does |
|---|---|
| `scripts/marts/check_marts_filename.py` | Missing `dim_` / `fct_` / `rpt_` prefix, legacy `_DIM_G` / `_FACT_G` suffix, or any subfolder under `marts/` |
| `scripts/marts/check_marts_materialization.py` | Override to `view` / `ephemeral` (exempts `rpt_*` reporting models, which are views by design) |
| `scripts/marts/check_marts_no_manual_union.py` | Manual `union all` of refs instead of `dbt_utils.union_relations` |
| `scripts/marts/check_marts_no_manual_surrogate_key.py` | `md5`/`sha1`/`sha2`/`sha2_binary`/`hash(...)` outside `dbt_utils.generate_surrogate_key(...)` |
| `scripts/marts/check_marts_required_yml_file.py` | Marts SQL exists but `models/marts/_marts__models.yml` is missing |
| `scripts/marts/check_marts_contract.py` | Marts model in `_*__models.yml` missing `config.access: public` or `config.contract.enforced: true` |
| `scripts/marts/check_marts_audit_baseline.py` | Mart present but the corresponding `models/audit/<legacy_table>.sql` baseline view is missing |

### Scripts — YAML contents (all layers)

| File | What it does |
|---|---|
| `scripts/model/check_models_yml.py` | Any `_*__models.yml`: every model has `unique`, ≥ 1 `not_null`, `data_type` on every column |
| `scripts/staging/check_no_redundant_identifier.py` | Source table whose `identifier` equals its `name` (case-insensitive) — redundant, delete it |
| `scripts/model/check_lowercase_data_types.py` | Any `data_type` in a `_*__sources.yml`/`_*__models.yml` column that isn't lowercase |
| `scripts/model/check_description_no_materialization.py` | Model `description` mentioning materialization type (`ephemeral`/`materialized`/`incremental`) or migration history (`legacy`/`migration`/`base_model`) |
| `scripts/model/check_combination_of_columns_block.py` | `combination_of_columns:` written inline `[...]` instead of a block list |
| `scripts/project/format_yaml.py` | The YAML auto-fixer (ruamel round-trip) — `.pre-commit-config.yaml` `format-yaml` hook. Normalizes indent/quotes, wraps long plain scalars to ≤120, preserves the author's block/flow choice. Replaced yamlfix. |

### Scripts — migration folder & git

| File | What it does |
|---|---|
| `scripts/project/check_migration_folder_structure.py` | `_migration/` layout: `legacy/*.sql`, `diff_report.csv`, `reconciliation_report.md`, `legacy_to_dbt_mapping.csv`, `README.md` (mentioning each) |
| `scripts/project/check_profiles_yml.py` | `profiles.yml` exists at project root with a profile named `default`, having a `target:` that resolves to an entry in `outputs:` |
| `scripts/project/check_branch_name.py` | Branch not matching `^(feature|fix|refactor|hotfix|release)/[a-z0-9-]+(/[a-z0-9-]+)*$` (allows `release/hotfix`) |
| `scripts/project/check_commit_message.py` | Non-imperative or empty commit subject |

### Tests

| Path | What it does |
|---|---|
| `tests/run_tests.py` | Table-driven runner. Auto-discovers `<check>__<scenario>__<pass\|fail>.sql/txt` fixtures and also runs an explicit `MANIFEST` for path-dependent cases. |
| `tests/fixtures/` | ~95 small fixtures covering the risky logic in every non-trivial check. |

Run with `python3 tests/run_tests.py`.
