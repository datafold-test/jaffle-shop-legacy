#!/usr/bin/env python3
"""Fail if a model materialized as table or incremental does not call
edp_utils.add_audit_columns. Wiki rule:
'Always add audit columns for models materialized as table or incremental
using edp_utils.add_audit_columns macro.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects

Materialization is detected from an in-file `{{ config(materialized='table') }}`
or `{{ config(materialized='incremental') }}` block. Defaults set in
dbt_project.yml are not visible here — pre-commit catches the *explicit*
case. CI (dbt_project_evaluator) is the safety net for project-level defaults.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CONFIG_MAT = re.compile(
    r"{{\s*config\s*\([^)]*materialized\s*=\s*['\"](table|incremental)['\"]",
    re.IGNORECASE | re.DOTALL,
)
AUDIT_CALL = re.compile(r"add_audit_columns\s*\(", re.IGNORECASE)


def check(path: Path) -> str | None:
    text = path.read_text(errors="replace")
    m = CONFIG_MAT.search(text)
    if not m:
        return None
    if AUDIT_CALL.search(text):
        return None
    return (f"{path}: materialized={m.group(1)} but no call to "
            f"`edp_utils.add_audit_columns(...)` found.")


def main(argv: list[str]) -> int:
    violations = [v for v in (check(Path(a)) for a in argv) if v]
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
