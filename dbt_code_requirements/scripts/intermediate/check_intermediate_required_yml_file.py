#!/usr/bin/env python3
"""For each business grouping under `models/intermediate/`, require the
companion file `_int_<grouping>__models.yml`. Wiki rule (implied by examples):
each intermediate grouping has one models YAML.

Source: intermediate-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/323/040-intermediate-layer

Repo-wide check; pre-commit invokes with `always_run: true`. Optional first
positional arg overrides the search root (default: `models/intermediate`).
"""
from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path("models/intermediate")
    if not root.is_dir():
        return 0
    violations: list[str] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        # Skip placeholder folders that contain no SQL models yet.
        if not any(child.glob("*.sql")):
            continue
        expected = child / f"_int_{child.name}__models.yml"
        if not expected.exists():
            violations.append(f"{expected}: missing required intermediate "
                              f"companion file.")
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
