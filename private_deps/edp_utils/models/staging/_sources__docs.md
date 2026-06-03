{% docs ebs__source_description %}

# Ecolab Business Solutions (EBS)

Ecolab’s customized version of SAP (Systems, Applications, and Products in Data Processing),
serving as the company’s global Enterprise Resource Planning (ERP) platform. It is the backbone
of Ecolab’s operational transformation, aiming to:
- Simplify and standardize business processes across regions and divisions.
- Unify data visibility for better decision-making and reporting.
- Enable a “One Ecolab” experience for customers and employees alike

EBS integrates multiple business functions:
- Finance
- Inventory
- Labeling
- Compliance
- Data Hierarchies

It also supports bulk tank tracking, order management, and asset harvesting through tools like EnVision.

**EBS is central to Ecolab’s transformation into a unified, agile, and customer-centric organization**.

{% enddocs %}



{% docs nsap__source_description %}

# Nalco SAP (NSAP)

NSAP is the SAP-based source system used by legacy Nalco for managing enterprise data. It serves as the
backbone for various business processes including billing, controlling, customer hierarchies, and product
data. Unlike EBS (Ecolab SAP), NSAP has a legacy architecture that presents unique challenges for data
integration and extraction.

Due to NSAP's outdated infrastructure, SAP DS and BW extractors often fail to work reliably. This has led to
a shift toward direct table retrieval from the SAP database, which is effective for simple tables but complex
and time-consuming for areas like AR and billing.

{% enddocs %}



{% docs mdm_ods_insight_mdm_publish__source_description %}

# INSIGHT_MDM_PUBLISH under MDM_ODS

This source contains the **publish‑ready MDM views** that expose consolidated and standardized master data—such as Base Customer Accounts,
Customer Sites, Products, Division/Business Units, and organizational hierarchies—for downstream consumption. The schema provides clean,
integration‑ready outputs that represent the authoritative mastered entities coming out of the MDM platform, and is used by reporting
tools and downstream systems that require stable, consistent MDM reference data.

{% enddocs %}



{% docs mdm_ods_insight_report__source_description %}

# INSIGHT_REPORT under MDM_ODS

This source provides the **analytics‑oriented MDM reporting layer**, offering enriched and analysis‑ready views over mastered customer,
product, and organizational datasets. It includes hierarchical structures, reference mappings, and domain‑specific reporting views
designed to support BI, dashboarding, and enterprise analytics. This schema complements the publish layer by enabling broader
analytical use cases requiring aggregated, contextual, or extended master data.

{% enddocs %}



{% docs map_base_model__source_description %}

# MAP Base Model

The `BASE_MODEL` schema inside `EG_PRD_PREP_DB` is the central harmonized business-layer schema of the Enterprise Global (EG) data pipeline.
It is the final standardized model produced after transforming, cleansing, and integrating data from EBS, NSAP, and other enterprise systems.
It serves as the core layer containing Ecolab's global data and it is maintained by Data Modelers Team.

**In the future DDA architecture it will be decomissioned and exchanged with Functional Domains (FDMs)!**

> **If you are using it please be ready to migrate to FDMs in the near future!**

{% enddocs %}



{% docs map_integration__source_description %}

# MAP Integration

The `INTEGRATION` schema in `EG_PRD_PREP_DB` is the ingestion/landing and harmonization layer of all Ecolab's data. It is where raw extracted data is cleansed,
enriched, standardized, joined, and aligned across source systems (EBS, NSAP, MDM, etc.) before it becomes stable dimensional/fact data in BASE_MODEL.
It contains both ILA tables and ILB tables.

**In the future DDA architecture it will be decomissioned and exchanged with Source Domains for ILA tables and with Functional Domains (FDMs) for ILB tables!**

> **If you are using it please be ready to migrate to SRC Domains and FDMs in the near future!**

{% enddocs %}



{% docs map_insight_clean__source_description %}

# MAP Insight Clean

The MAP Insight Clean source connects to the Enterprise Global production analytics database `ENT_GLBL_COM_PRD_ANALYTICS_DB` and consumes objects
from the `INSIGHT_CLEAN` schema. This schema provides clean, standardized 1:1 cover views of all Base Model (BM) tables. It acts
as a stable, BM‑aligned semantic layer that can be safely referenced by downstream dbt models without requiring direct access to
Base Model tables.

**MAP Insight Clean** is intended to be the default entry point for new development across analytics domains. It contains no additional business
or transformation logic (unlike `SHARED_SPECS` or `INSIGHT_REPORT`), ensuring consumers work from clean, canonical structures that
mirror raw enterprise semantics. The schema design also enables a smooth future migration to Functional Domain Models (FDM) without
re‑engineering dependent pipelines.

**In the future DDA architecture it will be decomissioned and exchanged with Functional Domains (FDMs)!**

> **If you are using it please be ready to migrate to FDMs in the near future!**

{% enddocs %}



{% docs map_insight_report__source_description %}

# MAP Insight Report

The schema `INSIGHT_REPORT` within `ENT_GLBL_COM_PRD_ANALYTICS_DB` is a global analytics reporting layer designed to expose final, consumption‑ready analytical views.
These views are typically used by downstream reporting tools, enterprise dashboards, and analytical applications. Those views were intended to be a true copy of BASE_MODEL
tables (so called "cover-views") but a lot of business specific logic was added to them with the time.

**In the future DDA architecture it will be decomissioned and exchanged with Functional Domains (FDMs)!**

> **If you are using it but don’t require any additional logic beyond the pure Base Model tables, please consider using the `MAP Insight Clean` source instead! This will make the future migration to FDMs much simpler!**

> **If you are using it please be ready to migrate to FDMs in the near future!**

{% enddocs %}
