#!/usr/bin/env python3
"""Forbid `select *` inside an import CTE.

Tomasz rule ("Requirements discussion Datafold with Tomasz"): `select *` is
only OK when *all* source columns are genuinely needed. Default to listing
the specific columns. The easy-to-enforce form is: no `select *` in any
import CTE.

Source: sources-yml — internal spec from the Datafold/Tomasz discussion;
wiki link TBD.

Definition: an import CTE is a top-level CTE in the `with` block whose body
contains `{{ source(...) }}` or `{{ ref(...) }}`. Transformation CTEs and
the terminal `select * from <final_cte>` (mandated separately by
`check_select_star_final.py`) are not affected.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REF_OR_SOURCE = re.compile(r"{{\s*(ref|source)\s*\(", re.IGNORECASE)
WITH_KW = re.compile(r"\bwith\b", re.IGNORECASE)
CTE_HEADER = re.compile(r"([a-z_][a-z0-9_]*)\s+as\s*\(", re.IGNORECASE)
# `\bselect\s+\*` matches `select *` and `select *,` but not `select count(*)`.
SELECT_STAR = re.compile(r"\bselect\s+\*", re.IGNORECASE)


def _strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def _parse_ctes(text: str) -> list[tuple[str, int, int]]:
    """Return [(name, body_start, body_end), ...] for each top-level CTE."""
    out: list[tuple[str, int, int]] = []
    m = WITH_KW.search(text)
    if not m:
        return out
    pos = m.end()
    n = len(text)
    while pos < n:
        while pos < n and text[pos].isspace():
            pos += 1
        cte = CTE_HEADER.match(text, pos)
        if not cte:
            return out
        name = cte.group(1)
        body_start = cte.end()
        depth = 1
        i = body_start
        while i < n and depth:
            c = text[i]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            i += 1
        out.append((name, body_start, i - 1))
        pos = i
        while pos < n and text[pos].isspace():
            pos += 1
        if pos < n and text[pos] == ",":
            pos += 1
            continue
        return out
    return out


def check(path: Path) -> list[str]:
    text = _strip(path.read_text(errors="replace"))
    hits = []
    for name, start, end in _parse_ctes(text):
        body = text[start:end]
        if not REF_OR_SOURCE.search(body):
            continue  # transformation CTE
        for m in SELECT_STAR.finditer(body):
            line = text.count("\n", 0, start + m.start()) + 1
            hits.append(f"{path}:{line}: import CTE `{name}` uses `select *` — "
                        f"list the specific columns you need.")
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
