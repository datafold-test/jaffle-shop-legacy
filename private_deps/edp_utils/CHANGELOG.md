# edp utils v2.2.7

## What's Changed

### Macros

- fix the `generate_schema_name` macro
  - change the environment variable `DBT_CLOUD_INVOCATION_CONTEXT` value for comparison from `development` to `dev`


# edp utils v2.2.6

## What's Changed

### Macros

- fix the `generate_schema_name` macro
  - the concatenation of default schema with custom schema name was not working in development environment


# edp utils v2.2.5

## What's Changed

### Macros

- removed `{{  }}` jinja tags from `properties.yml` and `add_audit_columns.sql`


# edp utils v2.2.4

## What's Changed

### Macros

- removed `raw` jinja tags from `properties.yml` and `add_audit_columns.sql`
- used jinja comments `{# #}` in `add_audit_columns.sql`


# edp utils v2.2.3

## What's Changed

### Macros

- enhanced documentation for macros
- added `edp_utils` namespace for `add_audit_columns` macro
- added `edp_utils` namespace for `generate_schema_name` macro


# edp utils v2.2.2

## What's Changed

### Macros

- fixed documentation for macros


# edp utils v2.2.1

## What's Changed

### Macros

- fixed the wrapper issue of `add_audit_columns` macro


# edp utils v2.2.0

## What's Changed

### Macros

- added `add_audit_columns` macro
- added `properties.yml` with macros documentation


# edp utils v2.1.0

## What's Changed

### Macros

- added `generate_schema_name` macro


# edp utils v2.0.0

## What's Changed

### Documentation

- the complete dbt onboarding documentation was moved to new location -> `documentation` repository


# edp utils v1.8.1

## What's Changed

### Documentation

- enhanced existing article `How to create your developer credentials for a dbt project?` in FAQ with information for first-time dbt users
- updated paths to diagrams and gifs on page `How We Work: Development, CI, and CD document`


# edp utils v1.8.0

## What's Changed

### Documentation

- added new source descriptions into file `/models/staging/_sources__docs.md`
    - MAP Base Model
    - MAP Integration
    - MAP Insight Report

- changed identificator of source description in file `/models/staging/_sources__docs.md`
    - MAP -> MAP Insight Clean


# edp utils v1.7.4

## What's Changed

### Documentation

- corrected link to FAQs in `01-overview.md`


# edp utils v1.7.3

## What's Changed

### Documentation

- corrected some information in `01-overview.md`
- added new article `How to create your developer credentials for a dbt project?` to FAQ


# edp utils v1.7.2

## What's Changed

### Documentation

- changed location of diagrams to fix display for Wiki page
- adjsuted the diagrams paths on page `How We Work: Development, CI, and CD document`


# edp utils v1.7.1

## What's Changed

### Documentation

- changed location of animated gifs to fix display for Wiki page
- adjsuted the animated gifs paths on page `How We Work: Development, CI, and CD document`


# edp utils v1.7.0

## What's Changed

### Documentation for dbt projects

- added new source descriptions into file `/models/staging/_sources__docs.md`
    - INSIGHT_MDM_PUBLISH under MDM_ODS
    - INSIGHT_REPORT under MDM_ODS
    - MAP


# edp utils v1.6.1

## What's Changed

### Documentation for dbt projects

- Moved file `_sources__docs.md` from `/docs/sources/` to `/models/staging/`


# edp utils v1.6.0

## What's Changed

### Documentation for dbt projects

- Added file `/docs/sources/_sources__docs.md` with descriptions of EBS and NSAP source systems to be used in all dbt projects


# edp utils v1.5.0

## What's Changed

### Documentation

- Added FAQs section
- Added helpful diagrams
- Added How We Work: Development, CI, and CD document


# edp utils v1.4.0

## What's Changed

### Documentation

- Materialization Guide now available
- Small changes to Overview Guide


# edp utils v1.3.0

## What's Changed

### Documentation

- Styling Guide now available


# edp utils v1.2.0

## What's Changed

### Documentation

- Marts Layer Guide now available


# edp utils v1.1.0

## What's Changed

### Documentation

- Intermediate Layer Guide now available


# edp utils v1.0.0

## What's Changed

### Documentation

- dbt Cloud Onboarding Guide (From Zero to Hero) now available
- Staging Layer Guide now available
