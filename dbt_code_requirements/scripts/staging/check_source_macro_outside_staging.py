#!/usr/bin/env python3
"""Fail if `{{ source(...) }}` appears in any file outside `models/staging/`.
Wiki rule: 'Staging models are the only place we'll use the source macro.'

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

The pre-commit hook is wired to skip `models/staging/` via `exclude:`. Any
file this script receives is therefore expected to be outside staging — if it
references `source()`, that is a violation.

Exception: dbt **snapshots** are built on `source()` relations by design
(snapshots-type2-dims wiki: "Snapshots should be created on top of `source()`
relations"). Files under a `snapshots/` directory are therefore skipped.

Source: snapshots — 080 Snapshots / SCD type-2 (Ecolab dbt Onboarding Wiki)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SOURCE_MACRO = re.compile(r"{{\s*source\s*\(", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    # Snapshots are built on source() by design — exempt anything under a
    # `snapshots/` directory.
    if "snapshots" in path.parts:
        return []
    text = strip(path.read_text(errors="replace"))
    hits = []
    for m in SOURCE_MACRO.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        hits.append(f"{path}:{line}: `{{{{ source(...) }}}}` is only allowed in "
                    f"`models/staging/**`. Reference a staging model with "
                    f"`{{{{ ref('stg_...') }}}}` instead.")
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
