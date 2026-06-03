#!/usr/bin/env python3
"""Fail unless the last statement is `select * from <cte_name>`. Wiki rule:
'The last line of a model should be a select * from your final output CTE.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects

Allows trailing whitespace/comments/semicolon. The `<cte_name>` must be a
bare identifier — `select * from {{ ref(...) }}` violates the rule (refs go
in import CTEs).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

FINAL = re.compile(
    r"select\s+\*\s+from\s+([a-z_][a-z0-9_]*)\s*;?\s*\Z",
    re.IGNORECASE,
)


def strip_trailing(text: str) -> str:
    text = re.sub(r"--[^\n]*\n?", "\n", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text.rstrip()


def check(path: Path) -> str | None:
    text = strip_trailing(path.read_text(errors="replace"))
    if not text:
        return None
    if FINAL.search(text):
        return None
    tail = text.splitlines()[-1] if text.splitlines() else ""
    return f"{path}: last statement must be `select * from <final_cte>` (got: {tail.strip()!r})"


def main(argv: list[str]) -> int:
    violations = [v for v in (check(Path(a)) for a in argv) if v]
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
