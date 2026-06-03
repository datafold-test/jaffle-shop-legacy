#!/usr/bin/env python3
"""Forbid `materialized='table'` / `materialized='incremental'` in staging models.
Wiki rule: 'Staging models are materialized as views ... ensures downstream
models always access fresh data and avoids wasting warehouse storage.'

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

The repo-wide default should be set in `dbt_project.yml`:

    models:
      <project>:
        staging:
          +materialized: view

Individual staging files overriding that default are flagged here.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CONFIG_MAT = re.compile(
    r"{{\s*config\s*\([^)]*materialized\s*=\s*['\"](table|incremental|ephemeral)['\"]",
    re.IGNORECASE | re.DOTALL,
)


def check(path: Path) -> list[str]:
    text = path.read_text(errors="replace")
    m = CONFIG_MAT.search(text)
    if not m:
        return []
    return [f"{path}: staging models must be materialized as `view`; "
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
