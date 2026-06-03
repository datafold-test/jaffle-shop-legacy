#!/usr/bin/env python3
"""Validate staging-layer filenames and directory layout. Wiki rules:
- '✅ stg_[source]__[entity]s.sql ... double underscore between source and entity'
- Folder structure: models/staging/<source_system>/[base/]?<file>.sql
- Base models live under base/ and use `base_<source>__<entity>.sql`

Source: staging-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/322/030-staging-layer

Plural-entity enforcement is intentionally skipped: the wiki examples themselves
mix plural and singular (e.g. `stg_ebs__division_text.sql`).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

STG_NAME = re.compile(r"^stg_([a-z0-9]+)__([a-z0-9_]+)\.sql$")
BASE_NAME = re.compile(r"^base_([a-z0-9]+)__([a-z0-9_]+)\.sql$")

# Folder names known to violate "group by source system, not by domain/loader"
FORBIDDEN_DIRS = {
    "marketing", "finance", "sales", "operations", "hr",
    "fivetran", "airbyte", "sap_data_services", "stitch",
}


def check(path: Path) -> list[str]:
    parts = path.parts
    try:
        i = parts.index("staging")
    except ValueError:
        return []  # not a staging file; nothing to check
    rest = parts[i + 1:]
    if len(rest) < 2:
        return [f"{path}: staging file must live under "
                f"`models/staging/<source_system>/[base/]?<file>.sql`."]
    source_dir = rest[0]
    in_base = len(rest) >= 3 and rest[-2] == "base"
    filename = rest[-1]

    hits = []
    if source_dir in FORBIDDEN_DIRS:
        hits.append(f"{path}: subfolder `{source_dir}/` looks like a business "
                    f"domain or loader name; staging must be grouped by source system "
                    f"(e.g. `ebs/`, `nsap/`, `manual/`).")

    if in_base:
        m = BASE_NAME.match(filename)
        if not m:
            hits.append(f"{path}: base-model filename must match "
                        f"`base_<source>__<entity>.sql`.")
            return hits
        fname_source = m.group(1)
    else:
        m = STG_NAME.match(filename)
        if not m:
            hits.append(f"{path}: staging filename must match "
                        f"`stg_<source>__<entity>.sql` (note the double underscore).")
            return hits
        fname_source = m.group(1)

    if fname_source != source_dir:
        hits.append(f"{path}: filename source `{fname_source}` does not match "
                    f"parent directory `{source_dir}/`.")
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
