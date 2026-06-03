#!/usr/bin/env python3
"""Forbid aggregations in staging models. Wiki rule:
'We avoid grouping in staging models to preserve raw data granularity.'

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = [
    ("group by", re.compile(r"\bgroup\s+by\b", re.IGNORECASE)),
    ("having",   re.compile(r"\bhaving\b", re.IGNORECASE)),
    ("sum(",     re.compile(r"\bsum\s*\(", re.IGNORECASE)),
    ("count(",   re.compile(r"\bcount\s*\(", re.IGNORECASE)),
    ("avg(",     re.compile(r"\bavg\s*\(", re.IGNORECASE)),
    ("min(",     re.compile(r"\bmin\s*\(", re.IGNORECASE)),
    ("max(",     re.compile(r"\bmax\s*\(", re.IGNORECASE)),
]


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    text = strip(path.read_text(errors="replace"))
    hits = []
    for label, pat in PATTERNS:
        for m in pat.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: staging models must not aggregate "
                        f"(found `{label}`). Aggregations belong downstream.")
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
