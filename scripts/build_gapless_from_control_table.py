#!/usr/bin/env python3
"""Build a GAPLESS legacy-SQL export from the ETL control table dump, organised
into phase1-style <Domain>/<Topic>/ folders.

Source of truth is the control-table parquet (a dump of
`eg_prd_md_db.catalog.md_query_control_table`).

    <out>/<Domain>/<Topic>/<tgt>__<query_id>__<group_id>__<project>__<index>.sql

Placement — borrowed from Ecolab's own `get_dml.py` (the ADO tool that built
old/phase1): we do NOT file an operation by its own target/query_id. Instead we
start from each in-scope mart (a tracker "Target table", which carries a
Domain/Topic) and walk its lineage **upstream**, tagging every producing
operation we pass with that mart's Domain/Topic. An operation reached from marts
in different topics is written into each of them (duplication, exactly like the
ADO export). Files therefore live in the topic of the mart that consumes them.

Where we differ from the ADO tool — and why this is GAPLESS:
  * the ADO tool reads `_STAGE`/`_TEMP` SQL only to "see through" it and never
    saves it (that is the documented reason `ib_workday_time_tracking_stage` was
    missing from phase1). We EMIT every operation we pass, including stage/temp.
  * the ADO tool walks only one IB hop. We recurse through every IB/stage/temp
    layer until we hit a real leaf.

Recursion stops (leaf, nothing emitted) at:
  * `IA_*` tables (the agreed dbt source layer),
  * `*_KEY_MAP` seeds,
  * any other in-scope mart (it is delivered under its own topic),
  * a table in another (source) database with no producer,
  * any table with no producer in the control table.
A no-producer table that lives in a `*_PREP_DB` (and isn't one of the above) is a
real HOLE and is reported.

Operations not reached from any tracker mart (other projects, out of scope) are
still written — to `_NOT_REACHED_FROM_TRACKER/<project>/` — so the export drops
nothing.

It also writes `<out>/tracker_producer_coverage.tsv`: one row per tracker
target — two columns, `Target table` and `producing_code_in_parquet` (yes/no) —
yes when the control table has at least one operation writing that target table.

NOTE — blank target column: the control table leaves `tgt_db_schema_tbl` EMPTY
for ~10% of rows (all `UPDATE`/`DELETE`; the target lives only in the SQL text).
We parse the write target from the SQL (see `resolve_target`); any tool keying
on that column must do the same or it silently loses those producers.

Usage:
    python scripts/build_gapless_from_control_table.py \
        [--parquet old/v2/cache/control_table.parquet] \
        [--tracker docs/tracker/target_tables_per_phase.csv] \
        [--streams docs/streams.csv] [--out old/full_gapless] [--clean]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq


def tail(fqn: str) -> str:
    return str(fqn).strip().strip('"').split(".")[-1].upper()


_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")
_FQN_RE = re.compile(r"\b[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+\b")
_TGT_RE = re.compile(
    r"(?:MERGE\s+INTO|INSERT\s+(?:OVERWRITE\s+)?INTO|UPDATE|DELETE\s+FROM)\s+(\"?[A-Za-z0-9_.\"]+\"?)",
    re.IGNORECASE,
)
# Strip SQL comments before reading targets/sources, so commented-out joins
# (e.g. the dead `base_model.workday_payrate_dim_g` join in the time-tracking
# fact) don't register as real lineage. Same approach as
# extract_sql_sources_targets.py. The emitted .sql keeps the original text.
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT_RE = re.compile(r"--[^\n]*")


def strip_sql_comments(sql: str) -> str:
    return _LINE_COMMENT_RE.sub(" ", _BLOCK_COMMENT_RE.sub(" ", sql or ""))


def slug(s: str) -> str:
    return _UNSAFE.sub("_", str(s).strip().lower()).strip("_")


def folder_safe(s: str) -> str:
    return str(s).strip().replace("/", "-").replace("\\", "-")


def resolve_target(tgt: str, query_text: str, group_id: str) -> str:
    """Bare target name: tgt column, else parse SQL, else group_id (UPDATE rows
    leave the tgt column blank)."""
    if str(tgt).strip() and str(tgt).strip().lower() != "none":
        return tail(tgt)
    m = _TGT_RE.search(query_text or "")
    return tail(m.group(1)) if m else tail(group_id)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parquet", type=Path, default=Path("old/v2/cache/control_table.parquet"))
    ap.add_argument("--tracker", type=Path, default=Path("docs/tracker/target_tables_per_phase.csv"))
    ap.add_argument("--streams", type=Path, default=Path("docs/streams.csv"))
    ap.add_argument("--out", type=Path, default=Path("old/full_gapless"))
    ap.add_argument("--clean", action="store_true")
    args = ap.parse_args()

    # tracker: mart tail -> {(domain, topic)} ; marts = recursion stop-set
    mart_topics: dict[str, set[tuple[str, str]]] = defaultdict(set)
    with open(args.tracker, newline="") as f:
        for r in csv.DictReader(f):
            t = (r["Target table"] or "").strip().upper()
            if t:
                mart_topics[t].add(((r["Domain"] or "").strip() or "UNKNOWN",
                                    (r["Topic"] or "").strip() or "UNKNOWN"))
    marts = set(mart_topics)

    # stream tail -> base table FQN
    stream_base: dict[str, str] = {}
    if args.streams.exists():
        with open(args.streams, newline="") as f:
            for r in csv.DictReader(f):
                stream_base[tail(r["stream"])] = r["underlying_table"]

    # ---- build operations with resolved upstream source refs ----
    df = pq.read_table(args.parquet).to_pandas()
    all_ops: list[dict] = []
    producer_ops: dict[str, list[dict]] = defaultdict(list)
    empty = 0
    for r in df.itertuples(index=False):
        qt = getattr(r, "query_text", None)
        if not qt or not str(qt).strip():
            empty += 1
            continue
        clean = strip_sql_comments(str(qt))  # ignore commented-out tables
        tgt_t = resolve_target(getattr(r, "tgt_db_schema_tbl", ""), clean, getattr(r, "group_id", "") or "")
        # upstream references (FQNs), with streams resolved to their base table
        srcs: set[str] = set()
        for m in _FQN_RE.findall(clean):
            rt = tail(m)
            if rt == tgt_t:
                continue
            if rt.endswith("_STM") or rt in stream_base:
                srcs.add(stream_base.get(rt, m).upper())
            else:
                srcs.add(m.upper())
        idx = getattr(r, "index_value", "")
        try:
            idx = str(int(idx))
        except (TypeError, ValueError):
            idx = slug(idx) or "0"
        op = {
            "id": len(all_ops),
            "tgt": tgt_t,
            "qid": getattr(r, "query_id", "") or "",
            "gid": getattr(r, "group_id", "") or "",
            "project": getattr(r, "project", "") or "UNKNOWN",
            "idx": idx,
            "qt": str(qt),
            "md5": getattr(r, "query_md5", "") or hashlib.md5(str(qt).encode()).hexdigest(),
            "sources": sorted(srcs),
        }
        all_ops.append(op)
        producer_ops[tgt_t].append(op)

    # ---- lineage closure from each mart; tag passed ops with the mart's topic ----
    placements: dict[int, set[tuple[str, str]]] = defaultdict(set)
    holes: set[str] = set()

    def is_source_db(fqn: str) -> bool:
        db = fqn.split(".")[0].upper()
        return not db.endswith("_PREP_DB")  # prep DBs hold producers; others are sources

    def classify_leaf(fqn: str) -> None:
        n = tail(fqn)
        # Not real tables: UDFs (*_FUNC) and orchestration tasks (*_TSK / LOAD_*).
        if n.endswith("_FUNC") or n.endswith("_TSK") or n.startswith("LOAD_"):
            return
        if n.startswith("IA_") or "KEY_MAP" in n or n in marts or is_source_db(fqn):
            return  # expected leaf
        holes.add(fqn)  # prep-layer table with no producer -> real gap

    def close(mart: str, dom: str, top: str) -> None:
        stack = [mart]
        visited: set[str] = set()
        while stack:
            t = stack.pop()
            if t in visited:
                continue
            visited.add(t)
            for op in producer_ops.get(t, []):
                placements[op["id"]].add((dom, top))
                for src in op["sources"]:
                    st = tail(src)
                    if st in visited:
                        continue
                    if st.startswith("IA_") or "KEY_MAP" in st:
                        continue
                    if st in marts and st != mart:
                        continue
                    if st in producer_ops:
                        stack.append(st)
                    else:
                        classify_leaf(src)

    for mart, topics in mart_topics.items():
        for dom, top in topics:
            close(mart, dom, top)

    # ---- write files ----
    out_root = args.out
    if args.clean and out_root.exists():
        shutil.rmtree(out_root)

    written = collisions = 0
    seen: dict[Path, str] = {}
    topics_used: set[tuple[str, str]] = set()
    leftover = 0

    for op in all_ops:
        dests = placements.get(op["id"])
        if dests:
            placement_list = [(folder_safe(d), folder_safe(tp)) for d, tp in sorted(dests)]
        else:
            leftover += 1
            placement_list = [("_NOT_REACHED_FROM_TRACKER", folder_safe(op["project"]))]
        fname = f"{slug(op['tgt'])}__{slug(op['qid'])}__{slug(op['gid'])}__{slug(op['project'])}__{op['idx']}.sql"
        for dom, top in placement_list:
            topics_used.add((dom, top))
            dest_dir = out_root / dom / top
            dest_dir.mkdir(parents=True, exist_ok=True)
            path = dest_dir / fname
            if path in seen:
                if seen[path] == op["md5"]:
                    continue
                collisions += 1
                path = dest_dir / f"{fname[:-4]}__{op['md5'][:8]}.sql"
            seen[path] = op["md5"]
            path.write_text(op["qt"].rstrip() + "\n")
            written += 1

    # ---- tracker coverage CSV: every tracker row + a producer indicator ----
    # "yes" iff the control table has at least one operation that writes this
    # target (using the same SQL-parsed target resolution as the export).
    cov_path = out_root / "tracker_producer_coverage.tsv"
    cov_yes = cov_total = 0
    with open(args.tracker, newline="") as f:
        reader = list(csv.reader(f))
    header, trk_rows = reader[0], reader[1:]
    try:
        ti = header.index("Target table")
    except ValueError:
        ti = 0
    out_root.mkdir(parents=True, exist_ok=True)
    with open(cov_path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["Target table", "producing_code_in_parquet"])
        for row in trk_rows:
            if not row or ti >= len(row) or not row[ti].strip():
                continue
            present = "yes" if tail(row[ti]) in producer_ops else "no"
            cov_total += 1
            cov_yes += present == "yes"
            w.writerow([row[ti], present])

    placed = sum(1 for op in all_ops if placements.get(op["id"]))
    print(f"operations (rows w/ SQL)      : {len(all_ops)}  (+{empty} rows had no SQL)")
    print(f"  reached from a tracker mart : {placed}")
    print(f"  not reached (other projects): {leftover}  -> _NOT_REACHED_FROM_TRACKER/<project>/")
    print(f"sql files written             : {written}  (duplication from shared upstream across topics)")
    print(f"distinct (Domain,Topic) dirs  : {len(topics_used)}")
    print(f"filename collisions suffixed  : {collisions}")
    print(f"tracker coverage csv          : {cov_path}")
    print(f"  tracker targets with producing code in parquet: {cov_yes}/{cov_total}")
    print(f"HOLES (prep-layer table, no producer, in a mart's lineage): {len(holes)}")
    for h in sorted(holes)[:20]:
        print(f"    - {h}")
    print(f"output root                   : {out_root}")


if __name__ == "__main__":
    main()
