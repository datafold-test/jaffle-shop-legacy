#!/usr/bin/env python3
"""Validate the contents of staging `_<src>__sources.yml` files. Internal rules:
- Each source table has `freshness.warn_after = {count: 25, period: hour}`.
  Inheritance allowed: source-level freshness covers all its tables.
  Both top-level `freshness:` and `config: freshness:` (dbt 1.8+) are accepted.
- Each source table has a `unique` test (column-level `unique`, OR table-level
  `dbt_utils.unique_combination_of_columns`).
- Each source table has at least one column with a `not_null` test.
- Every column declared in the YAML has a `data_type`.

Both `tests:` and `data_tests:` (dbt 1.8+) keys are accepted everywhere.

Source: sources-yml — internal staging-sources spec; wiki link TBD.

Requires `pyyaml` (already installed by `yamllint`).
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml required: pip install pyyaml", file=sys.stderr)
    sys.exit(2)

REQUIRED_COUNT = 25
REQUIRED_PERIOD = "hour"


def _tests(node: dict) -> list:
    """Return tests from either `tests:` (legacy) or `data_tests:` (dbt 1.8+)."""
    return (node.get("tests") or node.get("data_tests")) or []


def _freshness(node: dict) -> dict | None:
    """Return freshness from either top-level or nested under `config:`."""
    if not isinstance(node, dict):
        return None
    f = node.get("freshness")
    if f is not None:
        return f
    cfg = node.get("config")
    if isinstance(cfg, dict):
        return cfg.get("freshness")
    return None


def _has_test(tests: list | None, name: str) -> bool:
    for t in tests or []:
        if t == name:
            return True
        if isinstance(t, dict):
            if name in t:
                return True
            if t.get("name") == name:
                return True
    return False


def _has_table_test(tests: list | None, full_name: str) -> bool:
    for t in tests or []:
        if isinstance(t, dict):
            if full_name in t:
                return True
            if t.get("name") == full_name:
                return True
        elif t == full_name:
            return True
    return False


def check_table(file: Path, src_name: str, table: dict,
                src_freshness: dict | None) -> list[str]:
    tname = table.get("name", "<unnamed>")
    prefix = f"{file}: source `{src_name}` table `{tname}`"
    hits: list[str] = []

    # --- freshness (table-level wins, else source-level) ---
    freshness = _freshness(table) or src_freshness
    if freshness is None:
        hits.append(f"{prefix} — no `freshness` configured (need "
                    f"warn_after: {{count: {REQUIRED_COUNT}, period: {REQUIRED_PERIOD}}}).")
    else:
        warn_after = (freshness.get("warn_after") if isinstance(freshness, dict)
                      else None) or {}
        count = warn_after.get("count")
        period = warn_after.get("period")
        if count != REQUIRED_COUNT or period != REQUIRED_PERIOD:
            hits.append(f"{prefix} — freshness.warn_after must be "
                        f"{{count: {REQUIRED_COUNT}, period: {REQUIRED_PERIOD}}} "
                        f"(got count={count!r}, period={period!r}).")

    columns = table.get("columns") or []
    table_tests = _tests(table)

    # --- unique ---
    has_unique = any(_has_test(_tests(col), "unique") for col in columns)
    if not has_unique:
        has_unique = _has_table_test(table_tests,
                                     "dbt_utils.unique_combination_of_columns")
    if not has_unique:
        hits.append(f"{prefix} — no `unique` test (need column-level `unique` "
                    f"or table-level `dbt_utils.unique_combination_of_columns`).")

    # --- not_null (at least one column) ---
    has_not_null = any(_has_test(_tests(col), "not_null") for col in columns)
    if not has_not_null:
        hits.append(f"{prefix} — no column has a `not_null` test (need at least one).")

    # --- data_type on every column ---
    for col in columns:
        cname = col.get("name", "<unnamed>")
        if not col.get("data_type"):
            hits.append(f"{prefix} column `{cname}` — missing `data_type`.")

    return hits


def check(file: Path) -> list[str]:
    try:
        doc = yaml.safe_load(file.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{file}: YAML parse error: {e}"]
    if not doc or not isinstance(doc, dict):
        return [f"{file}: empty or non-mapping YAML."]
    hits: list[str] = []
    for src in doc.get("sources") or []:
        src_name = src.get("name", "<unnamed>")
        src_freshness = _freshness(src)
        for table in src.get("tables") or []:
            hits.extend(check_table(file, src_name, table, src_freshness))
    return hits


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
