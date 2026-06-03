#!/usr/bin/env python3
"""Propose a sub-phase migration order over the (domain, topic) graph.

Algorithm
---------
1. Compute strongly-connected components (Tarjan).
2. Topo-sort the SCC condensation (always a DAG).
3. Within each topo level:
     - Singleton SCCs are grouped into one "independent" sub-phase
       (no internal dependencies; ship in any internal order).
     - Each multi-topic SCC is subdivided into "parallel" sub-phases via a
       soft topological sort inside the SCC: each round take the nodes with
       the fewest remaining upstreams inside the SCC. All members of one
       SCC share the same `group_id`; the customer migrates them in the
       suggested order using `{{ source }}` stubs for siblings that have
       not yet shipped.
4. Within a sub-phase, larger topics (more operations) come first to
   front-load the complex work.

Ownership / operation counting comes in two modes (same split as
build_topic_lineage.py):

  --placements  PHASE 1: count operations per topic via the resolved owner in
                legacy_file_placements.csv (multi-placement copies disambiguated
                or dropped).
  --tracker     GAPLESS: trust each sql_sources_targets row's own folder tag.
                "operations per topic" = distinct .sql files in that topic
                folder; the universe is restricted to the (domain, topic) pairs
                present in the tracker.

Inputs
------
  --edges       topic_edges.csv (directed cross-topic edges)
  --placements  legacy_file_placements.csv (operation owner per copy)     [phase 1]
  --tracker     target_tables_per_phase.csv (in-scope (domain, topic) set) [gapless]
  --topics      sql_sources_targets.csv (full topic universe; topics with
                no edges still get a sub-phase)

Exactly one of --placements / --tracker must be given.

Output (written into --out directory)
-------------------------------------
  topic_sub_phase_proposal.csv   one row per (domain, topic), ordered by sub-phase
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path


Node = tuple[str, str]


# ---------------------------------------------------------------------------
# Manual override: catch-all buckets pinned to the end.
#
# JUNK and UNKNOWN are not real delivery topics — JUNK collects the "junk
# dimension" tables and UNKNOWN collects tables the customer has not yet
# assigned to a domain/topic. By pure dependency they would sort earlier (e.g.
# UNKNOWN | UNKNOWN produces shared dimensions like FREE_TEXT_TD_DIM_G and
# DOCUMENT_STATUS_DIM_G that several real topics read), but the customer's
# decision is to migrate them LAST — right after the normal topics — accepting
# that those few downstream consumers stub the references against the legacy
# tables until the bucket ships.
#
# A (domain, topic) is force-deferred iff its domain OR topic is JUNK/UNKNOWN
# (so this catches JUNK | JUNK, UNKNOWN | UNKNOWN, and e.g. Finance | UNKNOWN).
# These nodes are removed from the dependency graph before ordering and emitted
# together as one final "deferred" sub-phase, in operation-count order.
# ---------------------------------------------------------------------------
FORCE_LAST_BUCKETS = {"JUNK", "UNKNOWN"}


def is_force_last(node: Node) -> bool:
    d, t = node
    return d.strip().upper() in FORCE_LAST_BUCKETS or t.strip().upper() in FORCE_LAST_BUCKETS


def topic_key(domain: str, topic: str) -> str:
    return f"{domain.strip()}|{topic.strip()}"


def load_resolved_ops_by_topic(placements_csv: Path) -> Counter:
    ops: Counter = Counter()
    with placements_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            n = int(row["n_copies"])
            if n == 1:
                d, t = row["domain_topics"].split("|", 1)
                ops[topic_key(d, t)] += 1
                continue
            ns = row["name_signal_topic"].strip()
            ls = row["lineage_signal_topic"].strip()
            ag = row["signals_agree"].strip()
            owner = None
            if ag == "yes":
                owner = ns
            elif ns and not ls:
                owner = ns
            elif ls and not ns:
                owner = ls
            if owner:
                d, t = owner.split("|", 1)
                ops[topic_key(d, t)] += 1
    return ops


def load_allowed_pairs(tracker_csv: Path) -> set[str]:
    """Return the set of {domain|topic} keys present in the tracker."""
    allowed: set[str] = set()
    with tracker_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            allowed.add(topic_key(row["Domain"], row["Topic"]))
    return allowed


def load_ops_by_topic_from_tags(sources_targets_csv: Path, allowed: set[str]) -> Counter:
    """Gapless mode: an operation in topic T = a distinct .sql file in T's folder.

    `file_name` is unique within a topic folder, so counting distinct file_names
    per (domain, topic) — restricted to the tracker `allowed` set — yields the
    per-topic operation count.
    """
    files_by_topic: dict[str, set[str]] = defaultdict(set)
    with sources_targets_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tk = topic_key(row["domain"], row["topic"])
            if tk not in allowed:
                continue
            files_by_topic[tk].add(row["file_name"])
    return Counter({tk: len(files) for tk, files in files_by_topic.items()})


# ---------------------------------------------------------------------------
# Manual override = "phases lead". The adopted delivery order is NOT the raw
# lineage order: the customer's Phase (1/2/3) is the primary sort key, and the
# JUNK / UNKNOWN catch-all buckets slot in by rule rather than by lineage. The
# only hardcoded policy is this band assignment (no per-topic plan is baked in):
#
#   Phase 1 (normal)  ->  band 1
#   JUNK              ->  band 1.5  (right after Phase 1, before Phase 2)
#   Phase 2           ->  band 2
#   Phase 3 (normal)  ->  band 3
#   UNKNOWN           ->  band 4    (dead last)
#
# Phase comes from the tracker; within a band, topics are ordered by the lineage
# `sub_phase_code` (least-dependencies-first). `sub_phase_override` is then a
# dense rank over (band, sub_phase_code), so it increases with phase first and
# dependency depth second.
# ---------------------------------------------------------------------------
def phase_band(phase: str, domain: str, topic: str) -> tuple[float, str]:
    """Return (sort_band, display_phase) — see the policy comment above."""
    d, t = domain.strip().upper(), topic.strip().upper()
    if d == "UNKNOWN" or t == "UNKNOWN":
        return (4.0, "Phase 3")
    if d == "JUNK" or t == "JUNK":
        return (1.5, "Phase 1 - junk dimensions")
    p = phase.lower()
    if "phase 1" in p:
        return (1.0, "Phase 1")
    if "phase 2" in p:
        return (2.0, "Phase 2")
    if "phase 3" in p:
        return (3.0, "Phase 3")
    return (3.5, phase.strip() or "Phase 3")


def load_phase_combos(tracker_csv: Path) -> list[dict]:
    """Distinct (band, display_phase, domain, topic) from the tracker.

    A topic delivered across several phases yields one row per phase band (e.g.
    Human Resource appears under both Phase 1 and Phase 3), matching the
    "Delivery planning per project" grain — but derived, not hand-listed."""
    seen: dict[tuple, dict] = {}
    with tracker_csv.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            domain, topic = r["Domain"].strip(), r["Topic"].strip()
            band, label = phase_band(r["Phase"], domain, topic)
            key = (band, domain, topic)
            if key not in seen:
                seen[key] = {"band": band, "phase": label,
                             "domain": domain, "topic": topic}
    return list(seen.values())


def load_edges(edges_csv: Path):
    incoming: dict[Node, set[Node]] = defaultdict(set)
    outgoing: dict[Node, set[Node]] = defaultdict(set)
    with edges_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            a = (row["from_domain"], row["from_topic"])
            b = (row["to_domain"], row["to_topic"])
            incoming[b].add(a)
            outgoing[a].add(b)
    return incoming, outgoing


def load_topic_universe(sources_targets_csv: Path, allowed: set[str] | None = None) -> set[Node]:
    nodes: set[Node] = set()
    with sources_targets_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d, t = row["domain"].strip(), row["topic"].strip()
            if allowed is not None and topic_key(d, t) not in allowed:
                continue
            nodes.add((d, t))
    return nodes


def tarjan_sccs(nodes: set[Node], outgoing) -> list[list[Node]]:
    """Iterative Tarjan; returns SCCs in reverse-topological order."""
    sys.setrecursionlimit(max(10000, len(nodes) * 4))
    index_counter = [0]
    stack: list[Node] = []
    on_stack: set[Node] = set()
    index_of: dict[Node, int] = {}
    lowlink: dict[Node, int] = {}
    sccs: list[list[Node]] = []

    def strongconnect(v: Node) -> None:
        index_of[v] = lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in outgoing.get(v, ()):
            if w not in index_of:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], index_of[w])
        if lowlink[v] == index_of[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            sccs.append(comp)

    for v in nodes:
        if v not in index_of:
            strongconnect(v)
    return sccs


def soft_topo_within(scc_nodes: set[Node], incoming, ops_by_topic: Counter):
    """Yield (batch_nodes,) lists by repeatedly peeling the lowest-in-degree
    members of the SCC. Within a batch, sort by ops desc then alpha."""
    remaining = set(scc_nodes)
    inner_in = {n: incoming[n] & scc_nodes for n in scc_nodes}
    indeg = {n: len(inner_in[n] & remaining) for n in remaining}
    while remaining:
        min_in = min(indeg[n] for n in remaining)
        batch = [n for n in remaining if indeg[n] == min_in]
        batch.sort(key=lambda n: (-ops_by_topic.get(topic_key(*n), 0), n))
        yield batch
        for n in batch:
            remaining.remove(n)
        for n in list(remaining):
            indeg[n] = len(inner_in[n] & remaining)


def assign_sub_phases(nodes: set[Node], outgoing, ops_by_topic: Counter, defer: bool):
    """Order the (domain, topic) nodes into sub-phases.

    Returns an ordered list of {node, sub_phase, sub_phase_type, group_id,
    group_size}. `group_id` is renumbered 1-based per call.

    defer=False : pure lineage order — every node, including JUNK/UNKNOWN, sits
                  wherever its dependencies put it ("derived from code").
    defer=True  : the JUNK/UNKNOWN catch-all buckets (FORCE_LAST_BUCKETS) are
                  removed from the graph and appended as a final `deferred`
                  sub-phase ("with override").
    """
    deferred = sorted(n for n in nodes if defer and is_force_last(n))
    dset = set(deferred)
    active = {n for n in nodes if n not in dset}

    # Rebuild the adjacency restricted to active nodes (drops edges to/from the
    # deferred buckets). Derive both directions from `outgoing` so every active
    # node is a key (soft_topo_within indexes incoming directly).
    out2: dict[Node, set[Node]] = defaultdict(set)
    in2: dict[Node, set[Node]] = defaultdict(set)
    for a, succs in outgoing.items():
        if a not in active:
            continue
        for b in succs:
            if b in active:
                out2[a].add(b)
                in2[b].add(a)

    sccs = tarjan_sccs(active, out2)
    scc_of: dict[Node, int] = {n: i for i, c in enumerate(sccs) for n in c}
    scc_in: dict[int, set[int]] = defaultdict(set)
    scc_out: dict[int, set[int]] = defaultdict(set)
    for a, succs in out2.items():
        for b in succs:
            ia, ib = scc_of[a], scc_of[b]
            if ia != ib:
                scc_out[ia].add(ib)
                scc_in[ib].add(ia)

    remaining = set(range(len(sccs)))
    indeg = {i: len(scc_in[i]) for i in remaining}
    waves: list[list[int]] = []
    while remaining:
        ready = sorted([i for i in remaining if indeg[i] == 0])
        if not ready:
            raise RuntimeError("Condensation is not a DAG — shouldn't happen")
        waves.append(ready)
        for i in ready:
            remaining.remove(i)
            for j in scc_out[i]:
                if j in remaining:
                    indeg[j] -= 1

    rows: list[dict] = []
    idx = 0

    def emit(kind: str, gid: int | None, gsize: int, batch: list[Node]):
        nonlocal idx
        batch = sorted(batch, key=lambda n: (-ops_by_topic.get(topic_key(*n), 0), n))
        idx += 1
        for n in batch:
            rows.append({
                "node": n,
                "sub_phase": idx,
                "sub_phase_type": kind,
                "group_id": "" if gid is None else gid,
                "group_size": gsize,
            })

    for wave in waves:
        singletons: list[Node] = []
        multi: list[int] = []
        for gid in wave:
            if len(sccs[gid]) == 1:
                singletons.extend(sccs[gid])
            else:
                multi.append(gid)
        if singletons:
            emit("independent", None, 1, singletons)
        for gid in multi:
            members = set(sccs[gid])
            for batch in soft_topo_within(members, in2, ops_by_topic):
                emit("parallel", gid, len(members), batch)

    if deferred:
        emit("deferred", None, len(deferred), deferred)

    # Renumber group_id 1-based, stable in emission order.
    seen: dict[int, int] = {}
    for r in rows:
        sid = r["group_id"]
        if sid != "" and sid not in seen:
            seen[sid] = len(seen) + 1
    for r in rows:
        if r["group_id"] != "":
            r["group_id"] = seen[r["group_id"]]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edges", required=True, help="topic_edges.csv")
    ap.add_argument("--placements", help="phase 1: legacy_file_placements.csv")
    ap.add_argument("--tracker", help="gapless: target_tables_per_phase.csv")
    ap.add_argument("--topics", required=True, help="sql_sources_targets.csv")
    ap.add_argument("--out", required=True, help="output directory")
    args = ap.parse_args()

    if bool(args.placements) == bool(args.tracker):
        ap.error("provide exactly one of --placements (phase 1) or --tracker (gapless)")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.tracker:
        allowed = load_allowed_pairs(Path(args.tracker))
        ops_by_topic = load_ops_by_topic_from_tags(Path(args.topics), allowed)
        nodes = load_topic_universe(Path(args.topics), allowed)
    else:
        allowed = None
        ops_by_topic = load_resolved_ops_by_topic(Path(args.placements))
        nodes = load_topic_universe(Path(args.topics))
    _, outgoing = load_edges(Path(args.edges))

    # `sub_phase_code` — this script's pure lineage order (one value per
    # (domain, topic)): least-dependencies-first, JUNK/UNKNOWN wherever their
    # lineage lands. This is the "based on code" column.
    code_rows = assign_sub_phases(nodes, outgoing, ops_by_topic, defer=False)
    code_sp = {r["node"]: r["sub_phase"] for r in code_rows}
    code_type = {r["node"]: r["sub_phase_type"] for r in code_rows}

    if args.tracker:
        # Phases lead: build one row per (phase band, domain, topic) from the
        # tracker, order within each band by the lineage `sub_phase_code`, then
        # dense-rank into `sub_phase_override`.
        BIG = 10**9
        combos = load_phase_combos(Path(args.tracker))
        for c in combos:
            key = (c["domain"], c["topic"])
            c["sub_phase_code"] = code_sp.get(key, "")
            c["sub_phase_code_type"] = code_type.get(key, "")
            c["n_operations"] = ops_by_topic.get(topic_key(*key), 0)
            c["_code_sort"] = code_sp.get(key, BIG)

        combos.sort(key=lambda c: (c["band"], c["_code_sort"],
                                   -c["n_operations"], c["domain"], c["topic"]))

        # Dense rank over (band, sub_phase_code): topics sharing a phase band and
        # the same lineage depth get the same override sub-phase.
        out_rows = []
        override = 0
        prev = None
        for c in combos:
            rank_key = (c["band"], c["_code_sort"])
            if rank_key != prev:
                override += 1
                prev = rank_key
            out_rows.append({
                "Phase": c["phase"],
                "Domain": c["domain"],
                "Topic": c["topic"],
                "sub_phase_code": c["sub_phase_code"],
                "sub_phase_code_type": c["sub_phase_code_type"],
                "sub_phase_override": override,
                "n_operations": c["n_operations"],
            })

        out_path = out_dir / "topic_sub_phase_proposal.csv"
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "Phase", "Domain", "Topic",
                "sub_phase_code", "sub_phase_code_type",
                "sub_phase_override", "n_operations",
            ])
            writer.writeheader()
            writer.writerows(out_rows)

        # Summary: one line per override sub-phase.
        from collections import OrderedDict
        bands = OrderedDict()
        for r in out_rows:
            b = bands.setdefault(r["sub_phase_override"],
                                 {"phase": r["Phase"], "topics": 0, "ops": 0})
            b["topics"] += 1
            b["ops"] += r["n_operations"]
        print(f"{len(out_rows)} (phase, domain, topic) rows; "
              f"{len(bands)} override sub-phases (phases lead, lineage within)\n")
        print(f"{'ovr':>3}  {'phase':<26} {'topics':>6} {'ops':>6}")
        for sp, b in bands.items():
            print(f"{sp:>3}  {b['phase']:<26} {b['topics']:>6} {b['ops']:>6}")
        print(f"\nwrote {len(out_rows)} rows -> {out_path}")
        return

    # No manual plan: emit the pure lineage order, one row per (domain, topic).
    total_ops = sum(ops_by_topic.values())
    out_rows = []
    cumulative = 0
    for r in sorted(code_rows, key=lambda r: r["sub_phase"]):
        n = r["node"]
        n_ops = ops_by_topic.get(topic_key(*n), 0)
        cumulative += n_ops
        pct = (100 * cumulative / total_ops) if total_ops else 0.0
        out_rows.append({
            "sub_phase_code": r["sub_phase"],
            "sub_phase_code_type": r["sub_phase_type"],
            "group_id": r["group_id"],
            "group_size": r["group_size"],
            "domain": n[0],
            "topic": n[1],
            "n_operations": n_ops,
            "cumulative_operations": cumulative,
            "cumulative_pct": f"{pct:.1f}",
        })

    out_path = out_dir / "topic_sub_phase_proposal.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "sub_phase_code", "sub_phase_code_type", "group_id", "group_size",
            "domain", "topic", "n_operations",
            "cumulative_operations", "cumulative_pct",
        ])
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"{total_ops} operations across {len(nodes)} topics "
          f"(pure lineage order; no manual plan supplied)")
    print(f"wrote {len(out_rows)} rows -> {out_path}")


if __name__ == "__main__":
    main()
