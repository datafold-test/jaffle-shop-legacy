#!/usr/bin/env python3
"""Validate the standard `_migration/` folder structure. Required:

    _migration/
      ├── legacy/                          # at least one .sql file
      ├── diff_report.csv                  # row-level diff / reconciliation
      ├── reconciliation_report.md         # validation doc with TPO sign-off
      ├── legacy_to_dbt_mapping.csv        # legacy-object → dbt-model mapping
      └── README.md                        # mentions each of the above

Existence checks: each artifact above must be present; the README must mention
each of the four other artifacts by name.

Content-schema checks (REQUIREMENTS §"Migration folder" → "Artifact content
schemas"):
- `diff_report.csv`: header row matches DIFF_REPORT_HEADER exactly, in order.
- `legacy_to_dbt_mapping.csv`: header row matches MAPPING_HEADER exactly, in order.
- `reconciliation_report.md`: contains the four required `## ` sections in
  order — Summary, Per-mart results, Deltas + anomalies, Sign-off.

Source: fdm-structure — internal FDM-project folder spec; wiki link TBD.

Repo-wide check. Pre-commit invokes with `always_run: true` and
`pass_filenames: false`. Optional first positional arg overrides the migration
root (default: `_migration`).
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

REQUIRED_FILES = [
    ("diff_report.csv", "row-level diff / reconciliation report"),
    ("reconciliation_report.md", "validation document (TPO sign-off)"),
    ("legacy_to_dbt_mapping.csv", "legacy-object to dbt-model mapping"),
    ("README.md", "structure documentation"),
]

# The README must mention each artifact (case-insensitive substring match)
README_MUST_MENTION = [
    "legacy/",
    "diff_report.csv",
    "reconciliation_report.md",
    "legacy_to_dbt_mapping.csv",
]

# Content schemas — per REQUIREMENTS §"Artifact content schemas". Order matters:
# the check enforces exact header rows + exact section order, since downstream
# tooling (reviewer dashboards, future automation) reads positionally.
DIFF_REPORT_HEADER = [
    "mart_name",
    "legacy_fqn",
    "audit_view_path",
    "data_diff_url",
    "data_diff_id",
    "status",
    "notes",
]

MAPPING_HEADER = [
    "legacy_sql_file",
    "legacy_fqn",
    "translated_model_path",
    "translated_dbt_fqn",
]

RECON_SECTIONS = [
    "Summary",
    "Per-mart results",
    "Deltas + anomalies",
    "Sign-off",
]


def _check_csv_header(path: Path, expected: list[str]) -> list[str]:
    """Return violation messages for `path`'s CSV header vs `expected`."""
    try:
        with path.open(newline="", encoding="utf-8") as fh:
            row = next(csv.reader(fh), None)
    except OSError as exc:
        return [f"{path}:1: cannot read CSV header ({exc})."]
    if row is None:
        return [
            f"{path}:1: empty file — first row must be the header "
            f"`{','.join(expected)}`."
        ]
    actual = [c.strip() for c in row]
    if actual != expected:
        return [
            f"{path}:1: header row is `{','.join(actual)}`; "
            f"expected `{','.join(expected)}` (exact match, in order)."
        ]
    return []


def _check_recon_sections(path: Path, expected: list[str]) -> list[str]:
    """Return violation messages for missing / out-of-order H2 sections."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [f"{path}:1: cannot read file ({exc})."]
    found = [
        m.group(1).strip()
        for m in re.finditer(r"^##\s+(.+?)\s*$", text, flags=re.MULTILINE)
    ]
    if found != expected:
        return [
            f"{path}:1: H2 sections are {found!r}; "
            f"expected {expected!r} (exact match, in order)."
        ]
    return []


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path("_migration")
    if not root.is_dir():
        return 0  # no migration in progress; nothing to validate

    violations: list[str] = []

    legacy = root / "legacy"
    if not legacy.is_dir():
        violations.append(f"{legacy}: missing required `legacy/` subdirectory.")
    elif not any(legacy.glob("*.sql")):
        violations.append(f"{legacy}: must contain at least one `.sql` file "
                          f"(original legacy SQL).")

    for name, desc in REQUIRED_FILES:
        f = root / name
        if not f.exists():
            violations.append(f"{f}: missing required {desc}.")

    readme = root / "README.md"
    if readme.exists():
        content = readme.read_text(errors="replace").lower()
        for artifact in README_MUST_MENTION:
            if artifact.lower() not in content:
                violations.append(f"{readme}: doesn't mention `{artifact}` — "
                                  f"README must briefly explain every required "
                                  f"file/folder in this structure.")

    # Content-schema checks gated on file existence — missing-file violations
    # are reported above; don't double-report.
    diff_report = root / "diff_report.csv"
    if diff_report.exists():
        violations.extend(_check_csv_header(diff_report, DIFF_REPORT_HEADER))

    mapping = root / "legacy_to_dbt_mapping.csv"
    if mapping.exists():
        violations.extend(_check_csv_header(mapping, MAPPING_HEADER))

    recon = root / "reconciliation_report.md"
    if recon.exists():
        violations.extend(_check_recon_sections(recon, RECON_SECTIONS))

    for v in violations:
        print(v, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
