#!/usr/bin/env python3
"""Require every `data_type` in a YAML companion to be lowercase.

Source: sources-yml + ADO review (Tomasz Kaczmarek, fdm_product PR #37208,
thread 166358): "Make data types lowercase."

Applies to every column `data_type` in `_*__sources.yml` (under
`sources[].tables[].columns[]`) and `_*__models.yml` (under
`models[].columns[]`). `NUMBER(10,0)` → `number(10,0)`, `VARCHAR(4)` →
`varchar(4)`, etc.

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


def _check_columns(file: Path, owner: str, columns: list, hits: list[str]) -> None:
    for col in columns or []:
        if not isinstance(col, dict):
            continue
        dt = col.get("data_type")
        if isinstance(dt, str) and dt != dt.lower():
            hits.append(
                f"{file}: {owner} column `{col.get('name', '<unnamed>')}` — "
                f"`data_type: {dt}` must be lowercase (`{dt.lower()}`)."
            )


def check(file: Path) -> list[str]:
    try:
        doc = yaml.safe_load(file.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{file}: YAML parse error: {e}"]
    if not doc or not isinstance(doc, dict):
        return [f"{file}: empty or non-mapping YAML."]
    hits: list[str] = []
    for src in doc.get("sources") or []:
        for table in src.get("tables") or []:
            _check_columns(file, f"source table `{table.get('name', '<unnamed>')}`",
                           table.get("columns"), hits)
    for model in doc.get("models") or []:
        _check_columns(file, f"model `{model.get('name', '<unnamed>')}`",
                       model.get("columns"), hits)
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
