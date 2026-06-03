#!/usr/bin/env python3
"""Fail on bare `union` (must be `union all`). Wiki rule:
'Prefer union all to union unless you explicitly want to remove duplicates.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# match `union` NOT followed by `all` or `distinct`
BARE_UNION = re.compile(r"\bunion\b(?!\s+(all|distinct)\b)", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    text = strip(path.read_text(errors="replace"))
    hits = []
    for m in BARE_UNION.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        hits.append(f"{path}:{line}: bare `union` — use `union all` (or `union distinct` if intentional).")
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
