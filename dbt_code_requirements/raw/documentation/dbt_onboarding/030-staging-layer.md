| Previous chapter | Next chapter |
|:---|---:|
| [Clean code principles for dbt projects](020-clean-code-principles-for-dbt-projects.md) | [Intermediate layer](040-intermediate-layer.md) |

---

**Table of contents**

- [Sourcing](#sourcing)
- [Files and folders](#files-and-folders)
  - [Folders](#folders)
  - [File names](#file-names)
- [Models](#models)
- [Other considerations](#other-considerations)

---

The staging layer is the starting point of the project, where we organize and standardize raw source data. It serves as the foundation for building more complex and useful data models by ensuring consistency and clarity in the data we work with.

# Sourcing

In our Data Domain Architecture (DDA), always prioritize connecting to the appropriate functional domain (`fdm_<domain_name>`). In case the data you need is not harmonized in FDM go to the appropriate source domain (`src_<domain_name>`). If a suitable source domain does not exist, we can provision one automatically with a `map` schema, which will contain views built on top of the selected ILA tables.

**Until Functional Domains (FDM) become available (Q3 2026)**:

- If you need access to `base_model` tables—such as those in the `insight_report` or `shared_specs` schemas within `ent_glbl_com_prd_analytics_db`—and do not need additional logic from those schemas, use the `insight_clean` schema instead. It provides clean views on top of the `base_model` tables and can be easily replaced with future Functional Domains.

![sourcing](assets/diagrams/sourcing.png)

# Files and folders

Example structure of `staging` folder for COPA sales transactional data:

```text
models/staging
├── ebs
│   ├── _ebs__docs.md
│   ├── _ebs__models.yml
│   ├── _ebs__sources.yml
│   ├── base
│   │   ├── base_ebs__copa.sql
│   │   └── base_ebs__currency_decimal_places.sql
│   └── stg_ebs__copa.sql
└── nsap
    ├── _nsap__docs.md
    ├── _nsap__models.yml
    ├── _nsap__sources.yml
    ├── base
    │   ├── base_nsap__copa.sql
    │   └── base_nsap__currency_decimal_places.sql
    └── stg_nsap__copa.sql 
```

Example structure of `staging` folder for `product_sales` master data:

```text
models/staging
├── ebs
│   ├── _ebs__docs.md
│   ├── _ebs__models.yml
│   ├── _ebs__sources.yml
│   ├── stg_ebs__account_assignment_group_texts.sql
│   ├── stg_ebs__material_item_category_group_texts.sql
│   ├── stg_ebs__material_pricing_group_6_texts.sql
│   ├── stg_ebs__material_pricing_group_7_texts.sql
│   ├── stg_ebs__material_sales_attributes.sql
│   ├── stg_ebs__materials_sd_status_texts.sql
│   ├── stg_ebs__plant_attributes.sql
│   └── stg_ebs__sales_data_for_materials.sql
├── manual
│   ├── _manual__docs.md
│   ├── _manual__models.yml
│   ├── _manual__sources.yml
│   └── stg_manual__account_assignment_group_texts.sql
└── nsap
    ├── _nsap__docs.md
    ├── _nsap__models.yml
    ├── _nsap__sources.yml
    ├── stg_nsap__material_item_category_group_texts.sql
    ├── stg_nsap__material_pricing_group_1_texts.sql
    ├── stg_nsap__material_pricing_group_2_texts.sql
    ├── stg_nsap__material_pricing_group_3_texts.sql
    ├── stg_nsap__material_pricing_group_4_texts.sql
    ├── stg_nsap__materials_sd_status_texts.sql
    ├── stg_nsap__plant_attributes.sql
    └── stg_nsap__sales_data_for_materials.sql
```

## Folders

A clear folder structure is essential in dbt - not just for navigating the codebase, but also for understanding the data flow and knowledge graph within the project. It should mirror how raw source data is transformed into refined business models. Additionally, dbt’s selector syntax allows you to target models by folder, making it easy to run specific parts of the pipeline, such as `dbt build --select staging.ebs+` to update all models dependent on EBS data.

- ✅ **Organizing subdirectories by source system** such as EBS or Nalco SAP systems, or Samsara, Workday or OnBase - helps group related data with similar loading patterns. This structure simplifies development and maintenance by aligning with how data is ingested and processed across systems.
- ❌ **Subdirectories based on loader**. Some people attempt to group by how the data is loaded (Fivetran, SAP Data Services), but this is too broad to be useful on a project of any real size.
- ❌ **Avoid organizing the staging layer by business domains** like "marketing" or "finance". This can lead to conflicting definitions and fragmented data models. Instead, group by source systems to maintain a consistent foundation and ensure everyone builds from the same trusted data.

## File names

Consistent file naming in dbt is essential. Each file name must be unique and match the model name in the warehouse. Include clear details like the model layer, relevant grouping, and the specific entity or transformation to improve clarity and maintainability.

- ✅ `stg_[source]__[entity]s.sql` - the double underscore between source system and entity helps visually distinguish the separate parts in the case of a source name having multiple words.
- ❌ `stg_[entity].sql` - might be specific enough at first, but will break down in time. Adding the source system into the file name aids in discoverability, and allows understanding where a component model came from even if you aren't looking at the file tree.
- ✅ **Plural**. SQL in dbt should be as readable as possible - clear, declarative, and close to natural language. Use plural table names to reflect that tables typically contain multiple records (e.g., orders, not order).

# Models

Below is an example of typical staging model, showing the standard pattern used in our staging layer. It includes two CTEs: one to pull in the source table using the source macro, and another to apply transformations.

While later transformation layers may differ, all staging models follow this consistent structure—so it’s crucial that this foundation is solid and uniform.

```sql
-- models/staging/ebs/stg_ebs__division_text.sql

with

-- imports
source as (

    select *
    from {{ source('ebs', 'ia_division_text_ebs') }}
    where language_key_cd = 'E'

),

-- transformations
renamed as (

    select
        division_cd as product_division_cd,
        division_name as product_division_desc,
        
        language_key_cd,
        odq_change_mode_cd,
        odq_entity_cntr_cd,
        aud_source_file_name,
        aud_source_created_dttime,
        aud_cdc_flag,
        aud_created_dttm,
        aud_file_name,
        aud_primary_key_md5_value,
        aud_non_primary_key_md5_value,
        aud_region_cd,
        aud_source_system_nm,
        aud_country_cd,
        aud_source_subject_area,
        aud_company_cd,
        aud_lz_file_name,
        aud_lz_created_dttm,
        aud_il_created_dttm,
        aud_il_updated_dttm

    from source

)

-- final select
select * from renamed
```

Based on the above, the most standard types of staging model transformations are:
- ✅ **Renaming**
- ✅ **Type casting**
- ✅ **Basic computations** (e.g. cents to dollars)
- ✅ **Categorizing** (using conditional logic to group values into buckets or booleans)
- ✅ **Filtering invalid, incomplete, irrelevant** data like test or dummy records 
- ❌ **Filtering context-specific data** and only relevant to a particular downstream model
- ❌ **Joins** - staging models aim to clean and prep source-aligned data for downstream use. We're building the most useful version of a source table as a modular component. Joins are usually discouraged here due to duplicated computation and complex dependencies, though rare exceptions exist (base models).
- ❌ **Aggregations** - we avoid grouping in staging models to preserve raw data granularity. This layer is for building clean, reusable components - changing the grain too early can limit future flexibility. Aggregations should be handled downstream.

✅ **Materialized as views** - Staging models are materialized as views because they serve as building blocks, not final outputs. This ensures downstream models always access fresh data and avoids wasting warehouse storage on models not meant for direct querying or high performance.

```yml
# dbt_project.yml

models:
  fdm_product:
    staging:
      +materialized: view
```

Staging models are the only place we'll use the source macro, and our staging models should have a 1-to-1 relationship to our source tables. That means for each source system table we’ll have a single staging model referencing it, acting as its entry point - staging it - for use downstream.

> Keep code **DRY** (Don't Repeat Yourself) - staging models support modular, reusable code by pushing consistent transformations (like converting cents to dollars) upstream. This avoids repeating logic, reduces complexity, and saves compute across downstream models.

✅ Retaine all source data to preserve flexibility for future use.

✅ Place renamed fields at the top of the SELECT statement for improved readability.

# Other considerations

- **Use base models when joins are needed to define staging concepts**. Sometimes, in order to maintain a clean and DRY staging layer we do need to implement some joins to create a solid concept for our building blocks. Create a sub-directory under the relevant source system and build base models. These models pull directly from raw data and handle non-join transformations. Then, use staging models to join the necessary base models. This approach is especially useful when staging requires multiple joins or complex logic. The most common use cases for building a base layer under a staging folder are:
  - ✅ **Joining with delete tables**. Some source systems store deleted records in separate tables. To ensure accurate data, we need to join these delete tables to the relevant entities and either mark or filter out deleted records. This pattern helps maintain consistency across all affected models.
  - ✅ **Unioning symmetrical sources**. When identical schemas from multiple sources (e.g., regional stores) are loaded separately, it's helpful to union them in a base model. This creates a unified dataset, making downstream staging transformations simpler and more consistent.
- **Automating source YML creation with `codegen` package**. Don't forget to install your packages first (`packages.yml`) with `dbt deps`.

  ```sql
  -- analyses/generate_source_yml.sql
  
  -- This generates a source YML file based on the tables you select.
  -- Click Compile, and then copy and paste the resulting content into a new file.
  {{
      codegen.generate_source(
          name = 'ebs',
          database_name = 'src_prd_ebs_db',
          schema_name = 'map',
          table_names = [
              'ia_item_cat_grp_mat_master_ebs',
              'ia_material_account_assignment_group_text_ebs',
              'ia_material_group6_text_ebs',
              'ia_material_group7_text_ebs',
              'ia_material_sales_ebs',
              'ia_materials_sd_status_texts_ebs',
              'ia_product_sales_attribute_ebs',
              'ia_plant_attributes_ebs'
          ],
          generate_columns = true,
          include_descriptions = true,
          case_sensitive_cols = false
      )
  }}
  ```

- **Automating staging model creation with `codegen` package**. Writing staging models by hand is a great way to learn dbt and understand model structure, especially when custom logic is needed. However, since staging models often follow repetitive patterns and map 1:1 to source tables, it's efficient to automate their creation. The codegen package helps generate source YAML and boilerplate SQL, and we recommend using it in every project once you're comfortable with the basics.

  ```sql
  -- analyses/generate_staging_model_sql.sql

  -- This generates a staging model SQL file based on the source and table you select.
  -- Click Compile, and then copy and paste the resulting content into a new file.

  {{
      codegen.generate_base_model(
          source_name = 'ebs',
          table_name = 'ia_plant_attributes_ebs',
          case_sensitive_cols = false
      )
  }}
  ```

  > Alternatively, you can click `Generate model` above a table name in your `sources.yml` file. dbt Cloud will then create a staging model using a standard template that includes all fields from the source table and will try to name your model file according to best practices and save it under apropriate source system folder.

- **Automating model YML creation with `codegen` package**.

  ```sql
  -- analyses/generate_model_yml.sql
  
  -- This generates a model YML file based on the models you select.
  -- Click Compile, and then copy and paste the resulting content into a new file.

  {{
      codegen.generate_model_yaml(
          model_names = [
              'stg_ebs__account_assignment_group_texts',
              'stg_ebs__material_item_category_group_texts',
              'stg_ebs__material_pricing_group_6_texts',
              'stg_ebs__material_pricing_group_7_texts',
              'stg_ebs__material_sales_attributes',
              'stg_ebs__materials_sd_status_texts',
              'stg_ebs__plant_attributes',
              'stg_ebs__sales_data_for_materials'
          ],
          include_data_types = true,
          upstream_descriptions = false
      )
  }}
  ```

- **Utilities folder**. Although not part of staging, the `models/utilities` directory holds general-purpose models - often generated from macros or seeds - that support modeling rather than represent data themselves. A common example is a `date_spine` created using the `dbt_utils` package.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Clean code principles for dbt projects](020-clean-code-principles-for-dbt-projects.md) | [Intermediate layer](040-intermediate-layer.md) |
