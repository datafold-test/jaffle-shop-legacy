#!/usr/bin/env python3
"""Tracker LEFT JOIN an export's objects: which targets have a writer?

One row per migration-tracker target table, with a single `has_writer` column:
  yes -> the target's bare name is produced (role target/both) somewhere in the
         export's object inventory;
  no  -> no producing SQL file for it in the export.

Join key is the bare table name (last dotted segment of an object's FQN,
upper-cased) vs the tracker's "Target table". Runs off any folder's extracted
inventory, so it works for any SQL export, not a specific one.

Inputs:
  --objects  sql_objects.csv          (from aggregate_sql_objects.py; has `role`)
  --tracker  target_tables_per_phase.csv

Output (TSV): Target table <tab> has_writer, one row per tracker target.

Usage:
    python scripts/join_objects_to_tracker.py \
        --objects <sql_objects.csv> \
        --tracker docs/tracker/target_tables_per_phase.csv \
        --out     <coverage.tsv>
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path


def tail(x: str) -> str:
    return str(x).strip().strip('"').split(".")[-1].upper()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--objects", type=Path, required=True,
                    help="sql_objects.csv from aggregate_sql_objects.py")
    ap.add_argument("--tracker", type=Path, default=Path("docs/tracker/target_tables_per_phase.csv"))
    ap.add_argument("--out", type=Path, required=True, help="output coverage TSV")
    args = ap.parse_args()

    # producer bare names: objects written somewhere in the export (role target/both)
    producer_tails: set[str] = set()
    with open(args.objects, newline="") as f:
        for r in csv.DictReader(f):
            if r["role"] in ("target", "both"):
                producer_tails.add(tail(r["object"]))

    # tracker targets, deduped on bare name, in file order
    targets: list[str] = []
    seen: set[str] = set()
    with open(args.tracker, newline="") as f:
        for r in csv.DictReader(f):
            name = (r["Target table"] or "").strip()
            t = name.upper()
            if t and t not in seen:
                seen.add(t)
                targets.append(name)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    n_yes = 0
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["Target table", "has_writer"])
        for name in targets:
            has = name.upper() in producer_tails
            n_yes += has
            w.writerow([name, "yes" if has else "no"])

    print(f"wrote {args.out}  ({n_yes}/{len(targets)} targets have a writer)")


if __name__ == "__main__":
    main()
