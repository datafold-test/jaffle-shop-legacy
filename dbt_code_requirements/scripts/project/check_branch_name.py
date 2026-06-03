#!/usr/bin/env python3
"""Fail if the current branch name is not one of the sanctioned prefixes.

Wiki rules:
- clean-code: 'Git branches should be named like feature/name-of-feature,
  fix/name-of-fix, refactor/name-of-refactor.'
- production-release: the hotfix flow branches `hotfix/<name>` from `dev` and
  `release/hotfix` from `main`, so `hotfix/` and `release/` prefixes (the
  latter allowing a nested segment, e.g. `release/hotfix`) are also valid.

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects
Source: production-release — 090 Production release (Ecolab dbt Onboarding Wiki)

Pair with an Azure Repos branch policy for server-side enforcement.
"""
from __future__ import annotations

import re
import subprocess
import sys

# Prefix + one or more kebab-case segments. The trailing `(/<seg>)*` permits
# the production-release `release/hotfix` branch and any `<prefix>/<a>/<b>`.
PATTERN = re.compile(
    r"^(feature|fix|refactor|hotfix|release)/[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$"
)
ALLOWED_DIRECT = {"main", "dev", "HEAD"}


def main() -> int:
    try:
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], text=True
        ).strip()
    except subprocess.CalledProcessError:
        return 0
    if branch in ALLOWED_DIRECT:
        return 0
    if PATTERN.match(branch):
        return 0
    print(
        f"Branch name {branch!r} does not match "
        f"`^(feature|fix|refactor|hotfix|release)/[a-z0-9-]+(/[a-z0-9-]+)*$`.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
