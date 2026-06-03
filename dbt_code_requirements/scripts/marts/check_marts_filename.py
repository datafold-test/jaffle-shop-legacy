#!/usr/bin/env python3
"""Validate marts-layer filenames. Wiki rules:
- 'Prefix your models appropriately with fct_ or dim_.'
- 'Naming: dim_… for dimensions, fct_… for facts (replacing legacy
  _DIM_G / _FACT_G convention).'
- Presentation/reporting layer: a model built on top of a `dim_`/`fct_` mart
  for case-sensitive (camelCase) reporting columns is prefixed `rpt_` and
  materialized as a view (see check_marts_materialization.py).

Source: marts-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

VALID = re.compile(r"^(dim|fct|rpt)_[a-z0-9_]+\.sql$")
LEGACY = re.compile(r"_(dim|fact)_g\b", re.IGNORECASE)


def check(path: Path) -> list[str]:
    name = path.name
    hits = []

    # FDM-structure spec: no subfolders under `models/marts/`. Every dim/fact
    # is a single .sql directly in `marts/`. Source: fdm-structure.
    parts = path.parts
    if "marts" in parts:
        i = parts.index("marts")
        rest = parts[i + 1:]
        if len(rest) > 1:
            hits.append(f"{path}: marts files must live directly in "
                        f"`models/marts/` — subfolders are not allowed.")

    if not VALID.match(name):
        hits.append(f"{path}: marts filename must start with `dim_`, `fct_`, "
                    f"or `rpt_` (got {name!r}).")
    if LEGACY.search(name):
        hits.append(f"{path}: legacy `_DIM_G` / `_FACT_G` suffix is forbidden; "
                    f"use the `dim_<name>` / `fct_<name>` convention.")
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
