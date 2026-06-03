#!/usr/bin/env python3
"""Hard constraint: technical-layer tables (`_STM`, `_STAGE`, `_TEMP`, `_KEY_MAP`)
must NOT appear in dbt as sources or targets. They are excluded from migration
and slated for decommissioning.

Sources:
  - clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects
    ('Don't build technical tables (_KEY_MAP, _STAGE, _TEMP). We will use hashed surrogate keys.')
  - base-model-migration — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Projects%20Wiki/328/01_base_model_migration
    (Hard constraint — also adds `_STM`.)

Detection by file type:

  *.sql files
    - Filename ends with `_stm.sql`, `_stage.sql`, `_temp.sql`, `_key_map.sql`.
    - `{{ source('<schema>', '*_stm') }}` etc.
    - `{{ config(alias='*_stm') }}` etc.

  `_*__sources.yml` files
    - `tables: - name: *_stm` etc.

Case-insensitive.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

# Suffix patterns, case-insensitive. The matcher walks the raw identifier
# (no extension) and the `re.IGNORECASE` flag handles `_STM` vs `_stm`.
FORBIDDEN_SUFFIXES = ("_stm", "_stage", "_temp", "_key_map")
SUFFIX_RE = re.compile(
    r"_(stm|stage|temp|key_map)\b",
    re.IGNORECASE,
)
FILENAME_RE = re.compile(
    r"_(stm|stage|temp|key_map)\.sql$",
    re.IGNORECASE,
)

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


def _has_forbidden_suffix(identifier: str) -> bool:
    return SUFFIX_RE.search(identifier) is not None


def check_sql(path: Path) -> list[str]:
    hits: list[str] = []
    if FILENAME_RE.search(path.name):
        hits.append(f"{path}: model filename ends in a forbidden technical "
                    f"suffix ({', '.join(FORBIDDEN_SUFFIXES)}) — would create "
                    f"a technical target table.")

    raw = path.read_text(errors="replace")
    text = _strip(raw)

    for m in SOURCE_CALL.finditer(text):
        table = m.group(2)
        if _has_forbidden_suffix(table):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: `{{{{ source('{m.group(1)}', '{table}') }}}}` "
                        f"references a forbidden technical table "
                        f"(suffix: {', '.join(FORBIDDEN_SUFFIXES)}).")

    for m in ALIAS_CONFIG.finditer(text):
        alias = m.group(1)
        if _has_forbidden_suffix(alias):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path}:{line}: `config(alias='{alias}')` would create "
                        f"a forbidden technical target table.")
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
        for tbl in src.get("tables") or []:
            tname = tbl.get("name", "")
            if isinstance(tname, str) and _has_forbidden_suffix(tname):
                hits.append(f"{path}: source `{src_name}` table `{tname}` — "
                            f"technical-table suffix forbidden "
                            f"({', '.join(FORBIDDEN_SUFFIXES)}).")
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
