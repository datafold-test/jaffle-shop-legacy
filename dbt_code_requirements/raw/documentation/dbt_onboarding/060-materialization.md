| Previous chapter | Next chapter |
|:---|---:|
| [Marts layer](050-marts-layer.md) | [Semantic layer](070-semantic-layer.md) |

---

# Materialization

**Table of contents**

- [Guiding principle](#guiding-principle)
- [Views](#views)
- [Tables](#tables)
- [Incremental models](#incremental-models)
- [Ephemeral materialization](#ephemeral-materialization)
    - [Pros](#pros)
    - [Cons](#cons)
    - [Advice - Use the ephemeral materialization for](#advice---use-the-ephemeral-materialization-for)
- [Configuring materialization](#configuring-materialization)
- [In-depth with incremental models](#in-depth-with-incremental-models)
    - [Writing incremental logic](#writing-incremental-logic)
    - [Configuring incremental models](#configuring-incremental-models)
    - [Incremental conditions](#incremental-conditions)
    - [Late arriving facts](#late-arriving-facts)
    - [Long-term considerations](#long-term-considerations)
- [Best practices](#best-practices)
    - [Project-level configuration](#project-level-configuration)
    - [Staging views](#staging-views)
    - [Table and incremental marts](#table-and-incremental-marts)

---

When you run `dbt build`, it doesn’t magically create data row by row, but it does orchestrate building objects in your warehouse. This guide explains what those objects are, why they matter, and how dbt decides what to build using materializations - configurations that define how objects are constructed. By the end, you’ll know how to use the three core materializations that handle most analytics engineering needs.

> **Materializations abstract away DDL and DML**. Unlike raw SQL or Python transformations that require step-by-step instructions, dbt uses materializations to make the process declarative - you define the desired outcome, and dbt determines how to build it based on your warehouse’s specifics.

## Guiding principle

The key principle is to start simple and scale only when needed:
1. Begin with a `view`.
2. Switch to a `table` if queries become slow.
3. Use `incremental` builds when tables take too long to process.

## Views

- ✅ **The default materialization in dbt**. Everything is by default built as a view.
- 👩‍💻 **Store only the SQL logic of the transformation in the warehouse, not the data**. As such, they make a great default. They build almost instantly and cost almost nothing to build.
- ⏱️ Always reflect the **most up-to-date** version of the input data, as they’re run freshly every time they’re queried.
- 👎 **Have to be processed every time they’re queried, so slower to return results than a table of the same data**. That also means they can cost more over time, especially if they contain intensive transformations and are queried often.

## Tables

- 🏗️ **Tables store the data itself** as opposed to views which store the query logic. This approach consolidates all transformation work into one run. A view stores only the query, so every preview requires re-execution, while a table stores the actual data on disk.
- 🏎️ Querying lets us **access that transformed data directly**, so we get better performance. Tables feel faster and more responsive compared to views of the same logic.
- 💸 **Improves compute costs**. Compute is far costlier than storage, so while tables consume more space, they’re usually cheaper overall since you only pay for compute during table builds, not every query.
- 🔍 **Ideal for models that get queried regularly**, due to the combination of these qualities.
- 👎 **Limited to the source data that was available when we did our most recent run**. Running a model as a table “freezes” data at the time of the build, so updates only appear after the next scheduled run.

## Incremental models

- 🧱 **Incremental** models build a **table** in pieces **over time**, only adding and updating new or changed records.
- 🏎️  **Builds more quickly** than a regular table of the same logic.
- 🐢 **Initial runs are slow**. Typically we use incremental models on very large datasets, so building the initial table on the full dataset is time consuming and equivalent to the table materialization.
- 👎 **Add complexity**. Incremental models require deeper consideration of layering and timing.
- 👎 Can drift from source data over time. As we’re not processing all of the source data when we run an incremental model, extra effort is required to capture changes to historical data.

## Ephemeral materialization

dbt also offers an ephemeral materialization for specific cases with trade-offs, but the above three core types cover nearly all modeling needs.

Ephemeral models aren’t built in the database; instead, dbt injects their code into dependent models as CTEs. You can set the CTE identifier with a model alias, but dbt always prefixes it with `__dbt__cte__`.

### Pros
- You can still write reusable logic
- Ephemeral models can help keep your data warehouse clean by reducing clutter (also consider splitting your models across multiple schemas by using custom schemas).

### Cons
- You cannot select directly from this model.
- Operations (for example, macros called using `dbt run-operation` cannot `ref()` ephemeral nodes)
- Overuse of ephemeral materialization can also make queries harder to debug.
- Ephemeral materialization doesn't support model contracts.

### Advice - Use the ephemeral materialization for
- very light-weight transformations that are early on in your DAG
- are only used in one or two downstream models, and
- do not need to be queried directly

## Configuring materialization

Choosing a materialization is as simple as setting a config in dbt. You can define it for individual models with a **Jinja** `config` **block** or apply it to folders. While the underlying execution depends on your adapter (Snowflake, BigQuery, Databricks etc.), dbt keeps the process declarative - you specify the desired outcome, not the steps.

```sql
{{
    config(
        materialized = 'view' -- or 'table'
    )
}}

select ...
```

## In-depth with incremental models

Incremental models create tables in pieces, applying transformations only to new or updated rows. This approach is ideal for large datasets or compute-heavy transformations, as it avoids reprocessing the entire dataset and significantly improves efficiency.

3️⃣ We need 3 key things in order to accomplish the above:
1. a filter to select just the new or updated records
2. a conditional block that wraps our filter and only applies it when we want it
3. configuration that tells dbt we want to build incrementally and helps apply the conditional filter when needed

### Writing incremental logic

To build an incremental model that processes only new or updated data, you need some timestamp field like for example **updated_at** for each record and the most recent timestamp from the previous run to use as a cutoff. We’ll call the model we’re working in `this`, for ‘this model we’re working in’.

```sql
select * from orders

where
  updated_at > (select max(updated_at) from {{ this }})
```

This logic lets us process only new records since the last run, and dbt makes it easy with the `{{ this }}` keyword, which allows us to implement `this` directly in our models.

### Configuring incremental models

To configure incremental models, dbt must append new rows instead of replacing the table, handle updates correctly, and allow a full rebuild when needed, such as in a new environment or initial run.

```sql
{{
    config(
        materialized = 'incremental',
        unique_key = 'order_id'
    )
}}

select ...
```

Incremental models use the `materialized = 'incremental'` config and a `unique_key` to update existing rows instead of duplicating them, expanding support from immutable (data where rows only ever get added, never updated) to mutable data (where rows might change over time). Full rebuilds are still possible when needed - incremental logic should be wrapped in conditional Jinja `{% if %}` statements to apply only when appropriate.

### Incremental conditions

Use an **if statement** to apply the cutoff filter **only when certain conditions are met**:
- the model is incremental
- an existing table is present
- and `--full-refresh` flag wasn’t used

dbt simplifies this with the `is_incremental` macro, which checks all these conditions and applies the logic only when appropriate.

```sql
{{
    config(
        materialized='incremental',
        unique_key='order_id'
    )
}}

select * from orders

{% if is_incremental() %}

where
  updated_at > (select max(updated_at) from {{ this }})

{% endif %}
```

> **Optimizing your incremental model**. For more complex incremental models that make use of Common Table Expressions (CTEs), you should consider the impact of the position of the `is_incremental()` macro on query performance. In some warehouses, filtering your records early can vastly improve the run time of your query!

### Late arriving facts

Late-arriving data can cause incremental models to miss records because the cutoff timestamp excludes them. To address this, add a lookback window by subtracting a few days from the `max(updated_at)` value, ensuring late data is included. With a `unique_key` defined, dbt updates existing rows instead of duplicating them, keeping models aligned with source data while processing slightly more data.

### Long-term considerations

Incremental models trade simplicity for complexity and risk drifting from source data due to late-arriving facts. A lookback window can reduce this drift, but it can’t eliminate it - records arriving beyond the window will still be missed. To fully realign with source data, run a full refresh (such as `dbt build --full-refresh -s orders`), which rebuilds the entire table. For manageable datasets, a common best practice is scheduling full refreshes during low-activity periods, such as weekly or monthly on weekends.

## Best practices

Views always return the freshest data, making them ideal for building blocks or small datasets needing near real-time access. Tables, on the other hand, store transformed data for fast queries, making them best for dashboards and heavy transformations. Incremental models serve the same purpose as tables but allow efficient processing of large datasets by updating only new or changed data.

### Project-level configuration

To keep configurations DRY (Do not Repeat Yourself), set materializations at the folder level in `dbt_project.yml` under the `models:` section, and override them in individual models as needed. These configs cascade through subdirectories, with more specific scopes taking precedence. Use a `+` before the config name (e.g., `+materialized`) to apply it to a folder and its nested folders.

```yaml
models:
  staging:
    +materialized: view
  marts:
    +materialized: table
```

### Staging views

Staging models serve as building blocks for later transformations and aren’t typically accessed by end users. They must stay in sync with source data, making views the ideal materialization. Since views are dbt’s default, no extra configuration is required, though explicitly specifying it in `dbt_project.yml` is recommended for clarity.

### Table and incremental marts

Marts are heavily queried by end users and need fast performance, unlike views, which only store logic and can lead to slow queries. Since marts can tolerate slightly stale data (hourly or daily), tables are ideal because they store actual data in the warehouse. The main decision is whether to build the entire table at once or incrementally in chunks.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Marts layer](050-marts-layer.md) | [Semantic layer](070-semantic-layer.md) |
