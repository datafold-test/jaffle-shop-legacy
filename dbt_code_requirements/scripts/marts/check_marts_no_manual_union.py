#!/usr/bin/env python3
"""Flag manual `union all` of multiple `ref()` relations in marts models.
Wiki rule: 'Combining relations: use dbt_utils.union_relations — do not union
manually.'

Source: marts-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer

Heuristic:
  - Skip if `dbt_utils.union_relations` is already in the file.
  - Count `union all` occurrences and `{{ ref(...) }}` calls.
  - If `union all` >= 1 AND `ref()` calls >= 2, flag — the file is plausibly
    combining refs by hand.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

UNION_RELATIONS = re.compile(r"\bdbt_utils\.union_relations\b", re.IGNORECASE)
UNION_ALL = re.compile(r"\bunion\s+all\b", re.IGNORECASE)
REF = re.compile(r"{{\s*ref\s*\(", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    text = strip(path.read_text(errors="replace"))
    if UNION_RELATIONS.search(text):
        return []
    unions = list(UNION_ALL.finditer(text))
    refs = REF.findall(text)
    if unions and len(refs) >= 2:
        line = text.count("\n", 0, unions[0].start()) + 1
        return [f"{path}:{line}: manual `union all` of ref()s in a marts model "
                f"— use `dbt_utils.union_relations(relations=[ref(...), ...])` "
                f"instead."]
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
