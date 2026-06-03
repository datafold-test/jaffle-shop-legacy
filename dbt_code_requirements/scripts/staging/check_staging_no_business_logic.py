#!/usr/bin/env python3
"""Fail if a staging model contains `where` or `case when`. Wiki rule:
'In staging models, select all columns from the source and don't filter data
with business logic.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects

Renaming via `as`, casting, and trimming are still allowed — only `where` /
`case when` are flagged.

# =======================================================================
# DISABLED — kept for reference, not wired into .pre-commit-config.yaml.
#
# The clean-code wiki text is more conservative than current practice. The
# `staging-layer` page (and a refining conversation with Tomasz) allow:
#   - `where` for dropping invalid rows / restricting to a relevant subset
#   - `case when` for bucketing source values into categories
#
# This script flags both indiscriminately, so on a real codebase it fires
# on legitimate filtering and the signal gets lost. Business logic that
# truly doesn't belong in staging almost always manifests as a join or
# aggregation, which `check_staging_no_joins.py` and
# `check_staging_no_aggregations.py` already catch. The "no business logic
# in staging" principle stays in REQUIREMENTS.md as a reviewer concern.
#
# Re-enable only if we find a narrower formulation that doesn't false-fire.
# =======================================================================
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

WHERE = re.compile(r"\bwhere\b", re.IGNORECASE)
CASE = re.compile(r"\bcase\s+when\b", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    text = strip(path.read_text(errors="replace"))
    hits = []
    for label, pat in (("where", WHERE), ("case when", CASE)):
        for m in pat.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: staging model contains `{label}` — "
                        f"move business logic to intermediate/mart layer.")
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
