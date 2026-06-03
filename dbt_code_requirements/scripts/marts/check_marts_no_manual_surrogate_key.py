#!/usr/bin/env python3
"""Forbid hand-rolled surrogate keys in marts. Wiki rule:
'Hashed surrogate key via dbt_utils.generate_surrogate_key on the natural key.'

Source: marts-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer

Approach:
  1. Mask out comments (preserving newlines & length for accurate line numbers).
  2. Mask out balanced `dbt_utils.generate_surrogate_key(...)` blocks the same way.
  3. Any remaining `md5(`, `sha1(`, `sha2(`, `sha2_binary(` or `hash(` in the
     file is a manual hash → fail.

Scoped to `models/marts/` via the pre-commit hook's `files:` filter, which
keeps false-positive rate low: audit columns (`aud_primary_key_md5_value` etc.)
live in staging, and legacy SHA2_BINARY CDC patterns are in migration source
SQL, not in dbt marts code.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

GSK = re.compile(r"dbt_utils\.generate_surrogate_key\s*\(", re.IGNORECASE)
HASH_FUNC = re.compile(r"\b(md5|sha1|sha2|sha2_binary|hash)\s*\(", re.IGNORECASE)
LINE_COMMENT = re.compile(r"--[^\n]*")
BLOCK_COMMENT_SQL = re.compile(r"/\*.*?\*/", re.DOTALL)
BLOCK_COMMENT_JINJA = re.compile(r"{#.*?#}", re.DOTALL)


def _blank_keep_newlines(s: str) -> str:
    return "".join("\n" if c == "\n" else " " for c in s)


def mask_comments(text: str) -> str:
    text = LINE_COMMENT.sub(lambda m: _blank_keep_newlines(m.group(0)), text)
    text = BLOCK_COMMENT_SQL.sub(lambda m: _blank_keep_newlines(m.group(0)), text)
    text = BLOCK_COMMENT_JINJA.sub(lambda m: _blank_keep_newlines(m.group(0)), text)
    return text


def mask_gsk_calls(text: str) -> str:
    out = list(text)
    n = len(text)
    for m in list(GSK.finditer(text)):
        start = m.start()
        j = m.end()
        depth = 1
        while j < n and depth:
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            j += 1
        for k in range(start, j):
            if out[k] != "\n":
                out[k] = " "
    return "".join(out)


def check(path: Path) -> list[str]:
    text = path.read_text(errors="replace")
    masked = mask_gsk_calls(mask_comments(text))
    hits = []
    for m in HASH_FUNC.finditer(masked):
        line = text.count("\n", 0, m.start()) + 1
        func = m.group(1).lower()
        hits.append(f"{path}:{line}: hand-rolled `{func}(...)` in a marts model "
                    f"— use `dbt_utils.generate_surrogate_key([...])` instead.")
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
