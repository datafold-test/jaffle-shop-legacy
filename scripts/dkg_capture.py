#!/usr/bin/env python3
"""Capture one bolt-topic-dkg run as a bundle for A/B comparison.

Writes three files into RUN_DIR:

    live.json   — current Memgraph state, split into table-level vs
                  column-level sub-graphs. Nodes labelled Column or
                  Transformation (and any edge with one of those as an
                  endpoint) go to column_level; everything else to
                  table_level.
    log.json    — every upsert_nodes_and_edges tool_call_start for the
                  given goal_id, in order, plus a last-write-wins
                  reconstruction of the end-state the agent intended.
    summary.md  — human-readable digest of the above (counts per label
                  / edge type, oscillating node ids, log-vs-live
                  divergence preview).

Reads Memgraph via MemgraphConnection and Postgres via
UnscopedSessionContext — both come from the datafold venv, so this
script must be run with $DATAFOLD_DIR/.venv/bin/python.

See docs/dkg-population-ab-test.md for how this fits into the A/B
testing process.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

# Datafold-venv imports — Memgraph for the live DKG read, SQLAlchemy
# session for the Postgres read of tb_agent_activities.
from datafold.knowledge_graph.connection import MemgraphConnection  # noqa: E402
from datafold.models.base import ScopedSessionContext, UnscopedSessionContext  # noqa: E402
from sqlalchemy import text  # noqa: E402

DEFAULT_ORG_ID = 1

# A node is column-level iff its label is in this set. Anything else,
# including FileSource / File / Dataset / StatementExecution / Routine
# / Execution / Layer / SourceSystem / Entity / DbtModel / ..., is
# table-level. An edge is column-level iff either endpoint is.
COLUMN_LEVEL_LABELS = frozenset({"Column", "Transformation"})

UPSERT_TOOL_NAME = "upsert_nodes_and_edges"


def is_column_level_node(label: str) -> bool:
    return label in COLUMN_LEVEL_LABELS


def edge_key(from_id: str, to_id: str, edge_type: str) -> str:
    return f"{from_id}|{to_id}|{edge_type}"


def read_live_graph(org_id: int) -> dict:
    """Dump every node and edge from Memgraph, split into table/column.

    Returns:
        {
          "nodes_by_id": {id: {"label", "properties"}},
          "table_level": {"nodes": {...}, "edges": [...]},
          "column_level": {"nodes": {...}, "edges": [...]},
        }
    """
    os.environ.setdefault("MEMGRAPH_HOST", "datafold-memgraph")
    with ScopedSessionContext("dkg_capture"):
        conn = MemgraphConnection(org_id)
        conn.connect()
    try:
        node_rows = conn.run_cypher_read(
            "MATCH (n) RETURN n.id AS id, labels(n)[0] AS label, properties(n) AS props"
        )
        edge_rows = conn.run_cypher_read(
            "MATCH (a)-[r]->(b) "
            "RETURN a.id AS from_id, b.id AS to_id, type(r) AS edge_type, properties(r) AS props"
        )
    finally:
        conn.close()

    nodes_by_id: dict[str, dict] = {}
    for r in node_rows:
        nid = r.get("id")
        if nid is None:
            continue
        nodes_by_id[nid] = {
            "label": r.get("label"),
            "properties": dict(r.get("props") or {}),
        }

    table_nodes: dict[str, dict] = {}
    column_nodes: dict[str, dict] = {}
    for nid, node in nodes_by_id.items():
        target = column_nodes if is_column_level_node(node["label"]) else table_nodes
        target[nid] = node

    table_edges: list[dict] = []
    column_edges: list[dict] = []
    for r in edge_rows:
        from_id = r.get("from_id")
        to_id = r.get("to_id")
        edge_type = r.get("edge_type")
        edge = {
            "from_id": from_id,
            "to_id": to_id,
            "type": edge_type,
            "properties": dict(r.get("props") or {}),
        }
        from_node = nodes_by_id.get(from_id, {})
        to_node = nodes_by_id.get(to_id, {})
        is_column = is_column_level_node(from_node.get("label") or "") or is_column_level_node(
            to_node.get("label") or ""
        )
        (column_edges if is_column else table_edges).append(edge)

    return {
        "nodes_by_id": nodes_by_id,
        "table_level": {"nodes": table_nodes, "edges": table_edges},
        "column_level": {"nodes": column_nodes, "edges": column_edges},
    }


def read_goal_metadata(goal_id: str) -> dict:
    """Pull tb_goals row + ticket counts. spec carries model + role config."""
    with UnscopedSessionContext("dkg_capture_meta") as session:
        goal = session.execute(
            text(
                "SELECT id::text, status, created_at, started_at, updated_at, "
                "project_id::text, spec "
                "FROM tb_goals WHERE id = :gid"
            ),
            {"gid": goal_id},
        ).mappings().one_or_none()
        if goal is None:
            raise SystemExit(f"goal_id {goal_id} not found in tb_goals")
        ticket_counts = session.execute(
            text(
                "SELECT status, count(*) AS n FROM tb_tickets "
                "WHERE goal_id = :gid GROUP BY status ORDER BY status"
            ),
            {"gid": goal_id},
        ).mappings().all()
    spec = goal["spec"] or {}
    roles = spec.get("roles") or []
    role_models = {
        r.get("name"): (r.get("llm_config") or {}).get("model") for r in roles
    }
    return {
        "goal_id": goal["id"],
        "status": goal["status"],
        "created_at": goal["created_at"].isoformat() if goal["created_at"] else None,
        "started_at": goal["started_at"].isoformat() if goal["started_at"] else None,
        "updated_at": goal["updated_at"].isoformat() if goal["updated_at"] else None,
        "project_id": goal["project_id"],
        "default_model": spec.get("llm_config", {}).get("model"),
        "role_models": role_models,
        "ticket_counts": {row["status"]: row["n"] for row in ticket_counts},
    }


def read_upsert_log(goal_id: str) -> list[dict]:
    """Every upsert_nodes_and_edges call for this goal, in order."""
    with UnscopedSessionContext("dkg_capture_log") as session:
        rows = session.execute(
            text(
                "SELECT seq, role, ticket_id::text, run_id::text, created_at, "
                "       parent_run_id::text, parent_tool_call_id, payload "
                "FROM tb_agent_activities "
                "WHERE goal_id = :gid "
                "  AND event_kind = 'tool_call_start' "
                "  AND payload #>> '{payload,tool_use_request,name}' = :tool "
                "ORDER BY created_at, seq"
            ),
            {"gid": goal_id, "tool": UPSERT_TOOL_NAME},
        ).mappings().all()

    calls: list[dict] = []
    for row in rows:
        payload = row["payload"] or {}
        tool_input = (
            payload.get("payload", {})
            .get("tool_use_request", {})
            .get("input", {})
        ) or {}
        tool_use_id = (
            payload.get("payload", {})
            .get("tool_use_request", {})
            .get("id")
        )
        nodes = tool_input.get("nodes") or []
        edges = tool_input.get("edges") or []
        # Normalize edge properties — some upserts omit the key entirely.
        normalized_edges = []
        for e in edges:
            normalized_edges.append(
                {
                    "from_id": e.get("from_id"),
                    "to_id": e.get("to_id"),
                    "edge_type": e.get("edge_type"),
                    "properties": dict(e.get("properties") or {}),
                }
            )
        calls.append(
            {
                "seq": row["seq"],
                "role": row["role"],
                "ticket_id": row["ticket_id"],
                "run_id": row["run_id"],
                "created_at": row["created_at"].isoformat()
                if row["created_at"]
                else None,
                "parent_run_id": row["parent_run_id"],
                "parent_tool_call_id": row["parent_tool_call_id"],
                "tool_use_id": tool_use_id,
                "nodes": nodes,
                "edges": normalized_edges,
            }
        )
    return calls


def reconstruct_end_state(calls: list[dict]) -> dict:
    """Replay upserts with last-write-wins on (node id) and (from,to,type)."""
    node_state: dict[str, dict] = {}
    edge_state: dict[str, dict] = {}
    node_upsert_counts: Counter[str] = Counter()
    edge_upsert_counts: Counter[str] = Counter()

    for call in calls:
        for n in call["nodes"]:
            nid = n.get("id")
            if nid is None:
                continue
            node_state[nid] = {
                "label": n.get("label"),
                "properties": dict(n.get("properties") or {}),
                "last_seq": call["seq"],
                "last_role": call["role"],
                "last_ticket_id": call["ticket_id"],
            }
            node_upsert_counts[nid] += 1
        for e in call["edges"]:
            key = edge_key(e["from_id"], e["to_id"], e["edge_type"])
            edge_state[key] = {
                "from_id": e["from_id"],
                "to_id": e["to_id"],
                "type": e["edge_type"],
                "properties": dict(e["properties"] or {}),
                "last_seq": call["seq"],
                "last_role": call["role"],
                "last_ticket_id": call["ticket_id"],
            }
            edge_upsert_counts[key] += 1

    return {
        "nodes": node_state,
        "edges": edge_state,
        "node_upsert_counts": dict(node_upsert_counts),
        "edge_upsert_counts": dict(edge_upsert_counts),
    }


def cross_check_log_vs_live(reconstructed: dict, live_nodes: dict[str, dict],
                            live_edges: list[dict]) -> dict:
    """Surface upserts that did not land in the live DKG (server rejected)."""
    live_node_ids = set(live_nodes.keys())
    live_edge_keys = {
        edge_key(e["from_id"], e["to_id"], e["type"]) for e in live_edges
    }
    upserted_node_ids = set(reconstructed["nodes"].keys())
    upserted_edge_keys = set(reconstructed["edges"].keys())

    return {
        "nodes_upserted_not_in_live": sorted(upserted_node_ids - live_node_ids),
        "nodes_in_live_not_upserted": sorted(live_node_ids - upserted_node_ids),
        "edges_upserted_not_in_live": sorted(upserted_edge_keys - live_edge_keys),
        "edges_in_live_not_upserted": sorted(live_edge_keys - upserted_edge_keys),
    }


def render_summary_md(label: str, goal_meta: dict, live: dict, log: list,
                      reconstructed: dict, cross_check: dict) -> str:
    """Short markdown digest, scoped at the eyeball-friendly level."""
    parts: list[str] = []
    parts.append(f"# DKG capture — {label}\n\n")
    parts.append(f"- Captured: {datetime.now(UTC).isoformat(timespec='seconds')}\n")
    parts.append(f"- Goal id: `{goal_meta['goal_id']}`\n")
    parts.append(f"- Status: `{goal_meta['status']}`\n")
    parts.append(f"- Default model: `{goal_meta.get('default_model')}`\n")
    if goal_meta.get("role_models"):
        parts.append("- Role models:\n")
        for role, model in sorted(goal_meta["role_models"].items()):
            parts.append(f"  - `{role}`: `{model}`\n")
    if goal_meta.get("ticket_counts"):
        parts.append("- Tickets by status:\n")
        for status, n in goal_meta["ticket_counts"].items():
            parts.append(f"  - `{status}`: {n}\n")
    parts.append(f"- Upsert calls: {len(log)}\n\n")

    parts.append("## Live DKG — node counts by label\n\n")
    label_counts: Counter[str] = Counter()
    for n in live["nodes_by_id"].values():
        label_counts[n["label"]] += 1
    for lbl, n in label_counts.most_common():
        parts.append(f"- `{lbl}`: {n}\n")
    parts.append("\n")

    parts.append("## Live DKG — edge counts by type\n\n")
    edge_type_counts: Counter[str] = Counter()
    for e in live["table_level"]["edges"]:
        edge_type_counts[e["type"]] += 1
    for e in live["column_level"]["edges"]:
        edge_type_counts[e["type"]] += 1
    for typ, n in edge_type_counts.most_common():
        parts.append(f"- `{typ}`: {n}\n")
    parts.append("\n")

    parts.append("## Live DKG — table-level vs column-level\n\n")
    parts.append(
        f"- Table-level: {len(live['table_level']['nodes'])} nodes, "
        f"{len(live['table_level']['edges'])} edges\n"
    )
    parts.append(
        f"- Column-level: {len(live['column_level']['nodes'])} nodes, "
        f"{len(live['column_level']['edges'])} edges\n\n"
    )

    parts.append("## Upsert iteration — top 10 most-rewritten nodes\n\n")
    top_nodes = sorted(
        reconstructed["node_upsert_counts"].items(), key=lambda kv: -kv[1]
    )[:10]
    if top_nodes:
        for nid, count in top_nodes:
            parts.append(f"- `{nid}` — {count} upserts\n")
    else:
        parts.append("- (none)\n")
    parts.append("\n")

    parts.append("## Log vs live — cross-check\n\n")
    n_upsert_not_live = len(cross_check["nodes_upserted_not_in_live"])
    n_live_not_upsert = len(cross_check["nodes_in_live_not_upserted"])
    e_upsert_not_live = len(cross_check["edges_upserted_not_in_live"])
    e_live_not_upsert = len(cross_check["edges_in_live_not_upserted"])
    parts.append(
        f"- Nodes upserted but not in live: {n_upsert_not_live} "
        "(server rejected or superseded by cleanup)\n"
    )
    parts.append(
        f"- Nodes in live but never upserted: {n_live_not_upsert} "
        "(deterministic import: tracker / topic File nodes)\n"
    )
    parts.append(f"- Edges upserted but not in live: {e_upsert_not_live}\n")
    parts.append(f"- Edges in live but never upserted: {e_live_not_upsert}\n")
    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goal-id", required=True, help="UUID of the bolt-topic-dkg goal")
    parser.add_argument("--run-dir", type=Path, required=True,
                        help="Output directory for the bundle (live.json, log.json, summary.md)")
    parser.add_argument("--org-id", type=int, default=DEFAULT_ORG_ID)
    parser.add_argument("--label", default=None,
                        help="Human label for this run. Defaults to RUN_DIR basename.")
    args = parser.parse_args()

    label = args.label or args.run_dir.name
    args.run_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{label}] reading goal metadata", file=sys.stderr)
    goal_meta = read_goal_metadata(args.goal_id)

    print(f"[{label}] reading upsert log", file=sys.stderr)
    calls = read_upsert_log(args.goal_id)
    reconstructed = reconstruct_end_state(calls)

    print(f"[{label}] reading live DKG", file=sys.stderr)
    live = read_live_graph(args.org_id)

    cross_check = cross_check_log_vs_live(
        reconstructed,
        {**live["table_level"]["nodes"], **live["column_level"]["nodes"]},
        live["table_level"]["edges"] + live["column_level"]["edges"],
    )

    captured_at = datetime.now(UTC).isoformat(timespec="seconds")

    live_path = args.run_dir / "live.json"
    log_path = args.run_dir / "log.json"
    summary_path = args.run_dir / "summary.md"

    live_path.write_text(json.dumps({
        "label": label,
        "captured_at": captured_at,
        "org_id": args.org_id,
        "goal_id": args.goal_id,
        "table_level": live["table_level"],
        "column_level": live["column_level"],
    }, indent=2, sort_keys=True, default=str))

    log_path.write_text(json.dumps({
        "label": label,
        "captured_at": captured_at,
        "org_id": args.org_id,
        "goal_meta": goal_meta,
        "upsert_calls": calls,
        "reconstructed_end_state": reconstructed,
        "log_vs_live": cross_check,
    }, indent=2, sort_keys=True, default=str))

    summary_path.write_text(
        render_summary_md(label, goal_meta, live, calls, reconstructed, cross_check)
    )

    print(f"[{label}] wrote {live_path}", file=sys.stderr)
    print(f"[{label}] wrote {log_path}", file=sys.stderr)
    print(f"[{label}] wrote {summary_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
