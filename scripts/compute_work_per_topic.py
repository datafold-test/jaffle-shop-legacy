#!/usr/bin/env python3
"""Compute # target tables + # SQL files per (Domain, Topic).

Methodology lives in the README "Work per (Domain, Topic)" section.

Inputs:
- docs/tracker/datafold_migration_tracker.xlsx ("To deliver" + "Delivery planning per project" tabs)
- old/<scope>/ legacy SQL tree (default: old/full)

Output:
- docs/tracker/work_per_topic.csv — Domain, Data Topic, # tables, # sql operations
  in the same row order as the planning tab so it pastes one-to-one.
"""

import argparse
import csv
import collections
import os
import sys

import openpyxl


def normalise_topic_from_path(parts):
    """parts = list of path segments under the Domain folder.

    !!! FOLDER-NAME QUIRK !!!
    In `old/full/`, a few topics encode the word " and " using a directory
    separator instead of putting it in the folder name. Examples:
      old/full/Supply Chain/Logistics / Delivery/       → "Logistics and Delivery"
      old/full/Supply Chain/Purchasing / Procurement/   → "Purchasing and Procurement"
      old/full/Finance/Cost Center Budget / Plan/       → "Cost Center Budget and Plan"
    A naive 2-level walk (Domain / Topic) misses these entirely — the trailing
    space on 'Logistics ' makes it look like a leaf, but it actually contains
    a sub-folder ' Delivery'. So: any path segment under <Domain> is part of
    the topic name; multi-segment topics are joined with " and " after
    stripping per-segment whitespace.
    """
    cleaned = [p.strip() for p in parts]
    if len(cleaned) == 1:
        return cleaned[0]
    return " and ".join(cleaned)


def load_tracker(xlsx_path):
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    td = wb["To deliver"]
    by_target = {}
    by_resolved_bucket = collections.Counter()
    for row in td.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        domain = (row[1] or "").strip()
        topic = (row[2] or "").strip()
        phase = (row[3] or "").strip()
        bucket = resolve_bucket(domain, topic, phase)
        by_target[row[0].upper().strip()] = {
            "domain": domain,
            "topic": topic,
            "phase": phase,
            "bucket": bucket,
        }
        by_resolved_bucket[bucket] += 1
    return wb, by_target, by_resolved_bucket


def resolve_bucket(domain, topic, phase):
    if phase == "Phase 1 - junk dimensions":
        return ("JUNK", "JUNK")
    if domain == "UNKNOWN" or topic == "UNKNOWN":
        return ("UNKNOWN", "UNKNOWN")
    return (domain, topic)


def count_sql_files(root, tracker):
    """Walk root/<Domain>/<...>/... and attribute each .sql file."""
    attributed = collections.Counter()
    total = 0
    if not os.path.isdir(root):
        sys.exit(f"ERROR: scope root does not exist: {root}")
    for dirpath, _, files in os.walk(root):
        sqls = [f for f in files if f.endswith(".sql")]
        if not sqls:
            continue
        rel = os.path.relpath(dirpath, root)
        if rel == ".":
            continue
        parts = rel.split(os.sep)
        if len(parts) < 2:
            continue
        folder_domain = parts[0]
        folder_topic = normalise_topic_from_path(parts[1:])
        for fn in sqls:
            total += 1
            target_short = fn.split("__", 1)[0].upper()
            info = tracker.get(target_short)
            if info:
                bucket = info["bucket"]
            else:
                bucket = (folder_domain, folder_topic)
            attributed[bucket] += 1
    return attributed, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", default="docs/tracker/datafold_migration_tracker.xlsx")
    ap.add_argument("--scope", default="old/full",
                    help="Legacy SQL root (default: old/full — rough; use old/phase1/output for clean Phase 1)")
    ap.add_argument("--out", default="docs/tracker/work_per_topic.csv")
    args = ap.parse_args()

    wb, tracker, table_counts = load_tracker(args.xlsx)
    file_counts, total_files = count_sql_files(args.scope, tracker)

    plan = wb["Delivery planning per project"]
    rows = []
    for row in plan.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        d, t = row[0], row[1]
        rows.append({
            "Domain": d,
            "Data Topic": t,
            "# tables": table_counts.get((d, t), 0),
            "# sql operations": file_counts.get((d, t), 0),
        })

    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["Domain", "Data Topic", "# tables", "# sql operations"])
        w.writeheader()
        w.writerows(rows)

    # Coverage report
    bucketed_tables = sum(r["# tables"] for r in rows)
    bucketed_files = sum(r["# sql operations"] for r in rows)
    total_tracker_targets = sum(table_counts.values())
    print(f"Scope:         {args.scope}")
    print(f"Tracker targets: {total_tracker_targets} (bucketed into planning tab: {bucketed_tables}, missing planning row: {total_tracker_targets - bucketed_tables})")
    print(f"SQL files:     {total_files} (bucketed into planning tab: {bucketed_files}, missing planning row: {total_files - bucketed_files})")
    print(f"Wrote {args.out}")

    # Surface buckets that have counts but no planning-tab row
    plan_keys = {(r["Domain"], r["Data Topic"]) for r in rows}
    orphans_tables = {k: v for k, v in table_counts.items() if k not in plan_keys}
    orphans_files = {k: v for k, v in file_counts.items() if k not in plan_keys}
    orphans = sorted(set(orphans_tables) | set(orphans_files))
    if orphans:
        print(f"\nBuckets missing from planning tab (add row to include in paste):")
        for k in orphans:
            print(f"  {k}  # tables={orphans_tables.get(k, 0)}  # sql ops={orphans_files.get(k, 0)}")


if __name__ == "__main__":
    main()
