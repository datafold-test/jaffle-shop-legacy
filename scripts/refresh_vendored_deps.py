#!/usr/bin/env python3
"""Resolve the private `edp_utils` package into a shared workspace artifact.

Workspace prerequisite — produces ``private_deps/edp_utils/`` at the
revision pinned in ``private_deps/REVISION``. Rare; same class as
``make tracker-refresh``. Requires ``$ADO_PAT_FILE``.

Every bundle's ``packages.yml`` references this artifact via
``local: ../../private_deps/edp_utils`` (relative to the bundle root).
``dbt deps`` symlinks ``dbt_packages/edp_utils`` to the artifact, so a
revision bump propagates to every bundle automatically on the next
``dbt deps`` — no per-bundle refresh step.

How it works:

1. Read the pinned revision from ``private_deps/REVISION``.
2. Stand up a throwaway dbt project in a tempdir whose ``packages.yml``
   declares only ``private: ecolabdev/edp_utils @ <rev>``.
3. Shell out to ``scripts/dbt_deps_with_ado.py`` against that tempdir —
   reusing the existing ADO PAT + ``private:`` → ``git:`` rewrite plumbing.
   The package lands at ``<tempdir>/dbt_packages/edp_utils/``.
4. Strip ``.git/`` / ``.github/`` / ``.circleci/`` and other CI/dev-only
   dirs so the artifact is byte-deterministic across runs.
5. Atomically replace ``private_deps/edp_utils/`` from the staged copy.

Determinism: two consecutive runs against an unchanged revision must
produce empty ``git diff``. Validated in the PR by running twice.
"""
from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENDOR_DIR = REPO_ROOT / "private_deps"
VENDOR_EDP_UTILS = VENDOR_DIR / "edp_utils"
REVISION_FILE = VENDOR_DIR / "REVISION"
DEPS_WRAPPER = REPO_ROOT / "scripts" / "dbt_deps_with_ado.py"

# Directories stripped from the fetched package so the artifact is
# byte-deterministic across runs and doesn't ship CI/dev metadata into
# every bundle that copies it.
STRIP_DIRS = {".git", ".github", ".circleci", ".pre-commit-cache"}


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def read_pinned_revision() -> str:
    """Return the canonical edp_utils revision from `_vendored/REVISION`."""
    if not REVISION_FILE.is_file():
        fail(f"{REVISION_FILE} not found")
    rev = REVISION_FILE.read_text().strip()
    if not rev:
        fail(f"{REVISION_FILE} is empty")
    return rev


def write_throwaway_project(workdir: pathlib.Path, revision: str) -> None:
    """Stamp a minimal dbt project whose only dep is edp_utils @ <rev>."""
    (workdir / "dbt_project.yml").write_text(
        "name: 'vendor_build'\n"
        "version: '1.0.0'\n"
        "config-version: 2\n"
        "profile: 'default'\n"
    )
    (workdir / "packages.yml").write_text(
        "packages:\n"
        "  - private: ecolabdev/edp_utils\n"
        f'    revision: "{revision}"\n'
    )


def fetch_into(workdir: pathlib.Path, dbt_bin: pathlib.Path) -> pathlib.Path:
    """Run the credentialed `dbt deps` wrapper against the throwaway project."""
    result = subprocess.run(
        [sys.executable, str(DEPS_WRAPPER), str(dbt_bin), str(workdir)],
        cwd=REPO_ROOT,
    )
    if result.returncode != 0:
        fail(
            f"dbt_deps_with_ado.py exited {result.returncode}; "
            f"check $ADO_PAT_FILE and that the pinned revision exists."
        )
    fetched = workdir / "dbt_packages" / "edp_utils"
    if not fetched.is_dir():
        fail(f"dbt deps succeeded but {fetched} is missing")
    return fetched


def strip_nondeterministic(pkg_dir: pathlib.Path) -> None:
    """Remove .git/ and CI/dev-only dirs so the artifact is reproducible."""
    for d in pkg_dir.iterdir():
        if d.is_dir() and d.name in STRIP_DIRS:
            shutil.rmtree(d)


def replace_atomically(staged: pathlib.Path, target: pathlib.Path) -> None:
    """rm -rf target/ && cp -r staged target/. Uses os.replace on a sibling dir
    for atomicity of the visible swap; the rm-then-cp pattern from the spec
    is preserved in spirit (the staging dir is built in /tmp, then moved)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    new_dir = target.with_suffix(".new")
    old_dir = target.with_suffix(".old")
    if new_dir.exists():
        shutil.rmtree(new_dir)
    if old_dir.exists():
        shutil.rmtree(old_dir)
    shutil.copytree(staged, new_dir)
    if target.exists():
        target.rename(old_dir)
    new_dir.rename(target)
    if old_dir.exists():
        shutil.rmtree(old_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--dbt-bin",
        required=True,
        help="Path to a dbt binary capable of running `dbt deps` "
        "(e.g. .venv-vendor-build/bin/dbt).",
    )
    args = ap.parse_args()

    dbt_bin = pathlib.Path(args.dbt_bin)
    if not dbt_bin.is_file():
        fail(f"--dbt-bin not a file: {dbt_bin}")

    revision = read_pinned_revision()
    print(f"==> resolving edp_utils @ {revision}")

    with tempfile.TemporaryDirectory(prefix="vendor-edp-utils-") as tmp:
        workdir = pathlib.Path(tmp)
        write_throwaway_project(workdir, revision)
        fetched = fetch_into(workdir, dbt_bin)
        strip_nondeterministic(fetched)
        replace_atomically(fetched, VENDOR_EDP_UTILS)

    rel = VENDOR_EDP_UTILS.relative_to(REPO_ROOT)
    print(f"==> wrote {rel}")
    print("==> commit the diff; bundles pick up the new revision on next `dbt deps`")


if __name__ == "__main__":
    main()
