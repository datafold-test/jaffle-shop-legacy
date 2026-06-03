#!/usr/bin/env python3
"""Run each check script against fixtures and assert expected pass/fail.

Two modes:

1. AUTO-DISCOVERY for content-only checks. Fixtures named
   `<check>__<scenario>__<pass|fail>.{sql,txt}` are picked up automatically.

2. MANIFEST for path-dependent / cross-fixture-name checks. Listed below in
   `MANIFEST`. Each entry: (script_filename, fixture_path, expected_rc, label).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS_DIR = HERE.parent / "scripts"
FIXTURES = HERE / "fixtures"

# Scripts are grouped by layer under SCRIPTS_DIR (staging/, intermediate/,
# marts/, project/, model/). MANIFEST/AUTO_CHECKS reference scripts by bare
# filename — _resolve_script does the layer lookup.
_SCRIPT_PATHS: dict[str, Path] = {p.name: p for p in SCRIPTS_DIR.rglob("check_*.py")}


def _resolve_script(name: str) -> Path:
    try:
        return _SCRIPT_PATHS[name]
    except KeyError as e:
        raise SystemExit(f"unknown check script: {name}") from e

# Map content-fixture filename prefix → script filename
AUTO_CHECKS = {
    "audit_columns": "check_audit_columns.py",
    "ref_at_top": "check_ref_at_top.py",
    "select_star_final": "check_select_star_final.py",
}
COMMIT_SCRIPT = "check_commit_message.py"

# Path-dependent + content-only manifest tests.
# Each entry: (script, fixture_path_relative_to_FIXTURES, expected_rc, label)
MANIFEST: list[tuple[str, str, int, str]] = [
    # --- check_staging_filename.py ---
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/stg_ebs__materials.sql", 0, "correct stg in ebs dir"),
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/stg_nsap__wrong_source.sql", 1, "source mismatch with parent dir"),
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/badname.sql", 1, "missing stg_/base_ prefix"),
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/stg_ebs_single_underscore.sql", 1, "single underscore between source and entity"),
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/base/base_ebs__copa.sql", 0, "correct base in ebs/base/"),
    ("check_staging_filename.py", "staging_tree/models/staging/ebs/base/base_nsap__wrong_source.sql", 1, "base source mismatch with grandparent dir"),
    ("check_staging_filename.py", "staging_tree/models/staging/marketing/stg_marketing__campaigns.sql", 1, "forbidden business-domain folder"),
    ("check_staging_filename.py", "staging_tree/models/staging/nsap/stg_nsap__plants.sql", 0, "correct stg in nsap dir"),

    # --- check_staging_model_refs.py ---
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__single_source.sql", 0, "one source, no refs"),
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__two_sources.sql", 1, "two source() calls in stg"),
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__source_and_ref.sql", 1, "mixing source() with ref()"),
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__only_base_refs.sql", 0, "only ref('base_...') is valid"),
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__non_base_ref.sql", 1, "ref() to non-base model"),
    ("check_staging_model_refs.py", "staging_refs/stg_ebs__empty.sql", 1, "stg model with no source or ref"),
    ("check_staging_model_refs.py", "staging_refs/base_ebs__good_source.sql", 0, "base model with source() only"),
    ("check_staging_model_refs.py", "staging_refs/base_ebs__has_ref.sql", 1, "base model must not use ref()"),

    # --- check_intermediate_filename.py ---
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/product_sales/int_product_sales__ebs_attributes_joined.sql", 0, "double-underscore variant in grouping"),
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/product_sales/int_product_sales_aggregated.sql", 0, "single-underscore variant in grouping"),
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/product_sales/int_other__foo.sql", 1, "grouping in filename mismatches parent dir"),
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/product_sales/foo.sql", 1, "missing int_ prefix"),
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/int_flat_helper.sql", 1, "fdm-structure: flat files under intermediate/ now forbidden"),
    ("check_intermediate_filename.py", "intermediate_tree/models/intermediate/no_int_prefix.sql", 1, "flat file without int_ prefix"),

    # --- check_intermediate_required_yml_file.py ---
    ("check_intermediate_required_yml_file.py", "intermediate_yml/models/intermediate", 0, "yml present in populated group, empty placeholder skipped"),
    ("check_intermediate_required_yml_file.py", "intermediate_yml_missing/models/intermediate", 1, "populated group lacks _int_<grouping>__models.yml"),

    # --- check_marts_no_manual_union.py ---
    ("check_marts_no_manual_union.py", "marts_union/dim_uses_union_relations.sql", 0, "uses dbt_utils.union_relations"),
    ("check_marts_no_manual_union.py", "marts_union/dim_manual_union_of_refs.sql", 1, "manual union all of two refs"),
    ("check_marts_no_manual_union.py", "marts_union/fct_single_ref_no_union.sql", 0, "single ref, no union"),
    ("check_marts_no_manual_union.py", "marts_union/fct_union_of_ctes_only.sql", 0, "union of CTEs (only one ref) is fine"),

    # --- check_marts_filename.py ---
    ("check_marts_filename.py", "marts_union/dim_uses_union_relations.sql", 0, "dim_ prefix"),
    ("check_marts_filename.py", "marts_union/fct_single_ref_no_union.sql", 0, "fct_ prefix"),
    ("check_marts_filename.py", "marts_union/customers.sql", 1, "missing dim_/fct_ prefix"),
    ("check_marts_filename.py", "marts_union/customer_dim_g.sql", 1, "legacy _DIM_G suffix"),
    ("check_marts_filename.py", "marts_layout/models/marts/dim_at_root.sql", 0, "fdm-structure: dim directly under marts/"),
    ("check_marts_filename.py", "marts_layout/models/marts/sales/dim_in_subfolder.sql", 1, "fdm-structure: marts subfolder forbidden"),
    ("check_marts_filename.py", "marts_union/rpt_orders.sql", 0, "rpt_ reporting-layer prefix allowed"),

    # --- check_marts_materialization.py ---
    ("check_marts_materialization.py", "marts_mat/dim_table_pass.sql", 0, "dim mart as table"),
    ("check_marts_materialization.py", "marts_mat/dim_view_fail.sql", 1, "dim mart overriding to view — forbidden"),
    ("check_marts_materialization.py", "marts_mat/rpt_view_pass.sql", 0, "rpt_ reporting model is a view by design — exempt"),

    # --- check_source_macro_outside_staging.py ---
    ("check_source_macro_outside_staging.py", "source_macro/int_uses_source.sql", 1, "source() outside staging — forbidden"),
    ("check_source_macro_outside_staging.py", "source_macro/snapshots/customer_snapshot.sql", 0, "snapshot built on source() — exempt"),

    # --- check_no_select_star_in_import_cte.py ---
    ("check_no_select_star_in_import_cte.py", "import_cte_star/source_star_fail.sql", 1, "import CTE uses select * from source()"),
    ("check_no_select_star_in_import_cte.py", "import_cte_star/source_columns_pass.sql", 0, "import CTE lists columns explicitly"),
    ("check_no_select_star_in_import_cte.py", "import_cte_star/transform_cte_star_pass.sql", 0, "select * in a transformation CTE is allowed"),
    ("check_no_select_star_in_import_cte.py", "import_cte_star/ref_import_star_fail.sql", 1, "import CTE uses select * from ref()"),
    ("check_no_select_star_in_import_cte.py", "import_cte_star/count_star_pass.sql", 0, "count(*) is not select *"),

    # --- check_marts_no_manual_surrogate_key.py ---
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_uses_generate_surrogate_key.sql", 0, "uses dbt_utils.generate_surrogate_key"),
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_md5_concat.sql", 1, "hand-rolled md5(concat(...))"),
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_sha2_pipes.sql", 1, "hand-rolled sha2(a || b)"),
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_md5_inside_comment.sql", 0, "md5 only in -- / /* / {# comments → masked out"),
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_md5_outside_gsk_too.sql", 1, "GSK present but extra md5() also used"),
    ("check_marts_no_manual_surrogate_key.py", "marts_skey/dim_no_hash.sql", 0, "no hash functions at all"),

    # --- check_staging_sources_yml.py ---
    ("check_staging_sources_yml.py", "sources_yml/all_good_table_level_freshness.yml", 0, "freshness on table, unique+not_null on col, data_type everywhere"),
    ("check_staging_sources_yml.py", "sources_yml/all_good_inherited_freshness.yml", 0, "freshness inherited from source level"),
    ("check_staging_sources_yml.py", "sources_yml/missing_freshness.yml", 1, "no freshness anywhere"),
    ("check_staging_sources_yml.py", "sources_yml/wrong_freshness_value.yml", 1, "24h instead of 25h"),
    ("check_staging_sources_yml.py", "sources_yml/no_unique_test.yml", 1, "no column has unique, no table-level combination"),
    ("check_staging_sources_yml.py", "sources_yml/table_level_combination_unique.yml", 0, "unique via dbt_utils.unique_combination_of_columns at table level"),
    ("check_staging_sources_yml.py", "sources_yml/no_not_null.yml", 1, "no column has not_null"),
    ("check_staging_sources_yml.py", "sources_yml/missing_data_type_on_one_column.yml", 1, "one column lacks data_type"),
    ("check_staging_sources_yml.py", "sources_yml/dict_test_syntax.yml", 0, "tests as dict (`unique: ...`) and (`name: not_null`)"),
    ("check_staging_sources_yml.py", "sources_yml/data_tests_and_config_freshness.yml", 0, "dbt 1.8+ shape: data_tests + config.freshness"),
    ("check_staging_sources_yml.py", "sources_yml/config_freshness_wrong_value.yml", 1, "config.freshness present but count=24"),

    # --- check_models_yml.py ---
    ("check_models_yml.py", "models_yml/all_good.yml", 0, "unique + not_null + data_type all present"),
    ("check_models_yml.py", "models_yml/data_tests_key.yml", 0, "dbt 1.8+ data_tests key supported"),
    ("check_models_yml.py", "models_yml/no_unique.yml", 1, "no unique anywhere"),
    ("check_models_yml.py", "models_yml/table_level_unique_combination.yml", 0, "unique via table-level dbt_utils.unique_combination_of_columns"),
    ("check_models_yml.py", "models_yml/no_not_null.yml", 1, "no not_null anywhere"),
    ("check_models_yml.py", "models_yml/missing_data_type.yml", 1, "one column lacks data_type"),
    ("check_models_yml.py", "models_yml/multiple_models_one_bad.yml", 1, "one of two models violates"),

    # --- check_marts_audit_baseline.py ---
    ("check_marts_audit_baseline.py", "marts_audit/all_good", 0, "dim mart has matching audit baseline"),
    ("check_marts_audit_baseline.py", "marts_audit/fact_baseline", 0, "fct mart has matching audit baseline"),
    ("check_marts_audit_baseline.py", "marts_audit/missing_audit", 1, "dim mart present, no audit baseline"),
    ("check_marts_audit_baseline.py", "marts_audit/no_marts_yet", 0, "no marts SQL yet → check is a no-op"),
    ("check_marts_audit_baseline.py", "marts_audit/mart_filename_nonconforming", 0, "non-dim/fct mart filename ignored (caught by check_marts_filename.py)"),

    # --- check_migration_folder_structure.py ---
    ("check_migration_folder_structure.py", "migration_folder/all_good", 0, "complete structure"),
    ("check_migration_folder_structure.py", "migration_folder/missing_legacy", 1, "no legacy/ subdir"),
    ("check_migration_folder_structure.py", "migration_folder/empty_legacy", 1, "legacy/ exists but no .sql files"),
    ("check_migration_folder_structure.py", "migration_folder/missing_diff_report", 1, "diff_report.csv missing"),
    ("check_migration_folder_structure.py", "migration_folder/incomplete_readme", 1, "README does not mention required artifacts"),
    ("check_migration_folder_structure.py", "migration_folder/wrong_diff_report_header", 1, "diff_report.csv header missing/renamed column"),
    ("check_migration_folder_structure.py", "migration_folder/wrong_mapping_header", 1, "legacy_to_dbt_mapping.csv header columns reordered"),
    ("check_migration_folder_structure.py", "migration_folder/wrong_reconciliation_sections", 1, "reconciliation_report.md missing the Sign-off section"),

    # --- check_no_ib_tables.py ---
    ("check_no_ib_tables.py", "forbidden_tables/stg_ebs__materials.sql", 0, "clean source ref, no ib_"),
    ("check_no_ib_tables.py", "forbidden_tables/stg_ebs__ib_billing_type.sql", 1, "source() references ib_billing_type"),
    ("check_no_ib_tables.py", "forbidden_tables/ib_materials.sql", 1, "filename starts with ib_"),
    ("check_no_ib_tables.py", "forbidden_tables/aliased_to_ib.sql", 1, "config(alias='ib_*')"),
    ("check_no_ib_tables.py", "forbidden_tables/sources_with_ib.yml", 1, "source YAML lists an ib_ table"),

    # --- check_forbidden_models.py (technical tables) ---
    ("check_forbidden_models.py", "forbidden_tables/stg_ebs__materials.sql", 0, "clean filename and refs"),
    ("check_forbidden_models.py", "forbidden_tables/foo_temp.sql", 1, "filename ends in _temp"),
    ("check_forbidden_models.py", "forbidden_tables/source_call_to_stm.sql", 1, "source() targets *_stm"),
    ("check_forbidden_models.py", "forbidden_tables/sources_with_stm.yml", 1, "YAML lists *_stm and *_stage tables"),

    # --- check_staging_no_joins.py ---
    ("check_staging_no_joins.py", "staging_joins/stg_ebs__source_no_join.sql", 0, "stg with source, no join"),
    ("check_staging_no_joins.py", "staging_joins/stg_ebs__source_with_join.sql", 1, "stg uses source() AND join — forbidden"),
    ("check_staging_no_joins.py", "staging_joins/stg_ebs__base_refs_with_join.sql", 0, "stg composing base models may join"),
    ("check_staging_no_joins.py", "staging_joins/base_ebs__has_join.sql", 1, "base model must not join"),

    # --- check_no_redundant_identifier.py ---
    ("check_no_redundant_identifier.py", "sources_identifier/redundant.yml", 1, "identifier == name (case-insensitive)"),
    ("check_no_redundant_identifier.py", "sources_identifier/needed.yml", 0, "identifier differs from name — genuinely needed"),
    ("check_no_redundant_identifier.py", "sources_identifier/absent.yml", 0, "no identifier at all"),

    # --- check_lowercase_data_types.py ---
    ("check_lowercase_data_types.py", "data_type_case/uppercase_source.yml", 1, "uppercase data_type in source table"),
    ("check_lowercase_data_types.py", "data_type_case/lowercase_source.yml", 0, "lowercase data_type in source table"),
    ("check_lowercase_data_types.py", "data_type_case/uppercase_model.yml", 1, "uppercase data_type in model column"),

    # --- check_description_no_materialization.py ---
    ("check_description_no_materialization.py", "description_materialization/ephemeral.yml", 1, "description says 'Ephemeral model'"),
    ("check_description_no_materialization.py", "description_materialization/migration.yml", 1, "description has migration history"),
    ("check_description_no_materialization.py", "description_materialization/clean.yml", 0, "business-meaning description"),

    # --- check_combination_of_columns_block.py ---
    ("check_combination_of_columns_block.py", "combination_format/inline.yml", 1, "inline [a, b, c] flow sequence"),
    ("check_combination_of_columns_block.py", "combination_format/block.yml", 0, "block list form"),

    # --- check_marts_contract.py ---
    ("check_marts_contract.py", "marts_contract/all_good.yml", 0, "access public + contract enforced"),
    ("check_marts_contract.py", "marts_contract/missing_contract.yml", 1, "access public but no contract"),
    ("check_marts_contract.py", "marts_contract/missing_access.yml", 1, "contract enforced but no public access"),
    ("check_marts_contract.py", "marts_contract/no_config_block.yml", 1, "no config block at all"),
    ("check_marts_contract.py", "marts_contract/enforced_false.yml", 1, "contract.enforced explicitly false"),

    # --- check_model_skeleton.py ---
    ("check_model_skeleton.py", "model_skeleton/models/staging/ebs/stg_ebs__good.sql", 0, "header + imports + transformations + final query"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_no_imports_ok.sql", 0, "union-style mart: no imports section is fine"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_placeholder.sql", 0, "TODO(translation) placeholder skipped"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_missing_header.sql", 1, "no file-path header on line 1"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_wrong_header.sql", 1, "header path does not match file"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_final_query_variant.sql", 1, "stale `-- final query` spelling"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_missing_final_marker.sql", 1, "final select not preceded by marker"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_missing_transformations.sql", 1, "no `-- transformations` marker"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_redundant_final_cte.sql", 1, "redundant `final as (select * from renamed)` CTE"),
    ("check_model_skeleton.py", "model_skeleton/models/marts/dim_bad_order.sql", 1, "transformations before imports"),

    # --- check_profiles_yml.py ---
    ("check_profiles_yml.py", "profiles_yml/good", 0, "profile named 'default' with valid target"),
    ("check_profiles_yml.py", "profiles_yml/missing", 1, "profiles.yml absent at project root"),
    ("check_profiles_yml.py", "profiles_yml/no_target", 1, "profile missing required `target:` key"),
    ("check_profiles_yml.py", "profiles_yml/bad_target", 1, "default target not declared in outputs"),
    ("check_profiles_yml.py", "profiles_yml/wrong_name", 1, "profile not named 'default'"),
]


def run(script: str, target: Path) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(_resolve_script(script)), str(target)],
        capture_output=True,
        text=True,
    )
    return result.returncode, (result.stdout + result.stderr).strip()


def expected_from_name(stem: str) -> int:
    if stem.endswith("__pass"):
        return 0
    if stem.endswith("__fail"):
        return 1
    raise ValueError(f"Fixture {stem!r} must end with __pass or __fail")


def main() -> int:
    failures: list[str] = []
    passed = 0

    # --- auto-discovered SQL fixtures (content-only) ---
    for sql in sorted(FIXTURES.glob("*.sql")):
        prefix = sql.stem.split("__", 1)[0]
        if prefix not in AUTO_CHECKS:
            continue
        script = AUTO_CHECKS[prefix]
        expected = expected_from_name(sql.stem)
        rc, output = run(script, sql)
        if rc == expected:
            passed += 1
            print(f"PASS  {script:42s} {sql.name}")
        else:
            failures.append(
                f"FAIL  {script:42s} {sql.name}\n"
                f"      expected exit={expected}, got exit={rc}\n"
                f"      output: {output or '(empty)'}"
            )

    # --- auto-discovered commit-message fixtures ---
    cm_dir = FIXTURES / "commit_messages"
    for txt in sorted(cm_dir.glob("*.txt")):
        expected = expected_from_name(txt.stem)
        rc, output = run(COMMIT_SCRIPT, txt)
        if rc == expected:
            passed += 1
            print(f"PASS  {COMMIT_SCRIPT:42s} {txt.name}")
        else:
            failures.append(
                f"FAIL  {COMMIT_SCRIPT:42s} {txt.name}\n"
                f"      expected exit={expected}, got exit={rc}\n"
                f"      output: {output or '(empty)'}"
            )

    # --- manifest-driven tests ---
    for script, rel, expected, label in MANIFEST:
        target = FIXTURES / rel
        if not target.exists():
            failures.append(f"MISSING FIXTURE: {target}")
            continue
        rc, output = run(script, target)
        if rc == expected:
            passed += 1
            print(f"PASS  {script:42s} {rel}  [{label}]")
        else:
            failures.append(
                f"FAIL  {script:42s} {rel}  [{label}]\n"
                f"      expected exit={expected}, got exit={rc}\n"
                f"      output: {output or '(empty)'}"
            )

    print()
    print(f"{passed} passed, {len(failures)} failed")
    for f in failures:
        print(f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
