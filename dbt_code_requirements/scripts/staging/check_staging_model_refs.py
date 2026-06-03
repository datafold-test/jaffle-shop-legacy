#!/usr/bin/env python3
"""Validate source/ref usage in staging models. Wiki rules:
- 'Staging models should have a 1-to-1 relationship to our source tables.'
- 'Staging models are the only place we'll use the source macro.'
- 'Use base models when joins are needed ... use staging models to join the
  necessary base models.'

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

Valid patterns:

  stg_<src>__<entity>.sql:
    EITHER  exactly one `source()` call AND zero `ref()` calls
    OR      zero `source()` calls AND only `ref('base_...')` calls

  base_<src>__<entity>.sql:
    one or more `source()` calls AND zero `ref()` calls (unions allowed)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SOURCE = re.compile(r"{{\s*source\s*\(", re.IGNORECASE)
# capture the ref target (first arg, stripped of quotes)
REF = re.compile(r"{{\s*ref\s*\(\s*['\"]([^'\"]+)['\"]", re.IGNORECASE)


def strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check(path: Path) -> list[str]:
    name = path.name
    raw = path.read_text(errors="replace")
    if "TODO(translation):" in raw:
        return []  # placeholder body — translation goal authors the real source/ref
    text = strip(raw)
    sources = SOURCE.findall(text)
    refs = REF.findall(text)
    base_refs = [r for r in refs if r.startswith("base_")]
    non_base_refs = [r for r in refs if not r.startswith("base_")]

    hits = []
    if name.startswith("stg_"):
        if sources and refs:
            hits.append(f"{path}: staging model mixes `source()` with `ref()` "
                        f"— pick one pattern (one source, or only base refs).")
        elif sources:
            if len(sources) > 1:
                hits.append(f"{path}: staging model has {len(sources)} "
                            f"`source()` calls; must be exactly 1 (1-to-1 with source table).")
        elif refs:
            if non_base_refs:
                hits.append(f"{path}: staging model references non-base models "
                            f"{non_base_refs!r}; only `ref('base_...')` is allowed.")
        else:
            hits.append(f"{path}: staging model has no `source()` or `ref()` call.")
    elif name.startswith("base_"):
        if refs:
            hits.append(f"{path}: base model must not use `ref()` "
                        f"(found {refs!r}); base models pull directly from sources.")
        if not sources:
            hits.append(f"{path}: base model has no `source()` call.")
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
