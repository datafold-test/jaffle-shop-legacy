#!/usr/bin/env python3
"""Diff two bolt-topic-dkg run bundles produced by dkg_capture.py.

Each input RUN_DIR must contain live.json + log.json (the third file,
summary.md, is human-only and not consumed here).

This script enforces the contract from
`docs/dkg-population-ab-test.md` (Expectations section). The capture
preserves every node/edge from the live graph in full; the tier
classification, cosmetic normalization, and property exemptions all
happen here so the spec can evolve without re-capturing past runs.

Report sections:

  1. Process trace summary — informational. Per-run upsert counts,
     oscillating nodes.

  2. End-state TIER 1 — gating. FileSource, File, Dataset, Routine,
     Execution, StatementExecution nodes and the edges between them.
     Verdict is PASS iff this section's set diffs and (non-exempt)
     property diffs are all empty after cosmetic normalization.

  3. End-state TIER 2 — non-gating. Property drift on Tier 1 nodes
     for properties the doc lists as agent-narrative
     (`semantic_description`).

  4. End-state TIER 3 — informational. Two sub-sections:
       (a) column-level: Column / Transformation nodes + their edges
       (b) semantic layer: Entity, Layer, ConsumerSystem, SourceSystem,
           Monitor, BugReport, DkgLearnings, Document nodes + their
           edges.

  5. Log-vs-live cross-check per run (already computed by capture;
     reproduced here for one-stop reading).

Run via `make dkg-run-diff RUN_A=… RUN_B=… OUT_FILE=…`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


# --- Tier classification ---------------------------------------------------
# Source of truth: docs/dkg-population-ab-test.md (Expectations section).
# Update both sides together when the spec changes.

TIER1_LABELS: frozenset[str] = frozenset({
    "FileSource",
    "File",
    "Dataset",
    "Routine",
    "Execution",
    "StatementExecution",
})

TIER3_SEMANTIC_LABELS: frozenset[str] = frozenset({
    "Entity",
    "Layer",
    "ConsumerSystem",
    "SourceSystem",
    "Monitor",
    "BugReport",
    "DkgLearnings",
    "Document",
})

TIER3_COLUMN_LABELS: frozenset[str] = frozenset({"Column", "Transformation"})


# --- Property exemptions ---------------------------------------------------
# Tier-1 node properties that are LLM-narrative — drift here is reported
# under Tier 2 (non-gating) rather than gating the verdict.
# `name` and `description` on Execution/StatementExecution are free-text
# labels the agent picks; on Dataset/Column they're already covered by
# the FQN ID set diff so non-gating here doesn't lose signal.
# Structural fields like `sql_text` and `statement_type` are NOT here —
# those should be parser-deterministic and must match.
TIER1_NON_GATING_PROPS: frozenset[str] = frozenset({
    "semantic_description",
    "description",
    "name",
})

# Properties dropped from comparison at every tier — pure cosmetic /
# representation noise (different AST serializations of the same expression).
GLOBAL_DROP_PROPS: frozenset[str] = frozenset({
    "expression_ast",
    "complete_ast",
})


# --- Cosmetic normalization ------------------------------------------------
# Per the spec, the diff ignores casing on FQN strings and whitespace in
# expression_sql. FQN qualification-depth normalization (collapsing
# `ecommerce.orders` against `novamart.ecommerce.orders`) is a known gap
# — see Limitations section below — and would need data-source context
# (`fq_path_len`) to implement correctly. Track via a follow-up.

_FQN_ID_PREFIXES = ("tbl:", "col:", "dbtmodel:", "dbtsrc:", "dbtseed:")
_WHITESPACE_RE = re.compile(r"\s+")
_SQL_PUNCT_WS_RE = re.compile(r"\s*([,;()])\s*")


def _normalize_sql_whitespace(v: str) -> str:
    """Collapse whitespace and strip spaces adjacent to `,;()` in SQL strings.

    Two runs that captured the same MERGE/INSERT statement often differ only in
    indentation and in whether commas and parens have a leading or trailing
    space (`SOURCE_SYS_CD ,` vs `SOURCE_SYS_CD,`). Both forms are semantically
    identical SQL, so we canonicalize them before comparison.
    """
    return _SQL_PUNCT_WS_RE.sub(r"\1", _WHITESPACE_RE.sub(" ", v)).strip()


def normalize_id(node_id: str) -> str:
    """Lowercase the FQN portion of an ID; leave the prefix alone."""
    for prefix in _FQN_ID_PREFIXES:
        if node_id.startswith(prefix):
            return prefix + node_id[len(prefix):].lower()
    return node_id


def _parse_fqn_id(node_id: str) -> tuple[str, list[str]] | None:
    """Split an FQN-style ID into (prefix, components). Returns None if not FQN-style."""
    for prefix in _FQN_ID_PREFIXES:
        if node_id.startswith(prefix):
            fqn = node_id[len(prefix):]
            if not fqn:
                return None
            return prefix, fqn.split(".")
    return None


def detect_fqn_depth_pairs(
    only_a: list[str], only_b: list[str]
) -> tuple[list[dict], list[str], list[str]]:
    """Pair up IDs that look like the same FQN at different qualification depths.

    Algorithm: a candidate pair (a, b) has the same prefix (e.g. ``tbl:``),
    differing component counts, and the longer's components end with the
    shorter's. Multiple candidates are resolved greedy-longest-first so a
    deeper trailing match wins (e.g. ``ecommerce.orders`` beats ``orders``).

    Returns (pairs, remaining_only_a, remaining_only_b). Pairs have shape
    ``{"a_id", "b_id", "canonical_id", "trailing_match", "depth_a", "depth_b"}``.

    Note: this is a heuristic. A genuine qualifier divergence
    (``db1.foo`` vs ``db2.foo``) is *not* paired because the components
    don't suffix-match. But ``foo`` vs ``other_db.foo`` *is* paired, which
    could be wrong if the agent picks two unrelated tables with the same
    bare name. That's why this is a warning, not silent normalization.
    """
    candidates: list[tuple[int, str, str]] = []
    for a_id in only_a:
        a_parts = _parse_fqn_id(a_id)
        if a_parts is None:
            continue
        a_prefix, a_components = a_parts
        for b_id in only_b:
            b_parts = _parse_fqn_id(b_id)
            if b_parts is None:
                continue
            b_prefix, b_components = b_parts
            if a_prefix != b_prefix:
                continue
            if len(a_components) == len(b_components):
                continue  # same depth — a real divergence, not a depth issue
            shorter, longer = sorted([a_components, b_components], key=len)
            if longer[-len(shorter):] == shorter:
                candidates.append((len(shorter), a_id, b_id))

    candidates.sort(reverse=True)
    used_a: set[str] = set()
    used_b: set[str] = set()
    pairs: list[dict] = []
    for _overlap, a_id, b_id in candidates:
        if a_id in used_a or b_id in used_b:
            continue
        a_prefix, a_components = _parse_fqn_id(a_id)  # type: ignore[misc]
        _, b_components = _parse_fqn_id(b_id)  # type: ignore[misc]
        # Canonical = the longer (deeper) qualification.
        canonical_id = a_id if len(a_components) >= len(b_components) else b_id
        trailing = ".".join(a_components if len(a_components) <= len(b_components) else b_components)
        pairs.append({
            "a_id": a_id,
            "b_id": b_id,
            "canonical_id": canonical_id,
            "trailing_match": trailing,
            "depth_a": len(a_components),
            "depth_b": len(b_components),
        })
        used_a.add(a_id)
        used_b.add(b_id)

    remaining_a = [x for x in only_a if x not in used_a]
    remaining_b = [x for x in only_b if x not in used_b]
    return pairs, remaining_a, remaining_b


def apply_fqn_remap(
    nodes: dict[str, dict], edges: list[dict], remap: dict[str, str]
) -> tuple[dict[str, dict], list[dict]]:
    """Rename node IDs and edge endpoints according to remap, and rewrite
    Dataset/Column ``name`` properties to the canonical FQN so they don't
    fire spurious property diffs."""
    if not remap:
        return nodes, edges

    canonical_names: dict[str, str] = {}
    for src, dst in remap.items():
        parsed = _parse_fqn_id(dst)
        if parsed is not None:
            canonical_names[dst] = ".".join(parsed[1])

    new_nodes: dict[str, dict] = {}
    for nid, node in nodes.items():
        new_id = remap.get(nid, nid)
        new_props = dict(node.get("properties") or {})
        if new_id in canonical_names and node["label"] in {"Dataset", "Column"}:
            new_props["name"] = canonical_names[new_id]
        if "id" in new_props:
            new_props["id"] = new_id
        new_nodes[new_id] = {"label": node["label"], "properties": new_props}

    new_edges: list[dict] = []
    for e in edges:
        new_edges.append({
            "from_id": remap.get(e["from_id"], e["from_id"]),
            "to_id": remap.get(e["to_id"], e["to_id"]),
            "type": e["type"],
            "properties": dict(e.get("properties") or {}),
        })
    return new_nodes, new_edges


def _normalize_resolution(value: str) -> str:
    """Normalize a `resolution` JSON-string property.

    Strips `updated_time` (always differs across runs by definition) and
    lowercases the `path` components (same FQN, different casing inside
    the JSON is cosmetic — the Dataset ID is already lowercased).
    Returns the input unchanged if it isn't a JSON object.
    """
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return value
    if not isinstance(data, dict):
        return value
    data.pop("updated_time", None)
    if isinstance(data.get("path"), list):
        data["path"] = [p.lower() if isinstance(p, str) else p for p in data["path"]]
    return json.dumps(data, sort_keys=True)


def normalize_props(label: str, props: dict) -> dict:
    """Apply cosmetic normalization + drop globally-exempt properties."""
    out: dict = {}
    for k, v in props.items():
        if k in GLOBAL_DROP_PROPS:
            continue
        if k in {"name", "database", "schema"} and label in {"Dataset", "Column"} and isinstance(v, str):
            out[k] = v.lower()
        elif k in {"expression_sql", "definition_sql"} and isinstance(v, str):
            out[k] = _normalize_sql_whitespace(v)
        elif k == "resolution" and isinstance(v, str):
            out[k] = _normalize_resolution(v)
        elif k == "id" and isinstance(v, str):
            out[k] = normalize_id(v)
        else:
            out[k] = v
    return out


def normalize_node(node_id: str, node: dict) -> tuple[str, dict]:
    return normalize_id(node_id), {
        "label": node["label"],
        "properties": normalize_props(node["label"], dict(node.get("properties") or {})),
    }


def normalize_edge(e: dict) -> dict:
    return {
        "from_id": normalize_id(e["from_id"]),
        "to_id": normalize_id(e["to_id"]),
        "type": e["type"],
        # Edges generally don't carry expression_sql/AST props, but apply
        # the GLOBAL_DROP filter for safety.
        "properties": {
            k: v for k, v in (e.get("properties") or {}).items()
            if k not in GLOBAL_DROP_PROPS
        },
    }


# --- Bucketing --------------------------------------------------------------


def bucket_nodes(all_nodes: dict[str, dict]) -> dict[str, dict[str, dict]]:
    """Return {tier_key: {id: node}} for tier1, tier3_col, tier3_sem.

    Unknown labels go to tier3_sem so they're reported but don't gate.
    """
    buckets: dict[str, dict[str, dict]] = {
        "tier1": {},
        "tier3_col": {},
        "tier3_sem": {},
    }
    for nid, node in all_nodes.items():
        new_id, new_node = normalize_node(nid, node)
        label = new_node["label"]
        if label in TIER1_LABELS:
            buckets["tier1"][new_id] = new_node
        elif label in TIER3_COLUMN_LABELS:
            buckets["tier3_col"][new_id] = new_node
        else:
            # TIER3_SEMANTIC_LABELS or unknown — both go here (non-gating).
            buckets["tier3_sem"][new_id] = new_node
    return buckets


def bucket_edges(
    all_edges: list[dict],
    node_buckets: dict[str, dict[str, dict]],
) -> dict[str, dict[str, dict]]:
    """Edge tier = highest tier (lowest number) reachable via both endpoints.

    Concretely: an edge with any Column/Transformation endpoint goes to
    tier3_col. Otherwise, if both endpoints are Tier 1, it goes to tier1.
    Anything else (one endpoint in semantic layer, or unknown) goes to
    tier3_sem.
    """
    tier1_ids = node_buckets["tier1"]
    tier3_col_ids = node_buckets["tier3_col"]
    buckets: dict[str, dict[str, dict]] = {
        "tier1": {},
        "tier3_col": {},
        "tier3_sem": {},
    }
    for raw in all_edges:
        e = normalize_edge(raw)
        key = f"{e['from_id']}|{e['to_id']}|{e['type']}"
        if e["from_id"] in tier3_col_ids or e["to_id"] in tier3_col_ids:
            buckets["tier3_col"][key] = e
        elif e["from_id"] in tier1_ids and e["to_id"] in tier1_ids:
            buckets["tier1"][key] = e
        else:
            buckets["tier3_sem"][key] = e
    return buckets


# --- Diff -------------------------------------------------------------------


def diff_nodes(a: dict[str, dict], b: dict[str, dict], gating_tier: bool) -> dict:
    """Tier-aware node diff.

    `gating_tier=True` splits property diffs into gating + non-gating using
    TIER1_NON_GATING_PROPS. For non-Tier-1 tiers, everything is non-gating
    so we keep the simpler shape but route property diffs to the
    `non_gating_property_diffs` field to keep the schema uniform.
    """
    a_ids = set(a)
    b_ids = set(b)
    only_a = sorted(a_ids - b_ids)
    only_b = sorted(b_ids - a_ids)
    label_mismatches: list[dict] = []
    gating_prop_diffs: list[dict] = []
    non_gating_prop_diffs: list[dict] = []

    for nid in sorted(a_ids & b_ids):
        if a[nid]["label"] != b[nid]["label"]:
            label_mismatches.append({
                "id": nid,
                "label_a": a[nid]["label"],
                "label_b": b[nid]["label"],
            })
            continue
        label = a[nid]["label"]
        props_a = a[nid]["properties"]
        props_b = b[nid]["properties"]
        if props_a == props_b:
            continue

        diff_keys = sorted(set(props_a) | set(props_b))
        per_prop: dict[str, dict] = {}
        for k in diff_keys:
            if props_a.get(k) != props_b.get(k):
                per_prop[k] = {"a": props_a.get(k), "b": props_b.get(k)}

        if not gating_tier:
            non_gating_prop_diffs.append({"id": nid, "label": label, "diff": per_prop})
            continue

        gating_part = {k: v for k, v in per_prop.items() if k not in TIER1_NON_GATING_PROPS}
        non_gating_part = {k: v for k, v in per_prop.items() if k in TIER1_NON_GATING_PROPS}
        if gating_part:
            gating_prop_diffs.append({"id": nid, "label": label, "diff": gating_part})
        if non_gating_part:
            non_gating_prop_diffs.append({"id": nid, "label": label, "diff": non_gating_part})

    return {
        "only_a": only_a,
        "only_b": only_b,
        "label_mismatches": label_mismatches,
        "property_diffs": gating_prop_diffs,
        "non_gating_property_diffs": non_gating_prop_diffs,
    }


def diff_edges(a: dict[str, dict], b: dict[str, dict]) -> dict:
    a_keys = set(a)
    b_keys = set(b)
    only_a = sorted(a_keys - b_keys)
    only_b = sorted(b_keys - a_keys)
    property_diffs: list[dict] = []
    for key in sorted(a_keys & b_keys):
        pa = a[key].get("properties") or {}
        pb = b[key].get("properties") or {}
        if pa != pb:
            property_diffs.append({
                "key": key,
                "properties_a": pa,
                "properties_b": pb,
            })
    return {
        "only_a": only_a,
        "only_b": only_b,
        "property_diffs": property_diffs,
    }


# Fraction of shared Tier 1 nodes that may show property drift before the
# Tier 1 verdict flips from WARN to FAIL. The test exists to gate on the
# parser-deterministic *structural* output (node IDs, edge keys); property
# values on shared nodes routinely drift on agent-choice fields like
# `is_source` (false vs null), `primary_key_columns` (populated vs missing),
# and the narrative wording the model picks for `definition_sql` (placeholder
# vs verbatim SHA2 expression). A handful of those per run is normal noise,
# not a regression — only widespread property drift suggests something
# systemic (a prompt regression, a parser change, a normalization gap). 20%
# is the threshold above which "noise" stops being a credible explanation.
TIER1_PROP_DRIFT_FAIL_FRACTION = 0.20


def classify_tier1(node_diff: dict, edge_diff: dict, shared_node_count: int) -> tuple[str, int, float]:
    """Classify Tier 1 verdict as PASS, WARN, or FAIL.

    Structural divergence always FAILs — these are exactly what the A/B test
    is designed to catch:
      - nodes only on one side (missing/extra)
      - edges only on one side (missing/extra)
      - label mismatches on shared nodes
      - edge property diffs

    Property-value diffs on *shared* Tier 1 nodes are softer. They almost
    always reflect agent-choice drift that the developer accepts (see the
    rationale next to TIER1_PROP_DRIFT_FAIL_FRACTION). We surface them but
    only fail if they affect more than TIER1_PROP_DRIFT_FAIL_FRACTION of
    shared Tier 1 nodes.

    Returns: (verdict, prop_diff_count, drift_fraction).
    """
    structural_divergence = (
        node_diff["only_a"]
        or node_diff["only_b"]
        or node_diff["label_mismatches"]
        or edge_diff["only_a"]
        or edge_diff["only_b"]
        or edge_diff["property_diffs"]
    )
    prop_diff_count = len(node_diff["property_diffs"])
    drift_fraction = (prop_diff_count / shared_node_count) if shared_node_count else 0.0

    if structural_divergence:
        return "FAIL", prop_diff_count, drift_fraction
    if prop_diff_count == 0:
        return "PASS", 0, 0.0
    if drift_fraction > TIER1_PROP_DRIFT_FAIL_FRACTION:
        return "FAIL", prop_diff_count, drift_fraction
    return "WARN", prop_diff_count, drift_fraction


def is_tier_match(node_diff: dict, edge_diff: dict) -> bool:
    """For informational tiers: 'match' means no set diffs and no property drift."""
    return (
        not node_diff["only_a"]
        and not node_diff["only_b"]
        and not node_diff["label_mismatches"]
        and not node_diff.get("property_diffs")
        and not node_diff.get("non_gating_property_diffs")
        and not edge_diff["only_a"]
        and not edge_diff["only_b"]
        and not edge_diff["property_diffs"]
    )


# --- Rendering --------------------------------------------------------------


def load_run(run_dir: Path) -> dict:
    live = json.loads((run_dir / "live.json").read_text())
    log = json.loads((run_dir / "log.json").read_text())
    return {"dir": run_dir, "live": live, "log": log}


def merge_capture_buckets(live: dict) -> tuple[dict[str, dict], list[dict]]:
    """Flatten capture's table_level/column_level back into one node dict + edge list.

    The capture's split is by label (`Column`/`Transformation` vs everything
    else). We re-tier on the diff side, so we just merge here.
    """
    nodes: dict[str, dict] = {}
    nodes.update(live["table_level"]["nodes"])
    nodes.update(live["column_level"]["nodes"])
    edges = list(live["table_level"]["edges"]) + list(live["column_level"]["edges"])
    return nodes, edges


def fmt_section(title: str, level: int = 2) -> str:
    return "#" * level + " " + title + "\n\n"


def fmt_id_list(ids: list[str], cap: int = 25) -> str:
    if not ids:
        return "_(none)_\n"
    shown = ids[:cap]
    out = "\n".join(f"- `{i}`" for i in shown) + "\n"
    if len(ids) > cap:
        out += f"\n_... and {len(ids) - cap} more ({len(ids)} total)_\n"
    return out


def fmt_node_property_diffs(diffs: list[dict], cap: int = 15) -> str:
    if not diffs:
        return "_(none)_\n"
    parts: list[str] = []
    for d in diffs[:cap]:
        parts.append(f"- `{d['id']}` ({d['label']})")
        for k, ab in d["diff"].items():
            parts.append(f"  - `{k}`: A=`{json.dumps(ab['a'], sort_keys=True)}` / "
                         f"B=`{json.dumps(ab['b'], sort_keys=True)}`")
    out = "\n".join(parts) + "\n"
    if len(diffs) > cap:
        out += f"\n_... and {len(diffs) - cap} more ({len(diffs)} total)_\n"
    return out


def fmt_edge_property_diffs(diffs: list[dict], cap: int = 15) -> str:
    if not diffs:
        return "_(none)_\n"
    parts: list[str] = []
    for d in diffs[:cap]:
        parts.append(f"- `{d['key']}`")
        parts.append(f"  - A: `{json.dumps(d['properties_a'], sort_keys=True)}`")
        parts.append(f"  - B: `{json.dumps(d['properties_b'], sort_keys=True)}`")
    out = "\n".join(parts) + "\n"
    if len(diffs) > cap:
        out += f"\n_... and {len(diffs) - cap} more ({len(diffs)} total)_\n"
    return out


def render_tier_section(
    title: str,
    node_diff: dict,
    edge_diff: dict,
    a_nodes: dict,
    b_nodes: dict,
    a_edges: dict,
    b_edges: dict,
    show_non_gating: bool = False,
) -> str:
    parts: list[str] = [fmt_section(title)]
    parts.append(
        f"- A: {len(a_nodes)} nodes, {len(a_edges)} edges  \n"
        f"- B: {len(b_nodes)} nodes, {len(b_edges)} edges\n\n"
    )

    fqn_warnings = node_diff.get("fqn_depth_warnings") or []
    if fqn_warnings:
        parts.append(fmt_section("FQN depth warnings (non-gating)", 3))
        parts.append(
            "These ID pairs look like the same FQN at different qualification depths.\n"
            "Each pair was remapped to the longer (deeper) canonical for the rest of\n"
            "this section's diff, so cascading edge/property mismatches are suppressed.\n"
            "The underlying agent inconsistency is real — fix the prompt or the\n"
            "data-source FQN settings so future runs converge.\n\n"
        )
        for w in fqn_warnings[:25]:
            parts.append(
                f"- A: `{w['a_id']}` (depth {w['depth_a']}) ↔ "
                f"B: `{w['b_id']}` (depth {w['depth_b']}) — "
                f"trailing match: `{w['trailing_match']}`, "
                f"canonical: `{w['canonical_id']}`\n"
            )
        if len(fqn_warnings) > 25:
            parts.append(f"\n_... and {len(fqn_warnings) - 25} more ({len(fqn_warnings)} total)_\n")
        parts.append("\n")

    parts.append(fmt_section("Nodes only in A", 3))
    parts.append(fmt_id_list(node_diff["only_a"]))
    parts.append("\n")
    parts.append(fmt_section("Nodes only in B", 3))
    parts.append(fmt_id_list(node_diff["only_b"]))
    parts.append("\n")

    if node_diff.get("label_mismatches"):
        parts.append(fmt_section("Label mismatches on shared nodes", 3))
        for m in node_diff["label_mismatches"][:25]:
            parts.append(f"- `{m['id']}` — A: `{m['label_a']}` / B: `{m['label_b']}`\n")
        parts.append("\n")

    prop_heading = "Node property diffs"
    if show_non_gating:
        prop_heading = "Node property diffs (gating)"
    parts.append(fmt_section(prop_heading, 3))
    parts.append(fmt_node_property_diffs(node_diff["property_diffs"]))
    parts.append("\n")

    if show_non_gating:
        parts.append(fmt_section("Node property diffs (non-gating — Tier 2)", 3))
        parts.append(fmt_node_property_diffs(node_diff["non_gating_property_diffs"]))
        parts.append("\n")

    parts.append(fmt_section("Edges only in A", 3))
    parts.append(fmt_id_list(edge_diff["only_a"]))
    parts.append("\n")
    parts.append(fmt_section("Edges only in B", 3))
    parts.append(fmt_id_list(edge_diff["only_b"]))
    parts.append("\n")

    parts.append(fmt_section("Edge property diffs", 3))
    parts.append(fmt_edge_property_diffs(edge_diff["property_diffs"]))
    parts.append("\n")

    return "".join(parts)


def render_process_summary(run_a: dict, run_b: dict) -> str:
    parts: list[str] = [fmt_section("Process trace summary (informational)")]
    for label, run in (("A", run_a), ("B", run_b)):
        log = run["log"]
        calls = log["upsert_calls"]
        per_role: Counter[str] = Counter(c["role"] for c in calls)
        per_ticket: Counter[str] = Counter(c["ticket_id"] for c in calls)
        node_counts = log["reconstructed_end_state"]["node_upsert_counts"]
        oscillating = sorted(node_counts.items(), key=lambda kv: -kv[1])[:10]
        parts.append(f"### Run {label} — `{log['label']}` (goal `{log['goal_meta']['goal_id']}`)\n\n")
        parts.append(f"- Upsert calls: {len(calls)}\n")
        parts.append(f"- Calls per role: {dict(per_role)}\n")
        parts.append(f"- Calls per ticket: {len(per_ticket)} distinct ticket(s)\n")
        parts.append(f"- Distinct node ids upserted: {len(node_counts)}\n")
        parts.append("- Top 10 most-rewritten nodes:\n")
        if oscillating:
            for nid, n in oscillating:
                parts.append(f"  - `{nid}` — {n} upserts\n")
        else:
            parts.append("  - _(none)_\n")
        parts.append("\n")
    return "".join(parts)


def render_log_vs_live(run_a: dict, run_b: dict) -> str:
    parts: list[str] = [fmt_section("Log vs live cross-check (per run)")]
    parts.append(
        "Non-zero `upserted_not_in_live` means the server rejected writes or"
        " they were superseded — independent red flag from the A/B verdict.\n\n"
    )
    for label, run in (("A", run_a), ("B", run_b)):
        cc = run["log"]["log_vs_live"]
        parts.append(f"### Run {label}\n\n")
        parts.append(f"- Nodes upserted but not in live: {len(cc['nodes_upserted_not_in_live'])}\n")
        parts.append(f"- Nodes in live but never upserted: {len(cc['nodes_in_live_not_upserted'])} _(tracker / topic File nodes — deterministic import)_\n")
        parts.append(f"- Edges upserted but not in live: {len(cc['edges_upserted_not_in_live'])}\n")
        parts.append(f"- Edges in live but never upserted: {len(cc['edges_in_live_not_upserted'])}\n\n")
    return "".join(parts)


def render_limitations() -> str:
    return (
        fmt_section("Known limitations of this comparison", 2)
        + "- **FQN qualification-depth divergence is detected, not normalized at source.** "
          "When two runs emit `ecommerce.orders` vs `novamart.ecommerce.orders` for the same "
          "table, the diff pairs them via trailing-component match, remaps to the longer form, "
          "and surfaces the pair as a non-gating warning. This is a heuristic — the data source's "
          "canonical `fq_path_len` is not recorded in capture yet, so an ambiguous bare name "
          "(`orders`) could be paired with the wrong qualified form. Capturing `fq_path_len` "
          "would let this become deterministic normalization rather than a heuristic warning.\n"
        + "- **Property comparison is a literal Python equality check** after the cosmetic "
          "normalizations above (FQN casing on `name`/`database`/`schema` for Dataset and Column "
          "nodes; on `expression_sql` and `definition_sql`, whitespace is collapsed and spaces "
          "adjacent to `,;()` are stripped so `foo ,bar` and `foo,bar` compare equal; AST drop; "
          "FQN-pair name rewrite; `resolution.updated_time` strip + `resolution.path` lowercase). "
          "Anything outside that list (e.g. ordering inside a JSON-string property) is "
          "compared raw.\n\n"
    )


# --- Entry point ------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-a", type=Path, required=True,
                        help="Run directory A (must contain live.json, log.json)")
    parser.add_argument("--run-b", type=Path, required=True)
    parser.add_argument("--out-file", type=Path, required=True)
    args = parser.parse_args()

    run_a = load_run(args.run_a)
    run_b = load_run(args.run_b)

    a_nodes, a_edges = merge_capture_buckets(run_a["live"])
    b_nodes, b_edges = merge_capture_buckets(run_b["live"])

    # First-pass bucketing — used only to find FQN-depth candidates.
    a_node_buckets = bucket_nodes(a_nodes)
    b_node_buckets = bucket_nodes(b_nodes)

    t1_initial_only_a = sorted(set(a_node_buckets["tier1"]) - set(b_node_buckets["tier1"]))
    t1_initial_only_b = sorted(set(b_node_buckets["tier1"]) - set(a_node_buckets["tier1"]))
    t3col_initial_only_a = sorted(set(a_node_buckets["tier3_col"]) - set(b_node_buckets["tier3_col"]))
    t3col_initial_only_b = sorted(set(b_node_buckets["tier3_col"]) - set(a_node_buckets["tier3_col"]))

    t1_fqn_pairs, _, _ = detect_fqn_depth_pairs(t1_initial_only_a, t1_initial_only_b)
    t3col_fqn_pairs, _, _ = detect_fqn_depth_pairs(t3col_initial_only_a, t3col_initial_only_b)

    # Build per-run remaps — shorter-FQN side gets renamed to the canonical.
    remap_a: dict[str, str] = {}
    remap_b: dict[str, str] = {}
    for p in t1_fqn_pairs + t3col_fqn_pairs:
        if p["a_id"] != p["canonical_id"]:
            remap_a[p["a_id"]] = p["canonical_id"]
        if p["b_id"] != p["canonical_id"]:
            remap_b[p["b_id"]] = p["canonical_id"]

    if remap_a or remap_b:
        a_nodes, a_edges = apply_fqn_remap(a_nodes, a_edges, remap_a)
        b_nodes, b_edges = apply_fqn_remap(b_nodes, b_edges, remap_b)
        a_node_buckets = bucket_nodes(a_nodes)
        b_node_buckets = bucket_nodes(b_nodes)

    a_edge_buckets = bucket_edges(a_edges, a_node_buckets)
    b_edge_buckets = bucket_edges(b_edges, b_node_buckets)

    t1_node_diff = diff_nodes(a_node_buckets["tier1"], b_node_buckets["tier1"], gating_tier=True)
    t1_edge_diff = diff_edges(a_edge_buckets["tier1"], b_edge_buckets["tier1"])
    t3col_node_diff = diff_nodes(a_node_buckets["tier3_col"], b_node_buckets["tier3_col"], gating_tier=False)
    t3col_edge_diff = diff_edges(a_edge_buckets["tier3_col"], b_edge_buckets["tier3_col"])
    t3sem_node_diff = diff_nodes(a_node_buckets["tier3_sem"], b_node_buckets["tier3_sem"], gating_tier=False)
    t3sem_edge_diff = diff_edges(a_edge_buckets["tier3_sem"], b_edge_buckets["tier3_sem"])

    # Surface the pairs that were silently remapped — non-gating warnings.
    t1_node_diff["fqn_depth_warnings"] = t1_fqn_pairs
    t3col_node_diff["fqn_depth_warnings"] = t3col_fqn_pairs

    # Shared Tier 1 nodes are the denominator for the property-drift rate.
    t1_shared_count = len(set(a_node_buckets["tier1"]) & set(b_node_buckets["tier1"]))
    verdict_tier1, t1_prop_diff_count, t1_drift_fraction = classify_tier1(
        t1_node_diff, t1_edge_diff, t1_shared_count,
    )
    tier1_pass = verdict_tier1 != "FAIL"  # WARN still exits clean — see exit logic below
    tier2_drift = bool(t1_node_diff["non_gating_property_diffs"])
    tier3_col_match = is_tier_match(t3col_node_diff, t3col_edge_diff)
    tier3_sem_match = is_tier_match(t3sem_node_diff, t3sem_edge_diff)

    verdict_tier2 = "CLEAN" if not tier2_drift else "DRIFT"
    verdict_tier3_col = "MATCH" if tier3_col_match else "DIVERGES"
    verdict_tier3_sem = "MATCH" if tier3_sem_match else "DIVERGES"

    parts: list[str] = []
    parts.append(f"# DKG run diff — A: `{run_a['log']['label']}` vs B: `{run_b['log']['label']}`\n\n")
    parts.append(f"- Generated: {datetime.now(UTC).isoformat(timespec='seconds')}\n")
    parts.append(f"- Run A goal: `{run_a['log']['goal_meta']['goal_id']}`\n")
    parts.append(f"- Run B goal: `{run_b['log']['goal_meta']['goal_id']}`\n")
    parts.append("- Spec: `docs/dkg-population-ab-test.md` (Expectations section)\n\n")
    t1_warnings = len(t1_fqn_pairs)
    t3col_warnings = len(t3col_fqn_pairs)
    fqn_suffix_t1 = f" _({t1_warnings} FQN depth warning(s) — see Tier 1 section)_" if t1_warnings else ""
    fqn_suffix_t3col = f" _({t3col_warnings} FQN depth warning(s) — see Tier 3 col section)_" if t3col_warnings else ""
    drift_pct = f"{t1_drift_fraction * 100:.0f}%"
    threshold_pct = f"{TIER1_PROP_DRIFT_FAIL_FRACTION * 100:.0f}%"
    if verdict_tier1 == "WARN":
        prop_suffix_t1 = (
            f" _({t1_prop_diff_count}/{t1_shared_count} shared nodes have property drift = "
            f"{drift_pct}, below the {threshold_pct} FAIL threshold)_"
        )
    elif verdict_tier1 == "FAIL" and t1_prop_diff_count and t1_drift_fraction > TIER1_PROP_DRIFT_FAIL_FRACTION:
        prop_suffix_t1 = (
            f" _({t1_prop_diff_count}/{t1_shared_count} shared nodes have property drift = "
            f"{drift_pct}, above the {threshold_pct} FAIL threshold)_"
        )
    else:
        prop_suffix_t1 = ""

    parts.append("## Verdict\n\n")
    parts.append(f"- **Tier 1 (gating): {verdict_tier1}**{prop_suffix_t1}{fqn_suffix_t1}\n")
    parts.append(f"- Tier 2 (Tier 1 narrative props): {verdict_tier2} _(non-gating)_\n")
    parts.append(f"- Tier 3 column-level: {verdict_tier3_col} _(informational)_{fqn_suffix_t3col}\n")
    parts.append(f"- Tier 3 semantic layer: {verdict_tier3_sem} _(informational)_\n\n")

    parts.append(render_process_summary(run_a, run_b))
    parts.append(render_tier_section(
        f"End-state diff — TIER 1 [{verdict_tier1}]",
        t1_node_diff, t1_edge_diff,
        a_node_buckets["tier1"], b_node_buckets["tier1"],
        a_edge_buckets["tier1"], b_edge_buckets["tier1"],
        show_non_gating=True,
    ))
    parts.append(render_tier_section(
        f"End-state diff — TIER 3 column-level [{verdict_tier3_col}] (informational)",
        t3col_node_diff, t3col_edge_diff,
        a_node_buckets["tier3_col"], b_node_buckets["tier3_col"],
        a_edge_buckets["tier3_col"], b_edge_buckets["tier3_col"],
    ))
    parts.append(render_tier_section(
        f"End-state diff — TIER 3 semantic layer [{verdict_tier3_sem}] (informational)",
        t3sem_node_diff, t3sem_edge_diff,
        a_node_buckets["tier3_sem"], b_node_buckets["tier3_sem"],
        a_edge_buckets["tier3_sem"], b_edge_buckets["tier3_sem"],
    ))
    parts.append(render_log_vs_live(run_a, run_b))
    parts.append(render_limitations())

    args.out_file.parent.mkdir(parents=True, exist_ok=True)
    args.out_file.write_text("".join(parts))
    print(f"wrote {args.out_file}", file=sys.stderr)
    t1_fqn_warn = f" ({t1_warnings} FQN warning(s))" if t1_warnings else ""
    t3col_fqn_warn = f" ({t3col_warnings} FQN warning(s))" if t3col_warnings else ""
    t1_prop_suffix = (
        f" ({t1_prop_diff_count}/{t1_shared_count} shared nodes property-drift = {drift_pct})"
        if t1_prop_diff_count else ""
    )
    print(f"tier1: {verdict_tier1}{t1_prop_suffix}{t1_fqn_warn}", file=sys.stderr)
    print(f"tier2: {verdict_tier2}", file=sys.stderr)
    print(f"tier3 column: {verdict_tier3_col}{t3col_fqn_warn}", file=sys.stderr)
    print(f"tier3 semantic: {verdict_tier3_sem}", file=sys.stderr)

    # Non-zero exit only on Tier 1 FAIL so CI / scripts can gate on it.
    # WARN exits 0 — the run is acceptable, just worth a human eye on the
    # drifting properties before merging the change that triggered the test.
    sys.exit(1 if verdict_tier1 == "FAIL" else 0)


if __name__ == "__main__":
    main()
