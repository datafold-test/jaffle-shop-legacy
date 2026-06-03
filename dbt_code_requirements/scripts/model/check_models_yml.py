#!/usr/bin/env python3
"""Validate the contents of `_*__models.yml` files across all model layers.
Internal rule (Datafold/Tomasz discussion): same minimum tests as sources —

  - A `unique` test per model (column-level `unique`, or table-level
    `dbt_utils.unique_combination_of_columns`).
  - At least one column with a `not_null` test.
  - Every column declared in the YAML has `data_type`.

Source: sources-yml — same internal spec as `_<src>__sources.yml`; wiki link TBD.

Both the `tests:` and `data_tests:` keys (dbt 1.8+) are supported.
Requires `pyyaml` (already pulled in by yamllint).
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml required: pip install pyyaml", file=sys.stderr)
    sys.exit(2)


def _tests(node: dict) -> list:
    return (node.get("tests") or node.get("data_tests")) or []


def _has_test(tests: list, name: str) -> bool:
    for t in tests:
        if t == name:
            return True
        if isinstance(t, dict):
            if name in t:
                return True
            if t.get("name") == name:
                return True
    return False


def _has_table_test(tests: list, full_name: str) -> bool:
    for t in tests:
        if isinstance(t, dict):
            if full_name in t:
                return True
            if t.get("name") == full_name:
                return True
        elif t == full_name:
            return True
    return False


def check_model(file: Path, model: dict) -> list[str]:
    name = model.get("name", "<unnamed>")
    prefix = f"{file}: model `{name}`"
    hits: list[str] = []
    columns = model.get("columns") or []
    model_tests = _tests(model)

    has_unique = any(_has_test(_tests(c), "unique") for c in columns)
    if not has_unique:
        has_unique = _has_table_test(model_tests,
                                     "dbt_utils.unique_combination_of_columns")
    if not has_unique:
        hits.append(f"{prefix} — no `unique` test (column-level or table-level "
                    f"`dbt_utils.unique_combination_of_columns`).")

    has_not_null = any(_has_test(_tests(c), "not_null") for c in columns)
    if not has_not_null:
        hits.append(f"{prefix} — no column has a `not_null` test "
                    f"(need at least one).")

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
    for model in doc.get("models") or []:
        hits.extend(check_model(file, model))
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
