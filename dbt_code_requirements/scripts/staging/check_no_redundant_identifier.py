#!/usr/bin/env python3
"""Flag a redundant `identifier` on a source table.

Source: sources-yml + ADO review (Tomasz Kaczmarek, fdm_product PR #37208,
thread 166357): "`identifier` attribute is not needed when we have proper db
name as table name. It could be deleted."

dbt's `identifier` only earns its keep when the warehouse object name differs
from the dbt `name`. When `identifier` is just the `name` in a different case
(Snowflake is case-insensitive), it's noise — delete it. This flags every
source table whose `identifier` equals its `name` case-insensitively.

Requires `pyyaml` (already pulled in by yamllint).
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml required: pip install pyyaml", file=sys.stderr)
    sys.exit(2)


def check(file: Path) -> list[str]:
    try:
        doc = yaml.safe_load(file.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{file}: YAML parse error: {e}"]
    if not doc or not isinstance(doc, dict):
        return [f"{file}: empty or non-mapping YAML."]
    hits: list[str] = []
    for src in doc.get("sources") or []:
        src_name = src.get("name", "<unnamed>")
        for table in src.get("tables") or []:
            name = table.get("name")
            ident = table.get("identifier")
            if (isinstance(name, str) and isinstance(ident, str)
                    and ident.lower() == name.lower()):
                hits.append(
                    f"{file}: source `{src_name}` table `{name}` — redundant "
                    f"`identifier: {ident}` (equals the table name; delete it)."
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
