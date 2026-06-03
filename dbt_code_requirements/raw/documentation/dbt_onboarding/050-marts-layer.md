| Previous chapter | Next chapter |
|:---|---:|
| [Intermediate layer](040-intermediate-layer.md) | [Materialization](060-materialization.md) |

---

**Table of contents**

- [Projects with or without semantic layer](#projects-with-or-without-semantic-layer)
- [Files and folders](#files-and-folders)
- [Models](#models)
  - [Presentation / reporting layer with case-sensitive column names](#presentation-%2F-reporting-layer-with-case-sensitive-column-names)
- [Other considerations](#other-considerations)

---

This layer brings everything together, organizing staging and intermediate models into meaningful marts that represent distinct entities or concepts at a specific grain — such as orders, customers, or events. Each mart is designed to reflect a unique instance of its core concept. Unlike traditional star schemas, modern data warehousing favors denormalization, allowing relevant data from other concepts to be included directly. This approach improves efficiency by reducing the need for repeated joins. This layer is built with end-user exposure in mind.

## Projects with or without semantic layer

Structural guidance depends on whether the Semantic Layer is used. Without it, a **denormalized** approach is recommended, following typical dbt practices. With the Semantic Layer, a more **normalized** structure is preferred to give MetricFlow greater flexibility. This guide will focus on the scenario without Semantic Layer.

## Files and folders

Example structure of `marts` folder for `product_sales` master data:

```text
models/marts
├── _marts__models.yml
└── dim_product_sales.sql
```

- ✅ **Group by department or area of concern**. If you have fewer than ten marts, subfolders may not be necessary, so avoid over-structuring too early. As your project grows, consider organizing marts by meaningful business domains like marketing or finance. At this stage, the focus shifts from source-conformed data to grouping by relevant business concepts.
- ✅ **Name by entity**. Use clear, descriptive names based on the core concept of the mart, such as customers or orders. Avoid including time dimensions in pure marts that don’t contain time-based rollups — these are better handled through metrics. Prefix your models appropriately with `fct_` or `dim_`.
- ❌ **Build the same concept differently for different teams**. Naming marts like `finance_orders` or `marketing_orders` is typically discouraged, as it can blur the distinction between core concepts and departmental views. Exceptions exist — for example, finance may require a mart tailored for regulatory reporting. In such cases, use distinct names that reflect the concept itself, like `tax_revenue` and `revenue`, rather than department-specific labels.

## Models

We will take a look at best practices for models within the marts directory, using our product sales model as an example. Note that the CTEs each represent a single transformation step, following the principle of modularity.

In this particular case, audit columns are required because this models physically stores data in Snowflake. To ensure consistency, we use a macro at the end of the model that adds standard audit fields. These audit fields are mandatory for all models that persist data physically (e.g. models materialized as `table` or `incremental`). Here, we leverage the `add_audit_columns` macro from our own `edp_utils` private package.

```sql
-- models/marts/dim_product_sales.sql

with

-- transformations
product_sales_attributes_from_all_source_systems as (

    {{
        dbt_utils.union_relations(
            relations=[
                ref('int_product_sales__ebs_dimension_ready'),
                ref('int_product_sales__nsap_dimension_ready')
            ],
            source_column_name=None
        )
    }}
),

product_sales_dimension_with_key as (

    select
        *,
        {{
            dbt_utils.generate_surrogate_key(
                [
                    'source_sys_cd',
                    'sales_org_cd',
                    'dist_channel_cd',
                    'product_cd'
                ]
            )
        }} as product_sales_key

    from product_sales_attributes_from_all_source_systems

),

product_sales_dimension_with_audit_fields as (

    select
        *,
        {{ edp_utils.add_audit_columns() }}

    from product_sales_dimension_with_key

)

-- final select
select * from product_sales_dimension_with_audit_fields
```

- ✅ **Materialized as tables or incremental models**. At the marts layer, we begin materializing not just logic but data itself, improving performance for end users and reducing compute costs. A good rule of thumb is to start with views for freshness and minimal storage, switch to tables when queries become slow, and use incremental models only when builds become too heavy. Focus on simplicity first, and introduce complexity only when needed. While incremental models are powerful, applying them too broadly can create unnecessary challenges.
- ✅ **Wide and denormalized**. In the modern data stack, storage is inexpensive while compute is costly and should be prioritized accordingly. This shift favors wide, denormalized marts that include all relevant data about a concept, reducing the need for repeated joins and improving performance.
- ❌ **Too many joins in one mart**. When building marts, avoid combining too many concepts in a single model. The threshold depends on both the number of joins and the complexity of the logic. If the mart becomes hard to read or maintain, consider breaking it into intermediate models. Modularizing complex joins improves clarity and makes the transformation chain easier to follow.
- ✅ **Build on separate marts thoughtfully**. While we aim to maintain a narrowing DAG up to the marts layer, some flexibility is expected here. Reusing previously built marts - such as aggregating order data into a customer mart - is often more efficient than recomputing similar logic. This saves compute and storage, but requires careful planning to avoid circular dependencies or unnecessary complexity. The right approach depends on your DAG, models, and goals.

> **Marts are entity-grained**. Marts should contain all relevant data about a specific entity at its core grain. While it's fine to include related concepts - like user data in an orders mart - the grain must remain focused, such as individual orders. If you begin aggregating across entities and time, like `user_orders_per_day`, you're moving into the territory of metrics rather than marts.

### Presentation / reporting layer with case-sensitive column names

If you must use case-sensitive column names (`camelCase`) and have no alternative, first review this FAQ article:  
[Why should you not use quoted identifiers and camelCase for column names when creating models (database objects)?](999-faq.md#why-should-you-not-use-quoted-identifiers-and-camelcase-for-column-names-when-creating-models-(database-objects)%3F)

If you still decide to use case-sensitive column names — typically for reporting tools such as Power BI — follow this best practice:

- Apply case-sensitive naming **only in the final transformation step**
- Create a dedicated model on top of your mart layer (`dim_` or `fct_`)
- Prefix this model with `rpt_`
- Materialize it as a **view**

This approach ensures consistency and maintainability in your core models while meeting reporting requirements.

## Other considerations

**Troubleshoot via tables**. While it's ideal to stack views and ephemeral models up to the marts layer, this can complicate development. Errors in later models may actually originate from earlier dependencies. To troubleshoot, it can help to temporarily materialize parts of the model chain as tables, allowing the warehouse to surface errors at their true source.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Intermediate layer](040-intermediate-layer.md) | [Materialization](060-materialization.md) |
