#!/usr/bin/env python3
"""Extract per-file (source, target) tables from SQL files in a directory tree.

Writes a CSV with one row per (file, object, role) triple. Mirrors the format
of docs/sql_sources_targets.csv. Domain = first subdir, topic = second subdir.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

QPART = r'(?:"[A-Za-z_][A-Za-z0-9_]*"|[A-Za-z_][A-Za-z0-9_]*)'
# Allow incidental whitespace around the dots — some hand-edited SQL has
# `DB.SCHEMA. TABLE` with a stray space after the dot.
QUALIFIED = rf"(?:{QPART}\s*\.\s*){{1,2}}{QPART}"

# Targets: keywords that introduce a write target.
TARGET_RE = re.compile(
    rf"""\b(
        MERGE\s+INTO
      | INSERT\s+OVERWRITE\s+INTO
      | INSERT\s+OVERWRITE
      | INSERT\s+INTO
      | UPDATE
      | TRUNCATE\s+TABLE
      | DELETE\s+FROM
      | CREATE\s+(?:OR\s+REPLACE\s+)?(?:TEMPORARY\s+|TEMP\s+|TRANSIENT\s+|GLOBAL\s+TEMPORARY\s+|LOCAL\s+TEMPORARY\s+)?TABLE(?:\s+IF\s+NOT\s+EXISTS)?
    )\s+({QUALIFIED})""",
    re.IGNORECASE | re.VERBOSE,
)
# Sources: FROM/JOIN — but DELETE FROM is a target, so we skip overlapping matches.
SOURCE_RE = re.compile(
    rf"\b(FROM|JOIN)\s+({QUALIFIED})",
    re.IGNORECASE,
)

LINE_COMMENT_RE = re.compile(r"--[^\n]*")
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)

# SQL functions that use FROM as a keyword internally (not a table reference).
# Replace the inner FROM with a neutral token so SOURCE_RE doesn't match.
EXTRACT_FROM_RE = re.compile(
    r"\b(EXTRACT|SUBSTRING|TRIM|POSITION)\s*\(\s*[^()]*?\s+FROM\b",
    re.IGNORECASE,
)


def strip_comments(sql: str) -> str:
    sql = BLOCK_COMMENT_RE.sub(" ", sql)
    sql = LINE_COMMENT_RE.sub(" ", sql)
    return sql


def neutralize_function_from(sql: str) -> str:
    return EXTRACT_FROM_RE.sub(
        lambda m: m.group(0)[: -len("FROM")] + "____",
        sql,
    )


def extract(sql: str) -> list[tuple[str, str]]:
    """Return ordered list of (object, role) pairs, deduplicated by (object, role)."""
    sql = strip_comments(sql)
    sql = neutralize_function_from(sql)

    seen: set[tuple[str, str]] = set()
    rows: list[tuple[str, str]] = []
    target_spans: list[tuple[int, int]] = []

    for m in TARGET_RE.finditer(sql):
        obj = re.sub(r"\s+", "", m.group(2)).replace('"', "").upper()
        key = (obj, "target")
        target_spans.append(m.span())
        if key not in seen:
            seen.add(key)
            rows.append(key)

    def in_target(pos: int) -> bool:
        return any(s <= pos < e for s, e in target_spans)

    for m in SOURCE_RE.finditer(sql):
        if in_target(m.start()):
            continue
        obj = re.sub(r"\s+", "", m.group(2)).replace('"', "").upper()
        key = (obj, "source")
        if key not in seen:
            seen.add(key)
            rows.append(key)

    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="Directory containing <domain>/<topic>/*.sql")
    ap.add_argument("--out", required=True, help="Output CSV path")
    ap.add_argument(
        "--rel-prefix",
        default="",
        help="Optional prefix to prepend to relative_file_path (e.g. 'old/phase1/')",
    )
    args = ap.parse_args()

    root = Path(args.root).resolve()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    rows_out: list[dict[str, str]] = []
    sql_files = sorted(root.rglob("*.sql"))
    for path in sql_files:
        rel = path.relative_to(root)
        parts = rel.parts
        if len(parts) < 3:
            # need <domain>/<topic>/<file>
            continue
        domain, topic = parts[0], parts[1]
        file_name = path.name
        sql = path.read_text(encoding="utf-8", errors="replace")
        for obj, role in extract(sql):
            rows_out.append(
                {
                    "file_name": file_name,
                    "domain": domain,
                    "topic": topic,
                    "object": obj,
                    "role": role,
                    "relative_file_path": f"{args.rel_prefix}{rel.as_posix()}",
                }
            )

    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["file_name", "domain", "topic", "object", "role", "relative_file_path"],
        )
        writer.writeheader()
        writer.writerows(rows_out)

    print(f"Scanned {len(sql_files)} SQL files; wrote {len(rows_out)} rows to {out}")


if __name__ == "__main__":
    main()
