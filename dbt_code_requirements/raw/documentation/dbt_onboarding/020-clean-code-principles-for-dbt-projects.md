| Previous chapter | Next chapter |
|:---|---:|
| [Developer workflow](010-developer-workflow.md) | [Staging layer](030-staging-layer.md) |

**Table of contents**

- [Key principles](#key-principles)
- [Styling guidelines](#styling-guidelines)
  - [General](#general)
  - [Models](#models)
  - [SQL](#sql)
  - [YML](#yml)
  - [Jinja](#jinja)
  - [Git](#git)
  - [Pull requests](#pull-requests)
- [Automate style with formatters and linters](#automate-style-with-formatters-and-linters)
- [Verifying dbt project best practices compliance](#verifying-dbt-project-best-practices-compliance)
  - [Handling exceptions in dbt\_project\_evaluator](#handling-exceptions-in-dbt_project_evaluator)

---

> **Write your code with one guiding question in mind: “Is this easy to understand for someone who is neither technical nor deeply familiar with the business?” Based on that, use descriptive model and CTE names and split complex, multi-step transformation logic between multiple intermediate models.**

# Key principles

- **Modularity & reusability:** Break complex logic into smaller, reusable models. Each model should have a clear, single responsibility.
- **Descriptive naming:** Use clear, business-friendly names for models and CTEs so that both technical and non-technical stakeholders can understand their purpose.
- **Readability:** Write code that is easy to follow, with comments where necessary. Avoid overly complex SQL in a single model - split logic across multiple models when needed.
- **Consistency:** Follow established styling guidelines and best practices for formatting, naming, and structure.
- **Documentation:** Add meaningful descriptions to models and sources to help others understand the data and logic.
- **Testing:** Implement tests for all models to ensure data quality and catch issues early.
- **Version control:** Commit changes frequently and use clear, descriptive commit messages.

# Styling guidelines

Style isn't just cosmetic - it’s foundational to a project's clarity and maintainability. Consistent, readable code helps you and others quickly grasp the logic, making debugging, extending, and collaborating easier. A style guide streamlines development by shifting focus from syntax to substance, improving team efficiency and making code reviews smoother and more productive.

Effective code style rests on clarity and consistency. Clear code is easy to read, review, and understand - especially during diffs and model changes. A shared style guide ensures everyone writes in a unified way, making models, macros, and tests feel cohesive and predictable.

## General

- Don't use Snowflake streams. We will use dbt Cloud orchestration capabilities and incremental materialization where appropriate.
- Don't build technical tables (_KEY_MAP, _STAGE, _TEMP). We will use hashed surrogate keys.
- Keep `sources.yml` and `models.yml` files up to date for every source and model.
- Document all sources, source tables, and models.
- Use trusted community packages and macros from [dbt Hub](https://hub.getdbt.com/) whenever they fit the use case.
- Reuse macros and documentation from our private `edp_utils` package whenever possible. You can find it [here](https://ecolabdev.visualstudio.com/EDP-DBT/_git/edp_utils).
- Use `dbt_utils.generate_surrogate_key` to create hashed surrogate keys.
- Use `dbt_utils.union_relations` when combining relations in marts models.
- In staging models, select all columns from the source and don't filter data with business logic.
- Apply filters in import CTEs rather than downstream CTEs, and limit them to the columns actually needed.
- Place renamed columns at the beginning of the `select` statement so they are easy to spot.
- Always add audit columns for models materialized as `table` or `incremental` using `edp_utils.add_audit_columns` macro.

## Models

- 👥 Models should be pluralized, for example, `customers`, `orders`, `products`.
- 🔑 Each model should have a primary key.
- Use underscores for naming dbt models; avoid dots.
    - ✅ `models_without_dots`
    - ❌ `models.with.dots`
- 🔑 Consistency is key! Use the same field names across models where possible. For example, a key to the `customers` table should be named `customer_key` rather than 'id'.
- ❌ Do not use abbreviations or aliases. Emphasize readability over brevity. For example, do not use `cust` for `customer` or `o` for `orders`.
- ❌ Avoid reserved words as column names.
- 🕰️ Timestamp columns should be named `<event>_at` (for example, `created_at`) and should be in UTC. If a different timezone is used, this should be indicated with a suffix (`created_at_pt`).
- 🔙 Events dates and times should be past tense — `created`, `updated`, or `deleted`.
- 💱 Price/revenue fields should be in decimal currency (`19.99` for $19.99; many app databases store prices as integers in cents). If a non-decimal currency is used, indicate this with a suffix (`price_in_cents`).
- 🐍 Schema, table and column names should be in `snake_case`.
- 🏦 Use names based on the business terminology, rather than the source terminology. For example, if the source database uses `user_id` but the business calls them `customer_cd`, use `customer_cd` in the model.
- 🔢 Versions of models should use the suffix `_v1`, `_v2`, etc. for consistency (`customers_v1` and `customers_v2`).
- 🗄️ Use a consistent ordering of data types and consider grouping and labeling columns by type. This will minimize join errors and make it easier to read the model, as well as help downstream consumers of the data understand the data types and scan models for the columns they need. You can use following order: ids/keys, strings, numerics, booleans, dates, and timestamps.

## SQL

- Use Jinja comments (`{# #}`) for comments that should not be included in the compiled SQL.
- ⏭️ Use trailing commas.
- 4️⃣ Indents should be four spaces.
- 📏 Lines of SQL should be no longer than 120 characters.
- ⬇️ Field names, keywords, and function names should all be lowercase.
- 🫧 The `as` keyword should be used explicitly when aliasing a field or table.
- 🔙 Fields should be stated before aggregates and window functions.
- 🤏🏻 Aggregations and filters should be executed as early as possible (on the smallest data set possible) before joining to another table to improve performance.
- 🔢 Ordering and grouping by a number (eg. group by 1, 2) is preferred over listing the column names. Note that if you are grouping by more than a few columns, it may be worth revisiting your model design.
- 👭🏻 Prefer `union all` to `union` unless you explicitly want to remove duplicates.
- 👭🏻 If joining two or more tables, always prefix your column names with the table name. If only selecting from one table, prefixes are not needed.
- 👭🏻 Be explicit about your join type (i.e. write `inner join` instead of `join`).
- 🥸 Avoid table aliases in join conditions (especially initialisms) — it's harder to understand what the table called "c" is as compared to "customers".
- ➡️ Always move left to right to make joins easy to reason about - `right joins` often indicate that you should change which table you select `from` and which one you `join` to.
- 🔝 All `{{ ref('...') }}` statements should be placed in CTEs at the top of the file.
- 📦 'Import' CTEs should be named after the table they are referencing.
- 🤏🏻 Limit the data scanned by CTEs as much as possible. Where possible, only select the columns you're actually using and use `where` clauses to filter out unneeded data.
- ☝🏻 Where performance permits, CTEs should perform a single, logical unit of work.
- 📖 CTE names should be as verbose as needed to convey what they do e.g. `events_joined_to_users` instead of `user_events` (this could be a good model name, but does not describe a specific function or transformation).
- 🌉 CTEs that are duplicated across models should be pulled out into their own intermediate models. Look out for chunks of repeated logic that should be refactored into their own model.
- 🔚 The last line of a model should be a `select *` from your final output CTE. This makes it easy to materialize and audit the output from different steps in the model as you're developing it. You just change the CTE referenced in the `select` statement to see the output from that step.
- 📝 Model-specific attributes (like sort/dist keys) should be specified in the model.
- 📂 If a particular configuration applies to all models in a directory, it should be specified in the `dbt_project.yml` file.
- 👓 Format in-model configurations clearly and consistently to ensure maximum readability.

## YML

- 2️⃣ Indents should be two spaces.
- ➡️ List items should be indented.
- 🔠 List items with a single entry can be a string. For example, `'select': 'other_user'`, but it's best practice to provide the argument as an explicit list. For example, `'select': ['other_user']`.
- 🆕 Use a new line to separate list items that are dictionaries where appropriate.
- 📏 Lines of YAML should be no longer than 120 characters.

## Jinja

- 🫧 When using Jinja delimiters, use spaces on the inside of your delimiter, like `{{ this }}` instead of `{{this}}`
- 🆕 Use newlines to visually indicate logical blocks of Jinja.
- 4️⃣ Indent 4 spaces into a Jinja block to indicate visually that the code inside is wrapped by that block.
- ❌ Don't worry (too much) about Jinja whitespace control, focus on your project code being readable. The time you save by not worrying about whitespace control will far outweigh the time you spend in your compiled code where it might not be perfect.

## Git

- Git branches should be named like `feature/name-of-feature`, `fix/name-of-fix`, `refactor/name-of-refactor`.
- Commits should have a message in the imperative sense – a good way to frame this tense is to finish the sentence "this commit will ...". For example `Add staging models`, `Fix typo in sessions model description`, `Update schema to v2 schema syntax`, `Upgrade packages to newest versions`.
- Commits should happen early and often! As soon as a piece of your code works, commit it! This means that if (/when), down the line, you introduce bad code, you can easily take your code back to the state it was in when it worked.

## Pull requests

- Pull requests should tackle a functional grouping of work. While it may be tempting to (for example) build staging models _and_ add maintenance jobs in a single PR, these should be separate pieces of work.
- Include a body that explains the context of the changes to the code, as well as what the code does. Useful things to include in a PR are links to dbt docs that explain any new piece of functionality you have introduced, a screenshot of the DAG for the new models you have built, links to any related PRs (for example, if your BI tool will need to be updated to reflect the changes in your models), explanation of any breaking changes, any special instructions to merge this code, e.g. whether a full-refresh needs to be run, or any renamed models should be dropped.

# Automate style with formatters and linters

We all make mistakes and have different coding preferences - formatters and linters help bridge that gap. They automate style enforcement, ensuring consistent, clean output while letting developers write comfortably. This not only reduces manual effort but also keeps your project aligned with your style guide effortlessly.

![lint and fix sql file](assets/screenshots/lint_and_fix_file.png)

# Verifying dbt project best practices compliance

To ensure your dbt project adheres to best practices, review the official list of rules on the [dbt Project Evaluator rules page](https://dbt-labs.github.io/dbt-project-evaluator/main/rules/).

You can automatically check your project using the `dbt_project_evaluator` package. Make sure you have the latest version specified in your `packages.yml` and installed via `dbt deps`.

1. Run the evaluator to check for any rule violations. Warnings will be displayed if issues are found:

   *Note: The package creates objects in your Snowflake developer schema as part of its checks.*

    ```
    dbt build --select package:dbt_project_evaluator dbt_project_evaluator_exceptions
    ```

2. Review the warnings in your build logs.
3. Identify which rule or table triggered the warning (e.g., `fct_multiple_sources_joined`).
4. For more details, query the affected objects:

    ```sql
    select * from {{ ref('fct_multiple_sources_joined', package='dbt_project_evaluator') }}
    ```

5. Fix the identified issues.

## Handling exceptions in dbt_project_evaluator

In rare cases, you may need to request an exception to a rule enforced by `dbt_project_evaluator`. All exceptions require approval before implementation by contacting [Ryan Knudson](mailto:ryan.knudson@ecolab.com) or [Tomasz Kaczmarek](mailto:tomasz.kaczmarek@ecolab.com) (this process will change in the near future).

To add an exception, update the `dbt_project_evaluator_exceptions.csv` seed file accordingly.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Developer workflow](010-developer-workflow.md) | [Staging layer](030-staging-layer.md) |
