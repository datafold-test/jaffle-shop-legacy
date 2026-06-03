#!/usr/bin/env python3
"""Each dbt project must ship a `profiles.yml` at the project root containing
a profile named `default` with a `target:` resolving to an entry in
`outputs:`. Source: `datafold` — the Datafold / dbt Cloud integration
invokes dbt without discovering the profile name from dbt_project.yml,
so projects standardise on the well-known name `default`.

Usage: `check_profiles_yml.py [<project-dir>]` — defaults to cwd.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REQUIRED_PROFILE = "default"


def check(project_dir: Path) -> list[str]:
    profiles = project_dir / "profiles.yml"
    if not profiles.exists():
        return [f"{profiles}: missing — every dbt project must have a profiles.yml at its root."]

    try:
        data = yaml.safe_load(profiles.read_text())
    except yaml.YAMLError as e:
        return [f"{profiles}: invalid YAML — {e}"]

    if not isinstance(data, dict):
        return [f"{profiles}: top level must be a mapping of profile names to profile configs."]

    if REQUIRED_PROFILE not in data:
        other = [k for k in data if k != "config"]
        return [
            f"{profiles}: must contain a profile named {REQUIRED_PROFILE!r} "
            f"(found {other or '(none)'}). Standardised by the Datafold / dbt Cloud integration."
        ]

    errors: list[str] = []
    profile = data[REQUIRED_PROFILE]
    if not isinstance(profile, dict):
        errors.append(f"{profiles}: profile {REQUIRED_PROFILE!r} must be a mapping.")
        return errors
    if "target" not in profile:
        errors.append(f"{profiles}: profile {REQUIRED_PROFILE!r} is missing the required `target:` key (default target).")
    outputs = profile.get("outputs")
    if not isinstance(outputs, dict) or not outputs:
        errors.append(f"{profiles}: profile {REQUIRED_PROFILE!r} is missing a non-empty `outputs:` mapping.")
        return errors
    target = profile.get("target")
    if isinstance(target, str) and "{{" not in target and target not in outputs:
        # `{{ ... }}` is a Jinja expression resolved by dbt at parse time
        # (e.g. `{{ env_var('DBT_TARGET', 'dev') }}` so CI can pick a
        # different output). We can't render Jinja here; just trust it.
        errors.append(
            f"{profiles}: profile {REQUIRED_PROFILE!r} default target {target!r} is not defined in outputs "
            f"({sorted(outputs)})."
        )
    return errors


def main(argv: list[str]) -> int:
    project_dir = Path(argv[1]) if len(argv) > 1 else Path(".")
    errors = check(project_dir)
    for err in errors:
        print(err)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
