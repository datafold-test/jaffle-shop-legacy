#!/usr/bin/env python3
"""Aggregate per-file (object, role) rows into per-object summary rows.

Input: CSV produced by extract_sql_sources_targets.py.
Output: CSV with one row per object — role in {source, target, both},
file counts, and semicolon-joined file lists.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    src_files: dict[str, list[str]] = defaultdict(list)
    tgt_files: dict[str, list[str]] = defaultdict(list)

    with open(args.inp, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            obj = row["object"]
            fn = row["file_name"]
            if row["role"] == "source":
                if fn not in src_files[obj]:
                    src_files[obj].append(fn)
            else:
                if fn not in tgt_files[obj]:
                    tgt_files[obj].append(fn)

    objects = sorted(set(src_files) | set(tgt_files))

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["object", "role", "n_source_files", "n_target_files", "source_files", "target_files"]
        )
        for obj in objects:
            srcs = sorted(src_files.get(obj, []))
            tgts = sorted(tgt_files.get(obj, []))
            if srcs and tgts:
                role = "both"
            elif tgts:
                role = "target"
            else:
                role = "source"
            writer.writerow(
                [obj, role, len(srcs), len(tgts), "; ".join(srcs), "; ".join(tgts)]
            )

    print(f"Wrote {len(objects)} object rows to {args.out}")


if __name__ == "__main__":
    main()
