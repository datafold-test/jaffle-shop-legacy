#!/usr/bin/env python3
"""Round-trip YAML formatter (ruamel) — a yamlfix replacement.

Unlike yamlfix it PRESERVES the author's block/flow choice, so a block
`combination_of_columns` list survives (ADO 166364) while `data_tests:
[not_null]` stays inline. Otherwise it reproduces yamlfix's output: 2-space
indent (sequences offset 2), preserved quotes, a leading `---`, and plain
scalars wrapped at ruamel's width 80 (the same width yamlfix used — so existing
files are left byte-for-byte unchanged apart from intentional block-list
conversions). Pure Python (ruamel only).
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

from ruamel.yaml import YAML


def format_text(text: str) -> str:
    y = YAML()
    y.indent(mapping=2, sequence=4, offset=2)
    y.preserve_quotes = True
    y.explicit_start = True
    y.width = 80
    buf = io.StringIO()
    y.dump(y.load(text), buf)
    return buf.getvalue()


def main(argv: list[str]) -> int:
    changed = 0
    for a in argv:
        p = Path(a)
        before = p.read_text()
        after = format_text(before)
        if after != before:
            p.write_text(after)
            changed += 1
            print(f"reformatted {p}", file=sys.stderr)
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
