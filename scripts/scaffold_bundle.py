#!/usr/bin/env python3
"""Stamp a new dbt bundle under `new/<bundle>/` from canonical templates.

Deterministic. Renders `dbt_project.yml` from
`dbt_code_requirements/dbt_project.template.yml` (the canonical config —
materializations per layer, audit disabled, marts published), copies
sibling `*.template.yml` files (packages, profiles, package-lock) into
the bundle under their non-`.template.yml` names, creates empty layer
directories, and hands off to `make check-init BUNDLE=<bundle>`.
"""
import argparse
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = REPO_ROOT / "dbt_code_requirements"
DBT_PROJECT_TEMPLATE = TEMPLATE_DIR / "dbt_project.template.yml"

# Files copied verbatim from TEMPLATE_DIR into each bundle. Source name on
# the left (with `.template.yml` suffix), destination filename on the right.
VERBATIM_FILES = {
    "packages.template.yml": "packages.yml",
    "profiles.template.yml": "profiles.yml",
    "package-lock.template.yml": "package-lock.yml",
    "gitignore.template": ".gitignore",
    # Stamp the lint config into the bundle so it is committed and travels
    # with the bundle to its Azure DevOps repo, where the customer's CI lints
    # against it. check-init re-syncs it from the same canonical source; this
    # guarantees a tracked copy from scaffold time. Keep identical to
    # dbt_code_requirements/.sqlfluff.
    ".sqlfluff": ".sqlfluff",
}
LAYER_DIRS = [
    "models/staging",
    "models/intermediate",
    "models/marts",
    "models/audit",
    "models/utilities",
    "analyses",
    "macros",
    "seeds",
    "snapshots",
    "tests",
]

# Empty project-level shadow of the `dbt_project_evaluator` package's own
# exceptions seed. The package's `fct_chained_views_dependencies` model
# unconditionally ref()s this seed via the `filter_exceptions` macro; with
# only the package seed (disabled via `seeds: dbt_project_evaluator: ...:
# +enabled: false` in dbt_project.yml), dbt parse raises TargetNotFoundError
# and the sqlfluff dbt templater fails. Shadowing it at the project level
# satisfies the ref without introducing real exception rows. Mirrors
# reference/fdm_product/seeds/dbt_project_evaluator_exceptions.csv.
EVALUATOR_EXCEPTIONS_SEED = "fct_name,column_name,id_to_exclude,comment\n"


def render_dbt_project(bundle: str) -> str:
    # Strip the template's leading `#` comment block (template-self metadata)
    # so each bundle's dbt_project.yml is clean YAML, not preceded by a wall
    # of meta-commentary about the template itself.
    lines = DBT_PROJECT_TEMPLATE.read_text().splitlines()
    while lines and (lines[0].startswith("#") or lines[0].strip() == ""):
        lines.pop(0)
    return "\n".join(lines).replace("<BUNDLE>", bundle) + "\n"


def render_readme(bundle: str) -> str:
    today = datetime.date.today().isoformat()
    return (
        f"# {bundle}\n\n"
        f"dbt bundle scaffolded {today} by `make scaffold BUNDLE={bundle}`.\n\n"
        f"See `../dbt_code_requirements/AGENT_BRIEF.md` for the rules every model in this bundle must satisfy.\n\n"
        f"## Check workflow\n\n"
        f"Run from the repo root (`BUNDLE=` resolves to `new/{bundle}/`, which is only meaningful there):\n\n"
        f"```bash\n"
        f"make check BUNDLE={bundle}                    # fast lint + auto-fix\n"
        f"make check BUNDLE={bundle} FILES=\"path/to/x.sql\"   # scoped\n"
        f"make check-db BUNDLE={bundle}                 # full, incl. dbt_project_evaluator (needs Snowflake)\n"
        f"```\n"
    )


def stamp(bundle: str) -> None:
    target = REPO_ROOT / "new" / bundle
    if target.exists() and any(p.name != ".git" for p in target.iterdir()):
        print(f"refusing to clobber existing bundle at {target}", file=sys.stderr)
        sys.exit(2)

    # The stamped packages.yml declares `local: ../../private_deps/edp_utils`;
    # the bundle's `dbt deps` (run by check-init below) will fail without a
    # clear pointer if that artifact is missing. Pre-check here so the
    # error names the right target instead of bubbling up as a dbt deps
    # "local package not found" message.
    vendor = REPO_ROOT / "private_deps" / "edp_utils"
    if not vendor.is_dir():
        print(
            f"ERROR: workspace artifact {vendor} is missing. Run "
            f"`make refresh-vendored-deps` first (workspace prerequisite; "
            f"see README \"Private package vendoring\").",
            file=sys.stderr,
        )
        sys.exit(2)

    target.mkdir(parents=True, exist_ok=True)

    (target / "dbt_project.yml").write_text(render_dbt_project(bundle))
    for src_name, dst_name in VERBATIM_FILES.items():
        shutil.copyfile(TEMPLATE_DIR / src_name, target / dst_name)
    (target / "README.md").write_text(render_readme(bundle))

    for layer in LAYER_DIRS:
        d = target / layer
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").touch()

    (target / "seeds" / "dbt_project_evaluator_exceptions.csv").write_text(
        EVALUATOR_EXCEPTIONS_SEED
    )

    print(f"stamped {target}")
    print(f"running: make check-init BUNDLE={bundle}")
    subprocess.run(
        ["make", "check-init", f"BUNDLE={bundle}"],
        cwd=REPO_ROOT,
        check=True,
    )
    # Run check-fix once so the auto-fixers (yamlfix, trailing-whitespace, etc.)
    # canonicalize the stamped files. Without this the first `make check` the
    # user runs exits non-zero just to apply formatting tweaks to the seed
    # YAMLs — confusing UX on a freshly-scaffolded bundle.
    print(f"running: make check-fix BUNDLE={bundle}")
    subprocess.run(
        ["make", "check-fix", f"BUNDLE={bundle}"],
        cwd=REPO_ROOT,
        check=True,
    )
    print()
    print(f"Bundle '{bundle}' scaffolded.")
    print(
        f"Next: make bolt-scaffold BUNDLE={bundle} DOMAIN=<src> TOPIC=<topic> PROJECT_ID=<uuid>"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="Bundle name, e.g. fdm_finance")
    args = parser.parse_args()
    stamp(args.bundle)
