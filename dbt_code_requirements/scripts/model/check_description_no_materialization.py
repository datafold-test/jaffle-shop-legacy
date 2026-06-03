#!/usr/bin/env python3
"""Keep materialization type and migration history out of model descriptions.

Source: clean-code + ADO review (Tomasz Kaczmarek, fdm_product PR #37208,
thread 166385): "Don't insert materialization type in the description — it could
change. Document the current business meaning and grain, not the migration
history."

Scans each model `description` in `_*__models.yml` for materialization-type
words (`ephemeral`, `materialized`/`materialization`, `incremental`) and
migration-history markers (`legacy`, `migration`/`migrated`, `base_model`). A
description should state the model's current business meaning and grain — those
words signal it's documenting how the model is built or where it came from
instead.

Requires `pyyaml` (already pulled in by yamllint).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml required: pip install pyyaml", file=sys.stderr)
    sys.exit(2)

FORBIDDEN = [
    ("materialization type", re.compile(r"\b(ephemeral|materializ\w*|incremental)\b", re.I)),
    ("migration history", re.compile(r"\b(legacy|migrat\w*|base_model)\b", re.I)),
]


def check(file: Path) -> list[str]:
    try:
        doc = yaml.safe_load(file.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{file}: YAML parse error: {e}"]
    if not doc or not isinstance(doc, dict):
        return [f"{file}: empty or non-mapping YAML."]
    hits: list[str] = []
    for model in doc.get("models") or []:
        desc = model.get("description")
        if not isinstance(desc, str):
            continue
        for label, pat in FORBIDDEN:
            m = pat.search(desc)
            if m:
                hits.append(
                    f"{file}: model `{model.get('name', '<unnamed>')}` description "
                    f"mentions {label} (`{m.group(0)}`) — describe the current "
                    f"business meaning and grain, not how it's built or where it "
                    f"came from."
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
