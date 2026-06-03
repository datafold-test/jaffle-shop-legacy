/*
Overrides dbt's default schema naming behavior for STG, PRD, and CI environments.  
When a custom schema name (e.g., PUBLISH) is specified, models are built in that schema directly, rather than in a prefixed schema like CORE_PUBLISH.  
In the DEV environment, the default dbt pattern (e.g., DBT_DEVELOPER_PUBLISH) is retained.

To set a custom schema, specify `+schema: <custom_schema_name>` in your project YAML or `schema='<custom_schema_name>'` in a model config.
*/

{% macro generate_schema_name(custom_schema_name=none, node=none) -%}

    {{ return(adapter.dispatch('generate_schema_name', 'edp_utils')(custom_schema_name, node)) }}

{%- endmacro %}


{% macro default__generate_schema_name(custom_schema_name, node) -%}

    {%- set default_schema = target.schema -%}

    {%- if env_var('DBT_CLOUD_INVOCATION_CONTEXT') in ['staging', 'prod'] and custom_schema_name is not none -%}
        
        {{ custom_schema_name | trim }}

    {%- elif env_var('DBT_CLOUD_INVOCATION_CONTEXT') == 'dev' and custom_schema_name is not none -%}

        {{ default_schema }}_{{ custom_schema_name | trim }}
    
    {%- else -%}

        {{ default_schema }}

    {%- endif -%}

{%- endmacro %}
