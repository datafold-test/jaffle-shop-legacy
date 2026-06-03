#!/usr/bin/env python3
"""Require a `models/audit/<legacy_table>.sql` baseline view for every mart.

Source: fdm-structure ("conversation with Tomasz"). The row-level diff that
validates a translated mart against the legacy Snowflake code does not diff
against the raw legacy `base_model.<legacy_table>` — it diffs against a
specialised view in `models/audit/` that inner-joins the legacy table to
the in-scope sources, filtering out Late Arriving Data. Every mart needs
its baseline.

Naming convention (mirrors `reference/fdm_product/`):
  models/marts/dim_<X>.sql  -> models/audit/<X>_dim_g.sql
  models/marts/fct_<X>.sql  -> models/audit/<X>_fact_g.sql

Marts that don't match `dim_`/`fct_` are ignored — `check_marts_filename.py`
already rejects those.

Repo-wide check; pre-commit invokes with `always_run: true` and
`pass_filenames: false`. Optional first positional arg overrides the project
root (default: `.`).
"""
from __future__ import annotations

import sys
from pathlib import Path


def expected_audit_name(mart_filename: str) -> str | None:
    """Return the audit baseline filename for a mart, or None if not applicable."""
    stem = Path(mart_filename).stem
    if stem.startswith("dim_"):
        return f"{stem[4:]}_dim_g.sql"
    if stem.startswith("fct_"):
        return f"{stem[4:]}_fact_g.sql"
    return None


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path(".")
    marts_dir = root / "models" / "marts"
    audit_dir = root / "models" / "audit"

    if not marts_dir.is_dir():
        return 0

    marts = sorted(p for p in marts_dir.glob("*.sql") if not p.name.startswith("."))
    if not marts:
        return 0

    failures: list[str] = []
    for mart in marts:
        expected_name = expected_audit_name(mart.name)
        if expected_name is None:
            continue  # marts_filename check will flag this separately
        audit_path = audit_dir / expected_name
        if not audit_path.exists():
            failures.append(
                f"{mart.relative_to(root)}: missing audit baseline at "
                f"{audit_path.relative_to(root)}"
            )

    if failures:
        for line in failures:
            print(line, file=sys.stderr)
        print(
            f"\n{len(failures)} mart(s) without a `models/audit/` baseline view. "
            "Each mart with legacy lineage needs a specialised view of its legacy "
            "`base_model.<legacy_table>` (LAD-filtered via inner join to sources) "
            "as the row-level diff baseline.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
