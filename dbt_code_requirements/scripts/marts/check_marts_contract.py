#!/usr/bin/env python3
"""Require every mart model to declare public access and an enforced contract.

Source: marts-layer — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/324/050-marts-layer
        + ADO review (Tomasz Kaczmarek, fdm_product PR #37208, thread 166394,
          "major"): "Add contract and `public` access to the models under `/marts`."

Every model declared in a `models/marts/**/_*__models.yml` must carry:

    config:
      access: public
      contract:
        enforced: true

This is a YAML-shape check only — it verifies the keys are present and correct,
not that the built model matches the contract (dbt enforces that at build time).

Requires `pyyaml` (already pulled in by yamllint).
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml required: pip install pyyaml", file=sys.stderr)
    sys.exit(2)


def check_model(file: Path, model: dict) -> list[str]:
    name = model.get("name", "<unnamed>")
    prefix = f"{file}: marts model `{name}`"
    hits: list[str] = []

    config = model.get("config") or {}
    if config.get("access") != "public":
        hits.append(f"{prefix} — missing `config.access: public`.")

    contract = config.get("contract") or {}
    if contract.get("enforced") is not True:
        hits.append(f"{prefix} — missing `config.contract.enforced: true`.")

    return hits


def check(file: Path) -> list[str]:
    try:
        doc = yaml.safe_load(file.read_text(errors="replace"))
    except yaml.YAMLError as e:
        return [f"{file}: YAML parse error: {e}"]
    if not doc or not isinstance(doc, dict):
        return [f"{file}: empty or non-mapping YAML."]
    hits: list[str] = []
    for model in doc.get("models") or []:
        hits.extend(check_model(file, model))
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
