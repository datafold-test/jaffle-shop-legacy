#!/usr/bin/env python3
"""Forbid joins in staging models that pull directly from source. Wiki rule:
'Joins are usually discouraged here due to duplicated computation and complex
dependencies, though rare exceptions exist (base models).'

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

A `stg_*.sql` file is allowed to join only when it composes base models
(uses `ref('base_...')` and no `source()`).  `base_*.sql` files may never join.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SOURCE = re.compile(r"{{\s*source\s*\(", re.IGNORECASE)
REF = re.compile(r"{{\s*ref\s*\(\s*['\"]([^'\"]+)['\"]", re.IGNORECASE)
JOIN = re.compile(r"\bjoin\b", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    name = path.name
    text = strip(path.read_text(errors="replace"))
    has_source = bool(SOURCE.search(text))
    refs = REF.findall(text)
    only_base_refs = bool(refs) and all(r.startswith("base_") for r in refs)
    joins = list(JOIN.finditer(text))
    if not joins:
        return []

    if name.startswith("base_"):
        line = text.count("\n", 0, joins[0].start()) + 1
        return [f"{path}:{line}: `join` in a base model is not allowed "
                f"(base models do non-join transformations; union instead)."]
    if name.startswith("stg_"):
        if has_source:
            line = text.count("\n", 0, joins[0].start()) + 1
            return [f"{path}:{line}: `join` in a staging model that uses "
                    f"`source()` directly is not allowed. Build base models "
                    f"under `base/` and join them in this stg model instead."]
        if not only_base_refs:
            line = text.count("\n", 0, joins[0].start()) + 1
            return [f"{path}:{line}: `join` only allowed when composing "
                    f"`ref('base_...')` models."]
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
