#!/usr/bin/env python3
"""Fail if `{{ ref(...) }}` or `{{ source(...) }}` appears outside an import CTE
at the top of the file. Wiki rule:
'All {{ ref(...) }} statements should be placed in CTEs at the top of the file.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects

Algorithm:
  1. Parse top-level CTEs: find `with`, then walk `<name> as ( ... )` blocks
     separated by commas using a paren tracker.
  2. For each ref/source, determine which CTE it lives in (if any).
  3. Inside a CTE, compute the paren depth from the CTE's opening paren to the
     ref. Depth > 0 means it is inside a nested subquery → violation.
  4. A ref outside any CTE (i.e. in the model body) → violation.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REF_OR_SOURCE = re.compile(r"{{\s*(ref|source)\s*\(", re.IGNORECASE)
WITH_KW = re.compile(r"\bwith\b", re.IGNORECASE)
CTE_HEADER = re.compile(r"([a-z_][a-z0-9_]*)\s+as\s*\(", re.IGNORECASE)


def strip_comments(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def parse_ctes(text: str) -> list[tuple[str, int, int]]:
    """Return [(name, body_start, body_end), ...] for each top-level CTE.

    `body_start` is the offset immediately *after* the opening `(`.
    `body_end` is the offset of the matching `)`.
    """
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
        body_end = i - 1
        out.append((name, body_start, body_end))
        pos = i
        while pos < n and text[pos].isspace():
            pos += 1
        if pos < n and text[pos] == ",":
            pos += 1
            continue
        return out
    return out


def paren_depth(text: str, start: int, end: int) -> int:
    depth = 0
    for c in text[start:end]:
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
    return depth


def check(path: Path) -> list[str]:
    raw = path.read_text(errors="replace")
    text = strip_comments(raw)
    ctes = parse_ctes(text)
    hits = []
    for m in REF_OR_SOURCE.finditer(text):
        pos = m.start()
        line = text.count("\n", 0, pos) + 1
        kind = m.group(1)
        cte = next(((n, s, e) for (n, s, e) in ctes if s <= pos < e), None)
        if cte is None:
            hits.append(
                f"{path}:{line}: `{{{{ {kind}(...) }}}}` appears outside any "
                f"top-of-file CTE — move it into an import CTE."
            )
            continue
        name, body_start, _ = cte
        if paren_depth(text, body_start, pos) > 0:
            hits.append(
                f"{path}:{line}: `{{{{ {kind}(...) }}}}` is inside a subquery "
                f"within CTE `{name}` — import CTEs must contain the ref "
                f"directly, not nested."
            )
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
