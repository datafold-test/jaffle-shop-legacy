#!/usr/bin/env python3
"""Enforce the canonical model skeleton: file-path header, section-comment
markers, and no redundant pass-through final CTE.

Source: clean-code / staging-layer / marts-layer wiki + ADO review
        (Tomasz Kaczmarek, fdm_product PR #37208, threads 166351-166355).

Checks (per .sql model; `models/audit/**` and `_migration/**` are excluded by
the pre-commit `files:`/`exclude:` config):

  1. Header (166352) — line 1 must be a comment with the model's own
     repo-relative path, e.g. `-- models/marts/dim_product_sales.sql`, followed
     by a blank line.
  2. Section markers (166353/166354/166355) — every model must contain a
     `-- transformations` marker and a `-- final select` marker, in that order.
     `-- imports` is optional (a model whose first CTE is already a
     transformation — e.g. `dbt_utils.union_relations(...)` — has no separate
     import section), but when present must precede `-- transformations`.
  3. Canonical spelling — stale/variant spellings (`-- final query`,
     `-- final`, `-- import`, `-- transformation`) are flagged so wording stays
     consistent with the wiki house style (`-- final select`). Tomasz's ADO
     comment 166355 wrote "final query"; we read that as a select/query
     transposition of the wiki rule and standardize on `-- final select`.
  4. The `-- final select` marker must be the comment immediately preceding the
     closing `select * from <cte>`.
  5. No redundant final CTE (166351) — the final output CTE must not be a bare
     `select * from <other_cte>` pass-through; select from that CTE directly.
     (The "last statement is `select * from <cte>`" rule itself is enforced
     separately by check_select_star_final.py.)

Placeholder bodies (`TODO(translation):`) are skipped — the translation goal
authors the real SQL.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HEADER_RELPATH = re.compile(r"(?:^|/)(models/.*)$")
FINAL_LINE = re.compile(
    r"^\s*select\s+\*\s+from\s+([a-z_][a-z0-9_]*)\s*;?\s*$", re.IGNORECASE
)
REDUNDANT_BODY = re.compile(
    r"^\s*select\s+\*\s+from\s+[a-z_][a-z0-9_]*\s*$", re.IGNORECASE
)

# canonical section markers (key → exact required spelling)
CANONICAL = {
    "imports": "-- imports",
    "transformations": "-- transformations",
    "final": "-- final select",
}
# stale / variant spellings → canonical key
VARIANTS = {
    "-- import": "imports",
    "-- transformation": "transformations",
    "-- transforms": "transformations",
    "-- final query": "final",
    "-- final": "final",
    "-- final_select": "final",
    "-- final-select": "final",
}


def strip_comments(text: str) -> str:
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"{#.*?#}", "", text, flags=re.DOTALL)
    return text


def _classify_marker(line: str) -> tuple[str | None, bool]:
    """Return (canonical_key, is_variant) for a comment line, or (None, False)
    if it is not a recognized section marker."""
    norm = line.strip().lower()
    norm = re.sub(r"\s+", " ", norm)
    for key, exact in CANONICAL.items():
        if norm == exact:
            return key, False
    if norm in VARIANTS:
        return VARIANTS[norm], True
    return None, False


def _final_cte_body(no_comments: str, cte: str) -> str | None:
    """Extract the balanced-paren body of `<cte> as ( ... )`, or None."""
    m = re.search(rf"\b{re.escape(cte)}\s+as\s*\(", no_comments, re.IGNORECASE)
    if not m:
        return None
    depth, i, start = 1, m.end(), m.end()
    while i < len(no_comments) and depth:
        c = no_comments[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    return no_comments[start : i - 1]


def check(path: Path) -> list[str]:
    raw = path.read_text(errors="replace")
    if "TODO(translation):" in raw:
        return []  # placeholder body — translation goal authors the real SQL

    hits: list[str] = []
    lines = raw.split("\n")

    # 1. header
    rel = HEADER_RELPATH.search(path.as_posix())
    expected_rel = rel.group(1) if rel else path.as_posix()
    expected_header = f"-- {expected_rel}"
    if not lines or lines[0].strip() != expected_header:
        got = lines[0].strip() if lines else "(empty file)"
        hits.append(f"{path}: line 1 must be `{expected_header}` (got: {got!r}).")
    elif len(lines) < 2 or lines[1].strip() != "":
        hits.append(f"{path}: header comment must be followed by a blank line.")

    # 2/3. section markers — collect first occurrence of each canonical key
    seen: dict[str, int] = {}
    for idx, line in enumerate(lines):
        key, is_variant = _classify_marker(line)
        if key is None:
            continue
        if is_variant:
            hits.append(
                f"{path}:{idx + 1}: use `{CANONICAL[key]}` not `{line.strip()}` "
                f"(canonical section marker)."
            )
        seen.setdefault(key, idx)

    if "transformations" not in seen:
        hits.append(f"{path}: missing `-- transformations` section marker.")
    if "final" not in seen:
        hits.append(f"{path}: missing `-- final select` section marker.")

    # ordering: imports < transformations < final (for those present)
    order = [k for k in ("imports", "transformations", "final") if k in seen]
    positioned = sorted(order, key=lambda k: seen[k])
    if order != positioned:
        hits.append(
            f"{path}: section markers out of order — expected "
            f"{' → '.join(CANONICAL[k] for k in order)} to appear top-to-bottom."
        )

    # 4. `-- final select` must immediately precede the final select
    final_idx = None
    final_cte = None
    for idx in range(len(lines) - 1, -1, -1):
        m = FINAL_LINE.match(lines[idx])
        if m:
            final_idx, final_cte = idx, m.group(1)
            break
    if final_idx is not None:
        prev = final_idx - 1
        while prev >= 0 and lines[prev].strip() == "":
            prev -= 1
        if prev < 0 or _classify_marker(lines[prev])[0] != "final":
            hits.append(
                f"{path}:{final_idx + 1}: final `select *` must be immediately "
                f"preceded by a `-- final select` marker."
            )

    # 5. redundant pass-through final CTE
    if final_cte:
        body = _final_cte_body(strip_comments(raw), final_cte)
        if body is not None and REDUNDANT_BODY.match(body.strip()):
            hits.append(
                f"{path}: final CTE `{final_cte}` is a redundant "
                f"`{body.strip()}` pass-through — select from that CTE directly."
            )

    return hits


def main(argv: list[str]) -> int:
    violations: list[str] = []
    for a in argv:
        violations.extend(check(Path(a)))
    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
