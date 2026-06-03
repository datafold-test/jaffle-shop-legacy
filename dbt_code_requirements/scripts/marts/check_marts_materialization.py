#!/usr/bin/env python3
"""Forbid `materialized='view'` / `materialized='ephemeral'` in marts models.
Wiki rule: 'MUST: Materialized as tables or incremental models. ...
table by default. Incremental only when needed for performance.'

Exception: `rpt_*` presentation/reporting models (built on top of a
`dim_`/`fct_` mart for case-sensitive reporting columns) are materialized as
**views** by design — they are skipped here.

Source: marts-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_MAT = re.compile(
    r"{{\s*config\s*\([^)]*materialized\s*=\s*['\"](view|ephemeral)['\"]",
    re.IGNORECASE | re.DOTALL,
)


def check(path: Path) -> list[str]:
    # rpt_ reporting-layer models are views by design — exempt.
    if path.name.startswith("rpt_"):
        return []
    text = path.read_text(errors="replace")
    m = FORBIDDEN_MAT.search(text)
    if not m:
        return []
    return [f"{path}: marts models must be `table` (default) or `incremental`; "
            f"this file overrides to `{m.group(1)}`."]


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
