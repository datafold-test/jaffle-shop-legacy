#!/usr/bin/env python3
"""Extract a single sheet from an .xlsx workbook to CSV.

Usage:
    python scripts/xlsx_sheet_to_csv.py --xlsx INPUT.xlsx --sheet "Sheet Name" --csv OUTPUT.csv
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from openpyxl import load_workbook


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xlsx", required=True, type=Path)
    ap.add_argument("--sheet", required=True, help="Sheet/tab name to export")
    ap.add_argument("--csv", required=True, type=Path)
    ap.add_argument(
        "--columns",
        help=(
            "Comma-separated header names to keep (in order). Defaults to all "
            "columns. Use 'Sheet Header:Output Header' to rename a column on the "
            "way out (e.g. 'Sub-phase (lookup):Sub-phase'), which keeps the CSV "
            "schema stable when the source tab renames a column."
        ),
    )
    args = ap.parse_args()

    wb = load_workbook(args.xlsx, data_only=True, read_only=True)
    if args.sheet not in wb.sheetnames:
        raise SystemExit(
            f"Sheet {args.sheet!r} not found. Available: {wb.sheetnames}"
        )
    ws = wb[args.sheet]

    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        raise SystemExit(f"Sheet {args.sheet!r} is empty")

    if args.columns:
        # Each spec is 'Sheet Header' or 'Sheet Header:Output Header'. The source
        # header is what we look up in the sheet; the (optional) alias is what we
        # write to the CSV, so a renamed source column doesn't ripple downstream.
        src_names, out_header = [], []
        for spec in args.columns.split(","):
            src, _, alias = spec.partition(":")
            src = src.strip()
            src_names.append(src)
            out_header.append(alias.strip() if alias.strip() else src)
        missing = [c for c in src_names if c not in header]
        if missing:
            raise SystemExit(
                f"Columns not found in header: {missing}. Available: {list(header)}"
            )
        keep_idx = [header.index(c) for c in src_names]
    else:
        keep_idx = list(range(len(header)))
        out_header = ["" if h is None else h for h in header]

    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with open(args.csv, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(out_header)
        for row in rows_iter:
            picked = [row[i] if i < len(row) else None for i in keep_idx]
            if all(cell is None or cell == "" for cell in picked):
                continue
            writer.writerow(["" if cell is None else cell for cell in picked])
    print(f"Wrote {args.csv} from sheet {args.sheet!r} of {args.xlsx}")


if __name__ == "__main__":
    main()
