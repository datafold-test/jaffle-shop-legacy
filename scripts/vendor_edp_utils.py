#!/usr/bin/env python3
"""Swap a bundle's `edp_utils` dep between `local:` and `private:` form.

The bundle's `packages.yml` references `edp_utils` two ways:

- ``local: ../../private_deps/edp_utils`` — what Thunderbolt and the
  local CLI see. Resolves to the shared workspace artifact at
  ``private_deps/edp_utils/``; ``dbt deps`` symlinks it into
  ``dbt_packages/edp_utils``.
- ``private: ecolabdev/edp_utils @ <REVISION>`` — what dbt Cloud sees.
  dbt Cloud's git-provider integration resolves it; Thunderbolt and
  local CLI can't (no ADO PAT in their runtime).

Two modes:

- ``prepare``: cleanup for the ADO-push boundary. Rewrite ``packages.yml``
  from ``local:`` to the ``private:`` form at the revision pinned in
  ``private_deps/REVISION``. Idempotent.
- ``restore``: reverse of ``prepare``. Rewrite ``packages.yml`` from
  ``private:`` back to ``local:``. Also injects the ``local:`` block when
  no ``edp_utils`` entry exists (legacy bundles that pre-date the
  canonical template). Idempotent.

No network. No ADO involvement. No directory copies.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENDOR_DIR = REPO_ROOT / "private_deps"
REVISION_FILE = VENDOR_DIR / "REVISION"
LOCAL_PATH = "../../private_deps/edp_utils"


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


# Matches one indented `- private: ecolabdev/edp_utils\n  revision: <rev>` block.
_PRIVATE_BLOCK = re.compile(
    r"^(?P<indent>[ \t]*)- private:[ \t]*ecolabdev/edp_utils[ \t]*\n"
    r"(?P=indent)[ \t]+revision:[ \t]*[\"']?(?P<rev>[^\"'\n]+?)[\"']?[ \t]*"
    r"(?=\n|$)",
    re.MULTILINE,
)

# Matches one `- local: <LOCAL_PATH>` block.
_LOCAL_BLOCK = re.compile(
    r"^(?P<indent>[ \t]*)- local:[ \t]*"
    + re.escape(LOCAL_PATH)
    + r"[ \t]*(?=\n|$)",
    re.MULTILINE,
)


def _local_block(indent: str) -> str:
    return f"{indent}- local: {LOCAL_PATH}"


def _private_block(indent: str, revision: str) -> str:
    return (
        f"{indent}- private: ecolabdev/edp_utils\n"
        f'{indent}  revision: "{revision}"'
    )


def read_pinned_revision() -> str:
    if not REVISION_FILE.is_file():
        fail(f"{REVISION_FILE} not found")
    rev = REVISION_FILE.read_text().strip()
    if not rev:
        fail(f"{REVISION_FILE} is empty")
    return rev


def rewrite_to_local(text: str) -> tuple[str, str]:
    """Swap any `private: …edp_utils` block for the `local:` form.

    Returns (new_text, action) where action ∈ {"swapped", "noop", "added"}.
    If the file already declares the ``local:`` form, no-op. If neither
    form is present, inject the ``local:`` block at the end of the
    ``packages:`` list (the bundle pre-dates this PR's canonical
    template; the dep is canonical so add it).
    """
    if _LOCAL_BLOCK.search(text):
        return text, "noop"
    m = _PRIVATE_BLOCK.search(text)
    if m:
        replacement = _local_block(m.group("indent"))
        return _PRIVATE_BLOCK.sub(replacement, text, count=1), "swapped"
    return _append_local_block(text), "added"


def rewrite_to_private(text: str, revision: str) -> tuple[str, str]:
    """Swap the `local:` block for `private: ecolabdev/edp_utils @ <rev>`.

    Returns (new_text, action) where action ∈ {"swapped", "noop"}.
    No-op if the file is already in ``private:`` form.
    """
    if _PRIVATE_BLOCK.search(text):
        return text, "noop"
    m = _LOCAL_BLOCK.search(text)
    if not m:
        return text, "noop"
    replacement = _private_block(m.group("indent"), revision)
    return _LOCAL_BLOCK.sub(replacement, text, count=1), "swapped"


def _append_local_block(text: str) -> str:
    """Append `- local: <LOCAL_PATH>` under the existing `packages:` key.

    Used only for bundles that don't declare any ``edp_utils`` block at all
    (pre-canonical-template bundles).
    """
    lines = text.splitlines()
    pkg_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^packages:\s*$", line):
            pkg_idx = i
            break
    if pkg_idx is None:
        fail(
            "packages.yml has no `packages:` key; refusing to add an "
            "`edp_utils` block to an unrecognized file shape."
        )
    indent = "  "
    for line in lines[pkg_idx + 1 :]:
        m = re.match(r"^(\s+)- ", line)
        if m:
            indent = m.group(1)
            break
    insert_at = len(lines)
    for i in range(pkg_idx + 1, len(lines)):
        stripped = lines[i].rstrip()
        if stripped and not stripped.startswith((" ", "\t", "#")):
            insert_at = i
            break
    new_lines = lines[:insert_at] + [_local_block(indent)] + lines[insert_at:]
    out = "\n".join(new_lines)
    if text.endswith("\n") and not out.endswith("\n"):
        out += "\n"
    return out


def do_prepare(bundle_dir: pathlib.Path) -> None:
    revision = read_pinned_revision()
    pkg = bundle_dir / "packages.yml"
    if not pkg.is_file():
        fail(f"{pkg} not found")
    original = pkg.read_text()
    rewritten, action = rewrite_to_private(original, revision)
    if action != "noop":
        pkg.write_text(rewritten)
    print(f"==> packages.yml: {action} (revision={revision})")


def do_restore(bundle_dir: pathlib.Path) -> None:
    pkg = bundle_dir / "packages.yml"
    if not pkg.is_file():
        fail(f"{pkg} not found")
    original = pkg.read_text()
    rewritten, action = rewrite_to_local(original)
    if action != "noop":
        pkg.write_text(rewritten)
    print(f"==> packages.yml: {action}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", required=True, choices=("prepare", "restore"))
    ap.add_argument("--bundle", required=True, help="Bundle name under new/<name>/.")
    args = ap.parse_args()

    bundle_dir = REPO_ROOT / "new" / args.bundle
    if not bundle_dir.is_dir():
        fail(f"bundle not found: {bundle_dir}")

    if args.mode == "prepare":
        do_prepare(bundle_dir)
    elif args.mode == "restore":
        do_restore(bundle_dir)


if __name__ == "__main__":
    main()
