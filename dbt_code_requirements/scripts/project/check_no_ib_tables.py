#!/usr/bin/env python3
"""Hard constraint: `ib_` tables (integration-base layer) must NOT appear in
dbt as sources or targets.

Source: base-model-migration — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Projects%20Wiki/328/01_base_model_migration

Detection by file type:

  *.sql files
    - Filename starts with `ib_` → model would materialize an `ib_` target table.
    - `{{ source('<schema>', 'ib_*') }}` → references an `ib_` source table.
    - `{{ config(alias='ib_*') }}` → overrides the model output name to `ib_*`.

  `_*__sources.yml` files
    - `tables: - name: ib_*` → declares an `ib_` source table.
    - `sources: - name: ib_*` → declares a source whose name is `ib_`.

The check is case-insensitive (`ib_`, `IB_`, `Ib_` all match).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None  # only needed for YAML inputs

IB_PREFIX = re.compile(r"^ib_", re.IGNORECASE)

SOURCE_CALL = re.compile(
    r"{{\s*source\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
ALIAS_CONFIG = re.compile(
    r"{{\s*config\s*\([^)]*\balias\s*=\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE | re.DOTALL,
)


def _strip(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def check_sql(path: Path) -> list[str]:
    hits: list[str] = []
    name = path.name
    if IB_PREFIX.match(name):
        hits.append(f"{path}: model filename starts with `ib_` — `ib_` tables "
                    f"must not be migrated as dbt targets.")

    raw = path.read_text(errors="replace")
    text = _strip(raw)

    for m in SOURCE_CALL.finditer(text):
        table = m.group(2)
        if IB_PREFIX.match(table):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: `{{{{ source('{m.group(1)}', '{table}') }}}}` "
                        f"— `ib_` tables must not be migrated as dbt sources.")

    for m in ALIAS_CONFIG.finditer(text):
        alias = m.group(1)
        if IB_PREFIX.match(alias):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: `config(alias='{alias}')` would create "
                        f"an `ib_` target table — forbidden.")
    return hits


def check_yaml(path: Path) -> list[str]:
    if yaml is None:
        return [f"{path}: pyyaml required to inspect source YAML."]
    try:
        doc = yaml.safe_load(path.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{path}: YAML parse error: {e}"]
    if not isinstance(doc, dict):
        return []
    hits: list[str] = []
    for src in doc.get("sources") or []:
        src_name = src.get("name", "")
        if isinstance(src_name, str) and IB_PREFIX.match(src_name):
            hits.append(f"{path}: source `{src_name}` — names starting with "
                        f"`ib_` are forbidden.")
        for tbl in src.get("tables") or []:
            tname = tbl.get("name", "")
            if isinstance(tname, str) and IB_PREFIX.match(tname):
                hits.append(f"{path}: source `{src_name}` table `{tname}` — "
                            f"`ib_` source tables are forbidden.")
    return hits


def check(path: Path) -> list[str]:
    if path.suffix.lower() == ".sql":
        return check_sql(path)
    if path.suffix.lower() in (".yml", ".yaml"):
        return check_yaml(path)
    return []


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
