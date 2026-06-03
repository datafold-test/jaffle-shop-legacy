#!/usr/bin/env python3
"""For each source-system folder under `models/staging/`, require the three
companion files: `_<source>__docs.md`, `_<source>__models.yml`, `_<source>__sources.yml`.

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

This is a repo-wide check (not per-file), so the pre-commit hook is wired
with `always_run: true` and `pass_filenames: false`. Optionally pass a single
positional arg to override the search root (default: `models/staging`).
"""
from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_SUFFIXES = ("__docs.md", "__models.yml", "__sources.yml")


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path("models/staging")
    if not root.is_dir():
        return 0  # nothing to check; staging may not exist yet
    violations: list[str] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        if child.name.startswith("."):
            continue
        for suffix in REQUIRED_SUFFIXES:
            expected = child / f"_{child.name}{suffix}"
            if not expected.exists():
                violations.append(f"{expected}: missing required staging "
                                  f"companion file.")
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
