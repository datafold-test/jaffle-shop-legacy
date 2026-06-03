#!/usr/bin/env python3
"""Require `models/marts/_marts__models.yml` to exist when any marts models do.

Source: sources-yml (models-side rule, same spec) / fdm-structure.

Repo-wide check; pre-commit invokes with `always_run: true` and
`pass_filenames: false`. Optional first positional arg overrides the search
root (default: `models/marts`).
"""
from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path("models/marts")
    if not root.is_dir():
        return 0
    sql_files = [p for p in root.glob("*.sql") if not p.name.startswith(".")]
    if not sql_files:
        return 0  # no marts models yet, no YAML needed
    expected = root / "_marts__models.yml"
    if expected.exists():
        return 0
    print(f"{expected}: missing required marts models YAML "
          f"({len(sql_files)} marts SQL file(s) present).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
