/*
    Adds audit columns to a model. The following columns are added:
    - aud_created_at: The timestamp when the record was created. This is set to the current timestamp when the record is inserted. If an existing created_at expression is provided, it will be preserved during incremental upserts.
    - aud_updated_at: The timestamp when the record was last updated. This is set to the current timestamp when the record is inserted or updated.
    - aud_dbt_invocation_id: The unique identifier for the dbt invocation that created or updated the record. This is set to the invocation_id variable provided by dbt.
    - aud_dbt_run_started_at: The timestamp when the dbt run started. This is set to the run_started_at variable provided by dbt.

    In your model SQL file, you can use the add_audit_columns macro as follows:
    - non-incremental models: add_audit_columns()
    - incremental models: add_audit_columns(existing_created_at_expr='your_existing_created_at_column')
*/

{% macro add_audit_columns(existing_created_at_expr=none) -%}

    {{ return(adapter.dispatch('add_audit_columns', 'edp_utils')(existing_created_at_expr)) }}

{%- endmacro %}


{% macro default__add_audit_columns(existing_created_at_expr) -%}

    {# UTC timestamps without timezone payload #}
    {% set now_expr = "convert_timezone('UTC', current_timestamp())::timestamp_ntz" %}
    {% set run_started_expr = "'" ~ run_started_at.strftime('%Y-%m-%d %H:%M:%S.%f') ~ "'::timestamp_ntz" %}

    {# Preserve created_at on incremental upserts when provided #}
    {% if existing_created_at_expr %}

        coalesce({{ existing_created_at_expr }}, {{ now_expr }}) as aud_created_at,

    {% else %}
    
        {{ now_expr }} as aud_created_at,

    {% endif %}

        {{ now_expr }} as aud_updated_at,
        '{{ invocation_id }}' as aud_dbt_invocation_id,
        {{ run_started_expr }} as aud_dbt_run_started_at

{%- endmacro %}
