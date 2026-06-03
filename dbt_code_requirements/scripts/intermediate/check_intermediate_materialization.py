#!/usr/bin/env python3
"""Forbid `materialized='table'` / `materialized='incremental'` in intermediate
models. Wiki rule:
'intermediate models MUST be materialized ephemerally, except the last model
in the chain, which MUST be a view.'

Source: intermediate-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/323/040-intermediate-layer

We allow `ephemeral` and `view` (the wiki's two permitted choices) and reject
`table` / `incremental`. Identifying which model is "last in the chain"
requires the DAG and is out of scope here — the dbt_project_evaluator CI gate
is responsible for chain-level rules.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_MAT = re.compile(
    r"{{\s*config\s*\([^)]*materialized\s*=\s*['\"](table|incremental)['\"]",
    re.IGNORECASE | re.DOTALL,
)


def check(path: Path) -> list[str]:
    text = path.read_text(errors="replace")
    m = FORBIDDEN_MAT.search(text)
    if not m:
        return []
    return [f"{path}: intermediate models must be `ephemeral` (default) or "
            f"`view` (last in chain); this file overrides to `{m.group(1)}`."]


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
