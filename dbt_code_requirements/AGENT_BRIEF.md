# Migration agent brief

> **Purpose:** Short upfront context for an LLM agent migrating legacy Snowflake code into dbt models. Covers only the design-shaping decisions made *before typing SQL* (the ones that can't be patched in after).
>
> Full human-maintained requirement catalogue: `REQUIREMENTS.md`, which contains requirements not directly applying to the LLM agent.

---

## Folder structure overview

```
dbt_project.yml
profiles.yml                               # profile named `default` with default `target:` (datafold requirement)
models/
├── staging/
│   └── <source>/                          # ebs/, nsap/, manual/, …
│       ├── stg_<source>__<entity>.sql
│       ├── base/                          # only when joins/unions needed pre-staging
│       │   └── base_<source>__<entity>.sql
│       ├── _<source>__models.yml
│       ├── _<source>__sources.yml
│       └── _<source>__docs.md
├── intermediate/
│   └── <target>/                          # product_sales/, …
│       ├── int_<target>__<descriptive>.sql
│       └── _int_<target>__models.yml
└── marts/                                 # flat — no subfolders
    ├── dim_<name>.sql
    ├── fct_<name>.sql
    └── _marts__models.yml

_migration/                                # translation-authored reconciliation; see §10 + REQUIREMENTS §"Migration folder"
├── legacy/<name>.sql
├── diff_report.csv
├── reconciliation_report.md
├── legacy_to_dbt_mapping.csv
└── README.md
```

`<source>` in a filename **must** match the parent directory name. `<target>` in an intermediate filename **must** match its parent grouping folder.

## 1. Pick the layer first

| Layer | Purpose & when to use | Filename pattern |
|---|---|---|
| **Staging** | Standardize one source table for downstream trust — rename, cast, drop invalid rows. Use 1:1 with a source. | `stg_<source>__<entity>.sql` |
| **Intermediate** | One logical transformation step toward a single dim/fact. Use to break a complex mart into reviewable pieces. | `int_<target>__<descriptive>.sql` |
| **Marts** | Business-facing dim/fact, queried by BI. Compose staging/intermediate via package macros. | `dim_<name>.sql` or `fct_<name>.sql` |
| **Audit** | Row-level diff baseline for one mart: a specialised view of the legacy `base_model.<legacy_table>` filtered to in-scope rows (inner-join to current sources, drops Late Arriving Data). Compiled on demand, not on every `dbt run`. | `<legacy_table>.sql` (matches the legacy `base_model` table name, e.g. `product_sales_dim_g.sql`) |
| **Reporting** (rare) | A presentation view *on top of* a `dim_`/`fct_` mart, used **only** when case-sensitive (camelCase) column names are unavoidable (e.g. Power BI). Apply the camelCase naming only in this final step. Materialize as a `view`. | `rpt_<name>.sql` |

You almost never produce a snapshot or reporting model during a migration; defaults exist for them (see §11 for snapshots) but the migration output is staging → intermediate → marts (+ audit).

A staging model that can't stay 1:1 (e.g. needs to union sibling regional tables to form a clean concept) composes from `base_<source>__<entity>.sql` files in a `base/` subdir — see §4.

## 2. Hard prohibitions in the **target** dbt project

These apply to the dbt SQL + YAML you produce. (`_migration/legacy/` holds verbatim legacy SQL for traceability — §2 patterns there are expected and the lint suite skips that path; the directory's structural rules live in §10.)

- **`ib_*` (integration-base) tables** — never as `{{ source(...) }}`, model filename, or `config(alias=...)`. Pivot to a non-`ib_` upstream (typically the `ia_*` source one level up); surface to a human if none exists.
- **`*_STM` / `*_STAGE` / `*_TEMP` / `*_KEY_MAP` tables** — never source or target. Replace `_KEY_MAP` patterns with `dbt_utils.generate_surrogate_key`. For `IA_*_STM` (Snowflake streams over an `IA_*` base table), the dbt project reads the **underlying base `IA_*` table** as a normal source: strip the `_STM` suffix and use that name. CDC semantics are dropped by design — full read each run.
- **Snowflake streams** (`create stream`, `stream on`, `system$stream_*`) — replace with dbt's `incremental` materialization.
- **Legacy `*_DIM_G` / `*_FACT_G` suffixes** — rename to `dim_<name>` / `fct_<name>`.

## 3. `source()` and `ref()` discipline

- `{{ source('<src>', '<table>') }}` is allowed **only** in `models/staging/**`.
- A staging model has **either** exactly one `source()` and no `ref()`, **or** only `ref('base_...')` calls — never both.
- Base models use `source()` only, never `ref()`.
- A dim/fact reads from staging/intermediate, **not** from another dim/fact. (One exception: a simple description lookup from a staging model.)
- All `{{ ref() }}` / `{{ source() }}` calls live in import CTEs at the top of the file.
- **Exception:** dbt **snapshots** build directly on `source()` by design (§11) — the staging-only rule does not apply to files under `snapshots/`.

## 4. Layer-specific structural rules

**Staging** — 1:1 with one source: no joins, no aggregations (`group by`, `sum/count/avg/min/max`, `having`). Renaming, casting, filtering invalid rows are fine. If you genuinely need to join or union sibling source tables to keep the staging concept clean (e.g. symmetric regional tables), do it in `base_<source>__<entity>.sql` files under a `base/` subdir — base models take `source()` only (no `ref()`), allow unions but no joins, and the staging model above them references the bases via `ref()`.

**Intermediate** — handles one logical step. Lives under a `<target>/` subfolder (no flat files at `models/intermediate/`).

**Marts** — must compose via package macros, not raw SQL:
- Surrogate keys: `{{ dbt_utils.generate_surrogate_key([...]) }}` (never hand-rolled `md5`/`sha2`).
- Unions: `{{ dbt_utils.union_relations(relations=[ref(...), ...]) }}` (never manual `union all` of refs).
- Audit columns: `{{ edp_utils.add_audit_columns() }}` on every marts model.

**Audit** — one file per mart that has legacy lineage. Inner-join the legacy `base_model.<legacy_table>` to the in-scope `{{ source() }}` tables and return the legacy table's columns; no business logic, no aggregations. The join filters out Late Arriving Data so the row-level diff doesn't surface LAD-only rows as translation bugs. Disabled at the project level (`audit: +enabled: false` in `dbt_project.yml`) and excluded from `dbt_project_evaluator` (`vars.exclude_paths_from_project`); these come stamped on a fresh bundle.

## 5. Materialization per layer

| Layer | Materialization |
|---|---|
| Staging (incl. base) | `view` |
| Intermediate | `ephemeral` — except the last model in the chain, which is `view` |
| Marts | `table`, or `incremental` when needed for performance |
| Audit | `view` (default — but disabled at the project level, so compiles only when explicitly selected) |
| Reporting (`rpt_`) | `view` |

Layer defaults live in `dbt_project.yml` (`+materialized` cascades per folder; override per-model). The intermediate chain-tail override is per-model: `{{ config(materialized='view') }}`.

**If you do build an `incremental` mart**, it needs three things: `config(materialized='incremental', unique_key='<pk>')`; the cutoff filter wrapped in `{% if is_incremental() %}`; and the cutoff itself `where <ts> > (select max(<ts>) from {{ this }})`. For late-arriving rows, subtract a small lookback window from `max(<ts>)`. Realign drift with `dbt build --full-refresh -s <model>`. Reach for `ephemeral` only for light, early-DAG transforms used in one or two downstream models and never queried directly.

## 6. Standard model body shape

```sql
-- models/<layer>/.../<model>.sql

{{ config(materialized='<layer-appropriate>') }}

with
  -- imports (only refs/sources) — list columns explicitly, no `select *`
  source as (
      select
          source_col_1,
          source_col_2,
          ...
      from {{ source('<src>', '<table>') }}
  ),

  -- transformations (rename / cast / categorize / etc.)
  renamed as (
      select
          source_col_1 as business_col_1,
          source_col_2 as business_col_2,
          ...
      from source
  )

-- final select
select * from renamed
```

- **Import CTEs**: list every column you want to bring through. `select *` is forbidden in any CTE that pulls from `source()` or `ref()`. Name the import CTE after the source table or referenced model (e.g. `ia_plant_attributes_ebs as (select … from {{ source('ebs', 'ia_plant_attributes_ebs') }})`).
- **First line** is a `-- models/<path>` comment matching the file's repo-relative path, then a blank line (then the `{{ config() }}` block, if the model overrides its layer default per §5).
- **Section markers** `-- imports`, `-- transformations`, `-- final select` precede their blocks, in that order. `-- imports` may be dropped when the first CTE is already a transformation (e.g. a `dbt_utils.union_relations`); `-- transformations` and `-- final select` are always present.
- **Last line** is always `-- final select` followed by `select * from <final_cte_name>` (lowercase, snake_case, no `select * from {{ ref(...) }}`). Don't add a pass-through `final as (select * from <cte>)` CTE — end on the last real transformation CTE (e.g. `renamed`).
- **Transformation-CTE naming** — for **intermediate and marts** models, every CTE that is *not* an import must be named for the **state of the data after the transformation**, not for the action performed.

  ✅ good (state-describing noun phrases):
  - `ebs_attributes_with_derived_groups`
  - `ebs_attributes_enriched_with_descriptions`
  - `product_sales_attributes_from_all_source_systems`
  - `product_sales_dimension_with_key`
  - `product_sales_dimension_with_audit_fields`

  ❌ bad (action verbs / positional placeholders that hide intent):
  - `joined`, `unioned`, `feeder`, `feeders`, `keyed`, `transformed`, `final` (when used in an intermediate or mart model — `final` is OK as the last CTE of a staging model only)

  The staging template's `source` / `renamed` / `final` triplet is the one allowed exception, because staging is 1:1 with a source and the actions describe themselves. Anywhere else, write the CTE name so a reviewer reading only the names can summarise the model's logic.

## 7. YAML companions

Create the companion YAML files shown in the folder tree above (staging needs three: `_<source>__models.yml`, `_<source>__sources.yml`, `_<source>__docs.md`; intermediate and marts need one `_..._models.yml`).

In every YAML entry, for **each** model/source-table:
- ≥ 1 column with a `unique` test (or table-level `dbt_utils.unique_combination_of_columns`)
- ≥ 1 column with a `not_null` test
- `data_type` on every column
- Source tables additionally need `freshness: {warn_after: {count: 25, period: hour}}` (table-level or inherited from source)
- Column-level descriptions: **leave blank**

## 8. Style essentials (sqlfluff will catch the rest)

Lowercase keywords/identifiers/functions/literals/types. 4-space indent. Lines ≤ 120 chars. Trailing commas. Explicit `as` for aliases. Explicit `inner join` (not bare `join`). `union all` not `union`. Spaces inside Jinja: `{{ this }}` not `{{this}}`. Snake_case identifiers. sqlfluff reports each violation with a line number.

**Join & import hygiene (reviewer/AI checks — sqlfluff won't catch these):**
- Every join has an `on` / `using` clause. A bare `join` / comma-join with no condition is an accidental `cross join` (cartesian product) — never do this; don't write an explicit `cross join` either.
- Don't import a `ref()`/`source()` you don't use, and don't join a table you never reference. Drop it.
- In intermediate/marts import CTEs, select only the columns used downstream, and filter early (before joins) to cut scanned volume.
- Column renames belong in staging (the 1:1 layer) — don't rename in intermediate/marts.

## 9. Git hygiene

- Branch: `feature/<name>` or `fix/<name>` or `refactor/<name>` (lowercase, kebab-case).
- Commit subject: imperative mood, "Add X" / "Fix Y" / "Migrate Z".

## 10. Migration folder

The translation goal also authors `_migration/` — a per-bundle reconciliation directory the ADO repo ships with the dbt project. Five artifacts must exist (structure enforced by `check_migration_folder_structure.py`):

- `legacy/<name>.sql` — verbatim copies of the legacy SQL files this bundle translates.
- `diff_report.csv` — one row per mart with diff URL + status.
- `reconciliation_report.md` — fixed-template summary + per-mart results + deltas + sign-off.
- `legacy_to_dbt_mapping.csv` — many-to-many mapping between legacy SQL files and translated dbt models.
- `README.md` — must mention each artifact by name.

Each per-mart developer ticket additionally attaches a Thunderbolt-level `MigrationArtifact` carrying the per-mart diff result and the agent's interpretation. Fill the fields in the order REQUIREMENTS lists them (`validation[]` → `match_notes` → `matches_source` → `confidence`): raw evidence first, analysis next, then the matches_source decision, with `confidence` as the final overall verdict — so each field can condition on the ones already written, not justify them after the fact. The lead's finalize ticket aggregates these artifacts into `diff_report.csv`. `MigrationArtifact` field semantics — including the **per-column-completeness gate** and the **`confidence` calibration** required before calling `attach_migration_artifact` — live in REQUIREMENTS §"Migration folder" → "Artifact content schemas" → "Per-mart `MigrationArtifact`".

Content schemas (columns, sections, mapping cardinality) for the on-disk `_migration/` artifacts live in REQUIREMENTS §"Migration folder" → "Artifact content schemas". The structure check enforces existence; content drift is reviewer-visible.

## 11. Snapshots (SCD type-2)

You normally won't author snapshots during a migration, but if you must capture row history (Slowly Changing Dimension type-2):

- **Build on `source()`, not a model.** Snapshots capture raw change events close to the origin (transformations can hide changes or cause churn). If cleaning is needed first, do it in an **ephemeral** model and snapshot that. Snapshotting a real model is an exception — document why it's stable and churn-free.
- **Strategy:** prefer `timestamp` (needs a reliable `updated_at`/`last_modified_ts` that changes whenever tracked attrs change). Use `check` only when there's no reliable timestamp, with a **minimal** `check_cols` (never volatile cols like ingestion timestamps / load IDs).
- **`unique_key` must be truly unique** in the snapshotted relation — add `unique` + `not_null` tests on that key at the **source** level, before snapshotting.
- **Dedicated schema:** all snapshots materialize into a schema named `snapshots`.
- **Definition:** a YAML config file `<entity>_snapshot.yml` with the snapshot named `<entity>_snapshot` (e.g. `customer_snapshot.yml`) — never a legacy `.sql`. The query is deterministic: no joins, no volatile columns.
- Document grain, strategy reasoning, and change frequency; align the source-sync, snapshot-run, and business-change cadences with the data owners.

(`source()` in a snapshot is expected — the staging-only `source()` rule exempts `snapshots/`.)

---

Two GitHub Actions workflows run on every PR (draft or not) and must both be green before merging: `Precommit checks` (`make check` — pre-commit / sqlfluff / yamllint) and `dbt project evaluator` (`make check-dpe` — DPE DAG-shape audit). Semantics are documented in `HUMAN_REVIEW.md`.
