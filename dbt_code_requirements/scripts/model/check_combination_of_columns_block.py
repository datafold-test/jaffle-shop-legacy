#!/usr/bin/env python3
"""Require `combination_of_columns` to be a block list, not an inline flow seq.

Source: sources-yml + ADO review (Tomasz Kaczmarek, fdm_product PR #37208,
thread 166364): reformat
    combination_of_columns: [product_num, sales_org_cd, dist_channel_cd]
to
    combination_of_columns:
      - product_num
      - sales_org_cd
      - dist_channel_cd

This is a raw-text check (YAML flow vs block style is lost once parsed), scoped
to the one key Tomasz called out — a blanket "no flow sequences" rule would also
reject the accepted `data_tests: [not_null]` shorthand.

Enforceable because the repo's YAML auto-fixer (`format-yaml`, ruamel
round-trip) preserves the author's block/flow choice — block lists survive.
(yamlfix, the previous formatter, collapsed them, which is why this couldn't be
gated before.)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

INLINE = re.compile(r"combination_of_columns:\s*\[")


def check(file: Path) -> list[str]:
    hits: list[str] = []
    for i, line in enumerate(file.read_text(errors="replace").splitlines(), 1):
        if INLINE.search(line):
            hits.append(
                f"{file}:{i}: `combination_of_columns` must be a block list "
                f"(one `- column` per line), not an inline `[...]` flow sequence."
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
