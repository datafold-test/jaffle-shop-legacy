#!/usr/bin/env python3
"""Group SQL files in old/phase1/output by basename + propose ownership signals.

The customer-supplied phase 1 tree contains the same SQL file copied into
multiple <Domain>/<Topic>/ folders. This script identifies each logical
"operation" (one row per distinct basename), lists where it appears, and for
multi-placement operations computes two non-authoritative signals that hint at
the likely owning (domain, topic). These signals are decision aids for the
customer's review — they are not authoritative.

Inputs
------
  --root             path to old/phase1/output
  --sources-targets  path to sql_sources_targets.csv (needed for the lineage signal)

Output
------
  --out   CSV with columns:
            operation               basename of the .sql file
            n_copies                how many physical files share this basename
            n_domain_topics         number of distinct (domain, topic) folders
            domain_topics           "; "-joined list of <Domain>|<Topic>
            relative_paths          "; "-joined list of paths relative to --root
            content_md5             md5 of one copy
            all_copies_identical    "yes" if every copy hashes the same, else "no"
            name_signal_topic       proposed owner from filename token overlap (empty if no clear winner)
            lineage_signal_topic    proposed owner from uniquely-placed neighbors (empty if no clear winner)
            signals_agree           "yes"/"no" if both signals fired; empty otherwise

Signal definitions
------------------
  name_signal_topic
    Tokenise the target table + workflow segments of the filename. Score each
    candidate placement by token overlap with its <Domain> <Topic> name. Pick
    the unique top scorer (must be >0 and beat the runner-up).

  lineage_signal_topic
    For the file's target table T, count uniquely-placed sibling files (files
    whose basename appears in exactly one (domain, topic) folder) that touch
    T as either source or target. Pick the candidate placement with the most
    such neighbors (must be >0 and beat the runner-up).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
from collections import defaultdict
from pathlib import Path


# Schema/suffix tokens that never disambiguate one topic from another
NAME_STOPWORDS = {
    "ib", "ia", "g", "dim", "fact", "stm", "lkp", "key", "map", "dim_key_map",
    "integration", "base_model", "ebs", "nsap", "anios", "cdln",
    "delete", "to", "from", "and", "of", "the", "ec",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
}


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def tokens(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", s.lower()) if t and t not in NAME_STOPWORDS}


def filename_target_workflow_tokens(basename: str) -> set[str]:
    """Extract tokens from <target>__<source>__<workflow> portions of the filename.

    Filename pattern: <target_short>__<full_target>__<source>__<workflow>__<step>.sql
    """
    parts = basename[:-4].split("__")
    target = parts[1] if len(parts) >= 2 else parts[0]
    workflow = parts[-2] if len(parts) >= 5 else ""
    return tokens(target) | tokens(workflow)


def topic_tokens(domain_topic: str) -> set[str]:
    return tokens(domain_topic)


def best_unique(scores: dict[str, int]) -> str:
    """Return the unique top-scoring key with score > 0, else empty string."""
    if not scores:
        return ""
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_key, top_score = ranked[0]
    runner_score = ranked[1][1] if len(ranked) > 1 else 0
    if top_score > 0 and top_score > runner_score:
        return top_key
    return ""


def load_lineage_index(sources_targets_csv: Path):
    """Return (file_placements, file_target, files_touching).

    file_placements   : file_name -> set of "<Domain>|<Topic>"
    file_target       : file_name -> target object (canonical name)
    files_touching    : object   -> set of file_names that reference it (any role)
    """
    file_placements: dict[str, set[str]] = defaultdict(set)
    file_target: dict[str, str] = {}
    files_touching: dict[str, set[str]] = defaultdict(set)
    with sources_targets_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fn = row["file_name"]
            dt = f'{row["domain"].strip()}|{row["topic"].strip()}'
            obj = row["object"]
            file_placements[fn].add(dt)
            files_touching[obj].add(fn)
            if row["role"] == "target":
                file_target[fn] = obj
    return file_placements, file_target, files_touching


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="old/phase1/output directory")
    ap.add_argument(
        "--sources-targets",
        required=True,
        help="sql_sources_targets.csv (for the lineage signal)",
    )
    ap.add_argument("--out", required=True, help="output CSV")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        raise SystemExit(f"root not found: {root}")

    file_placements, file_target, files_touching = load_lineage_index(
        Path(args.sources_targets)
    )

    # Group files by basename
    by_basename: dict[str, list[Path]] = defaultdict(list)
    for p in root.rglob("*.sql"):
        by_basename[p.name].append(p)

    rows = []
    for basename in sorted(by_basename):
        paths = sorted(by_basename[basename])
        domain_topics: list[str] = []
        rel_paths: list[str] = []
        for p in paths:
            rel = p.relative_to(root)
            parts = rel.parts
            if len(parts) >= 3:
                domain, topic = parts[0], parts[1]
            else:
                domain, topic = "?", "?"
            domain_topics.append(f"{domain}|{topic}")
            rel_paths.append(str(rel))
        distinct_dt = sorted(set(domain_topics))

        hashes = [md5_of(p) for p in paths]
        all_same = len(set(hashes)) == 1

        # Ownership signals — only meaningful for multi-placement operations
        name_signal = ""
        lineage_signal = ""
        signals_agree = ""
        if len(distinct_dt) > 1:
            tt = filename_target_workflow_tokens(basename)
            name_scores = {dt: len(tt & topic_tokens(dt)) for dt in distinct_dt}
            name_signal = best_unique(name_scores)

            target_obj = file_target.get(basename)
            if target_obj is not None:
                line_scores: dict[str, int] = {}
                for dt in distinct_dt:
                    n = 0
                    for sibling_fn in files_touching.get(target_obj, ()):
                        sibling_pls = file_placements[sibling_fn]
                        if len(sibling_pls) == 1 and next(iter(sibling_pls)) == dt:
                            n += 1
                    line_scores[dt] = n
                lineage_signal = best_unique(line_scores)

            if name_signal and lineage_signal:
                signals_agree = "yes" if name_signal == lineage_signal else "no"

        rows.append(
            {
                "operation": basename,
                "n_copies": len(paths),
                "n_domain_topics": len(distinct_dt),
                "domain_topics": "; ".join(distinct_dt),
                "relative_paths": "; ".join(rel_paths),
                "content_md5": hashes[0],
                "all_copies_identical": "yes" if all_same else "no",
                "name_signal_topic": name_signal,
                "lineage_signal_topic": lineage_signal,
                "signals_agree": signals_agree,
            }
        )

    rows.sort(key=lambda r: (-r["n_copies"], r["operation"]))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "operation",
                "n_copies",
                "n_domain_topics",
                "domain_topics",
                "relative_paths",
                "content_md5",
                "all_copies_identical",
                "name_signal_topic",
                "lineage_signal_topic",
                "signals_agree",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    n_ops = len(rows)
    n_dup_ops = sum(1 for r in rows if r["n_copies"] > 1)
    n_mismatched = sum(1 for r in rows if r["all_copies_identical"] == "no")
    n_files = sum(r["n_copies"] for r in rows)
    n_name_only = sum(1 for r in rows if r["name_signal_topic"] and not r["lineage_signal_topic"])
    n_lineage_only = sum(1 for r in rows if r["lineage_signal_topic"] and not r["name_signal_topic"])
    n_both_agree = sum(1 for r in rows if r["signals_agree"] == "yes")
    n_both_disagree = sum(1 for r in rows if r["signals_agree"] == "no")
    n_both_silent = sum(
        1 for r in rows
        if r["n_copies"] > 1 and not r["name_signal_topic"] and not r["lineage_signal_topic"]
    )
    print(f"physical .sql files                        : {n_files}")
    print(f"distinct operations                        : {n_ops}")
    print(f"operations with copies                     : {n_dup_ops}")
    print(f"operations with content drift across copies: {n_mismatched}")
    print(f"  signal: filename only                    : {n_name_only}")
    print(f"  signal: lineage only                     : {n_lineage_only}")
    print(f"  signal: both agree                       : {n_both_agree}")
    print(f"  signal: both disagree                    : {n_both_disagree}")
    print(f"  signal: both silent                      : {n_both_silent}")


if __name__ == "__main__":
    main()
