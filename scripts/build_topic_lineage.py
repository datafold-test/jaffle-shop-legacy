#!/usr/bin/env python3
"""Build topic-level lineage artifacts from sql_sources_targets.csv.

Each row in sql_sources_targets.csv carries a (domain, topic) tag derived from
the folder the SQL file lives in. Two ownership modes decide which tag to trust:

PHASE 1 mode (--placements)
  The customer-supplied phase 1 tree contains the same operation copied into
  multiple folders, so the raw (domain, topic) tag is unreliable for
  multi-placement files. Ownership is resolved via the companion
  legacy_file_placements.csv:

    - n_copies == 1                      -> single folder is the owner
    - signals_agree == "yes"             -> use that resolved owner
    - name_signal_topic set, lineage blank   -> use name signal
    - lineage_signal_topic set, name blank   -> use lineage signal
    - otherwise                          -> drop the operation from the analysis

GAPLESS mode (--tracker)
  The complete export (old/full_gapless/, built by
  build_gapless_from_control_table.py) files each operation under the topic of
  the mart whose lineage closure reaches it, stopping the upstream walk at other
  in-scope marts. The folder tag is therefore AUTHORITATIVE — every copy is a
  real lineage membership, and an operation duplicated across topics genuinely
  belongs to each. No ownership resolution is needed and nothing is dropped as
  "ambiguous"; we simply use each row's own (domain, topic) tag.

  Because the closure stops at mart boundaries, a cross-topic edge A -> B means
  topic B reads a table produced by topic A's mart (a mart-to-mart handoff) — an
  intermediate operation feeding several topics is copied into each and so only
  ever produces a self-loop (dropped). The analysis is restricted to the
  (domain, topic) pairs that appear in the tracker (--tracker), which excludes
  the export's _NOT_REACHED_FROM_TRACKER/ folders.

Inputs
------
  --in          sql_sources_targets.csv (one row per sql_file x object x role)
  --placements  legacy_file_placements.csv (canonical owner per operation) [phase 1]
  --tracker     target_tables_per_phase.csv (in-scope (domain, topic) set)   [gapless]

Exactly one of --placements / --tracker must be given.

Outputs (written into --out directory)
--------------------------------------
  object_topics.csv   one row per object: producing topics and consuming topics
  topic_edges.csv     directed (from_topic -> to_topic) cross-topic handoffs

Conventions
-----------
  - Topic strings are stripped of leading/trailing whitespace.
  - A topic is represented as "<domain>|<topic>".
  - Self-loops (A -> A) are dropped; intra-topic flow is implied.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def topic_key(domain: str, topic: str) -> str:
    return f"{domain.strip()}|{topic.strip()}"


def object_tail(obj: str) -> str:
    """Bare table name of an object FQN, upper-cased (matches tracker targets)."""
    return obj.strip().strip('"').split(".")[-1].upper()


def split_topic(tk: str) -> tuple[str, str]:
    domain, topic = tk.split("|", 1)
    return domain, topic


def load_resolved_owners(placements_csv: Path) -> dict[str, str | None]:
    """Return {file_basename: resolved_owner_topic_key or None to drop}."""
    resolved: dict[str, str | None] = {}
    with placements_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            op = row["operation"]
            n_copies = int(row["n_copies"])
            if n_copies == 1:
                # The single placement is the owner; normalise via topic_key.
                domain, topic = row["domain_topics"].split("|", 1)
                resolved[op] = topic_key(domain, topic)
                continue
            name_sig = row["name_signal_topic"].strip()
            line_sig = row["lineage_signal_topic"].strip()
            agree = row["signals_agree"].strip()
            owner: str | None = None
            if agree == "yes":
                owner = name_sig  # name == lineage when they agree
            elif name_sig and not line_sig:
                owner = name_sig
            elif line_sig and not name_sig:
                owner = line_sig
            # else: drop (disagree, or both silent)
            if owner:
                domain, topic = owner.split("|", 1)
                resolved[op] = topic_key(domain, topic)
            else:
                resolved[op] = None
    return resolved


def load_object_topics(src: Path, resolved: dict[str, str | None]):
    """Return {object: {"producer_files": {topic: set[file]},
                        "consumer_files": {topic: set[file]}}}.

    Rows whose file_name resolves to None (ambiguous owner) are skipped.
    Rows whose file_name has a resolved owner use it instead of the row's tag.
    """
    by_object: dict[str, dict[str, dict[str, set[str]]]] = defaultdict(
        lambda: {"producer_files": defaultdict(set), "consumer_files": defaultdict(set)}
    )
    n_kept = n_dropped_unknown = n_dropped_ambiguous = 0
    with src.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fn = row["file_name"]
            if fn not in resolved:
                n_dropped_unknown += 1
                continue
            owner = resolved[fn]
            if owner is None:
                n_dropped_ambiguous += 1
                continue
            n_kept += 1
            obj = row["object"]
            role = row["role"]
            if role == "target":
                by_object[obj]["producer_files"][owner].add(fn)
            elif role == "source":
                by_object[obj]["consumer_files"][owner].add(fn)
            else:
                raise ValueError(f"Unexpected role {role!r} for object {obj}")
    return by_object, n_kept, n_dropped_unknown, n_dropped_ambiguous


def load_allowed_pairs(tracker_csv: Path) -> set[str]:
    """Return the set of {domain|topic} keys present in the tracker."""
    allowed: set[str] = set()
    with tracker_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            allowed.add(topic_key(row["Domain"], row["Topic"]))
    return allowed


def load_tracker_marts(tracker_csv: Path) -> set[str]:
    """Return the set of tracker target-table tails (upper-cased)."""
    marts: set[str] = set()
    with tracker_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t = (row["Target table"] or "").strip().upper()
            if t:
                marts.add(t)
    return marts


def load_object_topics_from_tags(src: Path, allowed: set[str]):
    """Gapless mode: trust each row's own (domain, topic) folder tag.

    Returns the same structure as load_object_topics. Rows whose (domain, topic)
    is not in the tracker `allowed` set (e.g. _NOT_REACHED_FROM_TRACKER folders)
    are skipped. `file_name` is unique within a topic folder, so it is a safe
    per-topic file identifier even though the same basename recurs across topics.
    """
    by_object: dict[str, dict[str, dict[str, set[str]]]] = defaultdict(
        lambda: {"producer_files": defaultdict(set), "consumer_files": defaultdict(set)}
    )
    n_kept = n_dropped_out_of_scope = 0
    with src.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            owner = topic_key(row["domain"], row["topic"])
            if owner not in allowed:
                n_dropped_out_of_scope += 1
                continue
            n_kept += 1
            obj = row["object"]
            role = row["role"]
            fn = row["file_name"]
            if role == "target":
                by_object[obj]["producer_files"][owner].add(fn)
            elif role == "source":
                by_object[obj]["consumer_files"][owner].add(fn)
            else:
                raise ValueError(f"Unexpected role {role!r} for object {obj}")
    return by_object, n_kept, n_dropped_out_of_scope


def elect_primary_producer(producer_files: dict[str, set[str]]) -> str:
    if not producer_files:
        return ""
    return min(producer_files.items(), key=lambda kv: (-len(kv[1]), kv[0]))[0]


def write_object_topics(by_object, out: Path) -> int:
    rows = []
    for obj in sorted(by_object):
        prod_files = by_object[obj]["producer_files"]
        cons_files = by_object[obj]["consumer_files"]
        producers = sorted(prod_files)
        consumers = sorted(cons_files)
        primary = elect_primary_producer(prod_files)
        breakdown = sorted(prod_files.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        producer_file_counts = "; ".join(f"{tk}:{len(files)}" for tk, files in breakdown)
        rows.append(
            {
                "object": obj,
                "n_producer_topics": len(producers),
                "n_consumer_topics": len(consumers),
                "producer_topics": "; ".join(producers),
                "consumer_topics": "; ".join(consumers),
                "primary_producer_topic": primary,
                "producer_file_counts": producer_file_counts,
            }
        )
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "object",
                "n_producer_topics",
                "n_consumer_topics",
                "producer_topics",
                "consumer_topics",
                "primary_producer_topic",
                "producer_file_counts",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def build_topic_edges(by_object, mart_tails: set[str] | None = None):
    """Directed cross-topic edges via objects produced in one topic, read in
    another.

    When `mart_tails` is given (gapless mode), only objects that are tracker
    marts contribute an edge. In the gapless export every non-mart upstream
    object is duplicated into each consuming topic's folder (so each project
    rebuilds it and has no real cross-project dependency on it); the upstream
    walk stops only at other in-scope marts, which are therefore the only
    objects that create a genuine "B must wait for A" dependency. Without this
    filter, shared staging/temp tables produce spurious bidirectional edges that
    fabricate cycles.
    """
    edges: dict[tuple[str, str], list[str]] = defaultdict(list)
    for obj, info in by_object.items():
        if mart_tails is not None and object_tail(obj) not in mart_tails:
            continue
        producers = set(info["producer_files"])
        consumers = set(info["consumer_files"])
        if not producers or not consumers:
            continue
        for p in producers:
            for c in consumers:
                if p == c:
                    continue
                edges[(p, c)].append(obj)
    return edges


def write_topic_edges(edges, out: Path) -> int:
    rows = []
    for (p, c), objects in sorted(edges.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        from_domain, from_topic = split_topic(p)
        to_domain, to_topic = split_topic(c)
        rows.append(
            {
                "from_domain": from_domain,
                "from_topic": from_topic,
                "to_domain": to_domain,
                "to_topic": to_topic,
                "n_objects": len(objects),
                "via_objects": "; ".join(sorted(objects)),
            }
        )
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "from_domain",
                "from_topic",
                "to_domain",
                "to_topic",
                "n_objects",
                "via_objects",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True, help="sql_sources_targets.csv")
    ap.add_argument(
        "--placements",
        help="phase 1: legacy_file_placements.csv (canonical owner per operation)",
    )
    ap.add_argument(
        "--tracker",
        help="gapless: target_tables_per_phase.csv (restrict to its (domain, topic) set)",
    )
    ap.add_argument("--out", required=True, help="output directory")
    args = ap.parse_args()

    if bool(args.placements) == bool(args.tracker):
        ap.error("provide exactly one of --placements (phase 1) or --tracker (gapless)")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.tracker:
        allowed = load_allowed_pairs(Path(args.tracker))
        mart_tails = load_tracker_marts(Path(args.tracker))
        by_object, n_kept, n_out = load_object_topics_from_tags(Path(args.inp), allowed)
        n_obj = write_object_topics(by_object, out_dir / "object_topics.csv")
        edges = build_topic_edges(by_object, mart_tails=mart_tails)
        n_edges = write_topic_edges(edges, out_dir / "topic_edges.csv")
        print(f"mode                          : gapless (folder tags, tracker-scoped)")
        print(f"in-scope (domain, topic) pairs: {len(allowed)}")
        print(f"tracker mart tables           : {len(mart_tails)}")
        print(f"sql_sources_targets rows      :")
        print(f"  kept                        : {n_kept}")
        print(f"  dropped (out of tracker scope): {n_out}")
        print(f"object_topics.csv             : {n_obj} objects")
        print(f"topic_edges.csv               : {n_edges} cross-topic edges (mart references only)")
        return

    resolved = load_resolved_owners(Path(args.placements))
    n_ops_total = len(resolved)
    n_ops_resolved = sum(1 for v in resolved.values() if v is not None)
    n_ops_dropped = n_ops_total - n_ops_resolved

    by_object, n_kept, n_unknown, n_ambig = load_object_topics(Path(args.inp), resolved)
    n_obj = write_object_topics(by_object, out_dir / "object_topics.csv")
    edges = build_topic_edges(by_object)
    n_edges = write_topic_edges(edges, out_dir / "topic_edges.csv")

    print(f"mode                       : phase 1 (placement-resolved)")
    print(f"operations total           : {n_ops_total}")
    print(f"  resolved (kept)          : {n_ops_resolved}")
    print(f"  ambiguous (dropped)      : {n_ops_dropped}")
    print(f"sql_sources_targets rows   :")
    print(f"  kept                     : {n_kept}")
    print(f"  dropped (ambiguous owner): {n_ambig}")
    print(f"  dropped (file not in placements): {n_unknown}")
    print(f"object_topics.csv          : {n_obj} objects")
    print(f"topic_edges.csv            : {n_edges} cross-topic edges")


if __name__ == "__main__":
    main()
