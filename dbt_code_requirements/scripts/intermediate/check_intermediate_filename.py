#!/usr/bin/env python3
"""Validate intermediate-layer filenames. Wiki rules:
- 'int_[entity]s_[verb]s.sql ... Long, clear names'
- Subdirectories under `models/intermediate/` are business groupings.
- Filenames begin with `int_<grouping>...` when nested, or `int_...` at the
  intermediate root (folders are not always required).

Source: intermediate-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/323/040-intermediate-layer
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

INT_NAME = re.compile(r"^int_[a-z0-9_]+\.sql$")


def check(path: Path) -> list[str]:
    parts = path.parts
    try:
        i = parts.index("intermediate")
    except ValueError:
        return []
    rest = parts[i + 1:]
    if not rest:
        return []
    filename = rest[-1]
    if not INT_NAME.match(filename):
        return [f"{path}: intermediate filename must match `int_<...>.sql` "
                f"(lowercase, snake_case, .sql)."]

    if len(rest) == 1:
        # FDM-structure spec requires every intermediate model to live under
        # a `<target>/` subfolder (overrides the wiki's "folders not always
        # required"). Source: fdm-structure (wiki link TBD).
        return [f"{path}: intermediate files must live under "
                f"`models/intermediate/<target>/<file>.sql` — flat files "
                f"directly under `models/intermediate/` are not allowed."]

    grouping = rest[0]
    # Filename must start with `int_<grouping>` followed by a separator.
    if not (filename.startswith(f"int_{grouping}_") or
            filename.startswith(f"int_{grouping}__")):
        return [f"{path}: filename must start with `int_{grouping}` "
                f"(parent directory is `{grouping}/`)."]
    return []


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
