#!/usr/bin/env python3
"""Fail if a SQL file uses Snowflake streams. Wiki rule: 'Don't use Snowflake streams.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = [
    re.compile(r"\bcreate\s+(or\s+replace\s+)?stream\b", re.IGNORECASE),
    re.compile(r"\bstream\s+on\s+(table|view)\b", re.IGNORECASE),
    re.compile(r"\bsystem\$stream_[a-z_]+\b", re.IGNORECASE),
    re.compile(r"\bchanges\s*\(\s*information\s*=>", re.IGNORECASE),
]


def check(path: Path) -> list[str]:
    text = path.read_text(errors="replace")
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = re.sub(r"--.*$", "", line)
        stripped = re.sub(r"{#.*?#}", "", stripped)
        for pat in PATTERNS:
            if pat.search(stripped):
                hits.append(f"{path}:{lineno}: forbidden Snowflake stream usage: {line.strip()}")
                break
    return hits


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for arg in argv:
        violations.extend(check(Path(arg)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
