| Previous chapter | Next chapter |
|:---|---:|
| [Staging layer](030-staging-layer.md) | [Marts layer](050-marts-layer.md) |

---

# Intermediate layer

**Table of contents**

- [Files and folders](#files-and-folders)
    - [Folders](#folders)
    - [Files names](#files-names)
- [Models](#models)

---

The intermediate layer focuses on combining foundational elements (stage models) into more complex, purpose-driven structures, acting as a bridge between basic components and fully formed data products. It’s where transformation steps shape raw data into meaningful, interconnected forms.

Intermediate models are not always required. If your transformation logic is straightforward—without multiple steps or complex operations—you can move data directly from the staging layer to the marts layer.

Reserve the intermediate layer for breaking down complex or hard-to-follow logic into focused, single-purpose models. Ideally, each intermediate model should handle just one transformation step. This approach makes the data flow easier to follow and more accessible, even for non-technical stakeholders.

## Files and folders

Example structure of `intermediate` folder for `product_sales` master data:

```text
models/intermediate/product_sales
├── _int_product_sales__models.yml
├── int_product_sales__ebs_attributes_joined.sql
├── int_product_sales__ebs_attributes_with_texts.sql
├── int_product_sales__ebs_final_structure.sql
├── int_product_sales__ebs_new_derived_fields.sql
├── int_product_sales__nsap_attributes_with_texts.sql
└── int_product_sales__nsap_final_structure.sql
```

### Folders

- ✅ **Subdirectories based on business groupings**. Organize models into subdirectories by business domain. Like the staging layer, each group has its own intermediate folder, but here the structure reflects business concerns rather than source systems. Folders are not always required.

### Files names

- ✅ **int_[entity]s_[verb]s.sql** - use naming for intermediate models, focusing on descriptive verbs (e.g., pivoted, aggregated, joined). This layer emphasizes clarity and business meaning over strict naming rules. Double underscores are dropped unless working at the source system level. Long, clear names help others quickly understand model purpose—even without SQL knowledge.

## Models

When building data models, it's helpful to keep each one focused on a single, clear purpose - such as reshaping data or changing its grain. Using descriptive names for models and internal components like CTEs makes the logic easier to understand, even for those without technical expertise. Clear labeling within transformations helps tell the story of the data, much like how a well-structured DAG shows the bigger picture. Applying DRY (Do not Repeat Yourself) principles, such as using Jinja to reduce repetition, can improve maintainability, though clarity should always come first. As models become more complex beyond the staging layer, maintaining readability and structure becomes even more important to ensure the transformations remain transparent and easy to follow.

- ❌ **Exposed to end users**. Intermediate models shouldn’t be exposed to end users or included in production schemas. Since they aren’t meant for direct consumption - like dashboards or applications - it’s best to keep them separate to maintain clear data governance and avoid confusion during data discovery.
- ✅ **Materialized ephemerally**. Intermediate models are often best materialized as ephemeral to keep your warehouse clean and configuration minimal. This approach simplifies development by avoiding unnecessary tables, though it can make debugging slightly harder since ephemeral models are embedded into downstream queries and don’t exist as standalone objects you can inspect directly.
- ✅ **Materialized as views in a custom schema with special permissions**. A more robust approach is to materialize intermediate models as views in a dedicated schema with restricted access. This setup supports easier debugging and better visibility as your project grows, while remaining lightweight and simple to implement.

> **Keep your warehouse tidy!** The structure and naming of schemas, tables, and views in your warehouse are part of the overall user experience - just like dashboards or applications that consume the data. It’s important to design this output intentionally, grouping and naming objects clearly, and ensuring that internal or intermediate models are either hidden or placed in restricted areas to maintain clarity and control.

Intermediate models help manage complexity by breaking down marts transformations into smaller, more manageable steps. Their structure can vary widely depending on the needs of the data, but they often serve as building blocks between raw data and final outputs.
- ✅ **Structural simplification**. Instead of overloading a final model with many joins, it's often better to group related entities - typically 4 to 6 - into intermediate models. These can then be joined together later, improving readability, flexibility, and testability, while also making it easier to understand and maintain each part of the transformation.
- ✅ **Re-graining**. Intermediate models are useful for adjusting data to the correct grain before it reaches the final layer. For example, if a model needs to expand rows based on quantity or other attributes, doing this in a dedicated intermediate step helps maintain clarity, ensures the grain is correct, and keeps the final model clean and focused.
- ✅ **Isolating complex operations**. When logic becomes complex or hard to follow, it's helpful to move it into its own intermediate model. This makes the transformation easier to test, debug, and reuse, while keeping downstream models cleaner and more readable.

> **Narrow the DAG, widen the tables**. As your data flows from raw sources to business-ready outputs, your DAG should ideally take the shape of a right-pointing arrow - many narrow inputs converging into fewer, broader models. This structure helps build rich, reusable components for the marts layer. A good rule of thumb is to allow multiple inputs into a model, but avoid having multiple outputs from it. While there are exceptions, keeping this pattern in mind supports clarity, reusability, and maintainability.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Staging layer](030-staging-layer.md) | [Marts layer](050-marts-layer.md) |