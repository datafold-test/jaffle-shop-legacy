#!/usr/bin/env python3
"""Run ``dbt deps`` for a project that may declare private Azure DevOps packages.

``packages.yml`` files that mirror the dbt Cloud setup use the ``private:``
shortcut, which only resolves when dbt Cloud's git-provider integration is
available. Locally we have to fetch those packages via plain HTTPS git with
a PAT. This wrapper:

1. Validates ``$ADO_PAT_FILE`` points at a readable file holding the PAT.
2. Writes a git credentials store at ``$XDG_CACHE_HOME/dma-ecolab-dbt/git-credentials``
   (mode 600) with ``https://pat:<PAT>@ecolabdev.visualstudio.com``.
3. Layers a ``credential.<host>.helper`` entry on top of the user's git config
   via ``GIT_CONFIG_COUNT/KEY/VALUE`` env vars (additive — user.name etc. are
   preserved).
4. Transiently rewrites known ``private: <org>/<repo>`` blocks in the project's
   ``packages.yml`` to equivalent ``git:`` blocks. No PAT is ever written into
   ``packages.yml``; git's credential helper supplies it at clone time.
5. Runs ``dbt deps --project-dir <dir>``.
6. Restores ``packages.yml`` from memory in a finally block (success or fail).

Idempotent: re-running clobbers the credentials file with the same content and
re-rewrites/re-restores ``packages.yml``.
"""
from __future__ import annotations

import contextlib
import os
import pathlib
import re
import subprocess
import sys

KNOWN_PRIVATE_REPOS: dict[str, str] = {
    # `private: <org>/<repo>` → authenticated HTTPS clone URL.
    "ecolabdev/edp_utils": "https://ecolabdev.visualstudio.com/EDP-DBT/_git/edp_utils",
}

ADO_HOST = "https://ecolabdev.visualstudio.com"


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def setup_ado_auth(env: dict[str, str]) -> None:
    pat_file = os.environ.get("ADO_PAT_FILE", "").strip()
    if not pat_file:
        fail("ADO_PAT_FILE is not set. Add it to .env (see .env.example).")
    p = pathlib.Path(pat_file)
    if not p.is_file():
        fail(f"ADO_PAT_FILE={pat_file}: not a file or not readable")
    pat = p.read_text().strip()
    if not pat:
        fail(f"ADO_PAT_FILE={pat_file}: file is empty")

    cache_root = pathlib.Path(
        os.environ.get("XDG_CACHE_HOME") or (pathlib.Path.home() / ".cache")
    )
    cache = cache_root / "dma-ecolab-dbt"
    cache.mkdir(parents=True, exist_ok=True)
    cache.chmod(0o700)
    creds = cache / "git-credentials"
    tmp = creds.with_suffix(".tmp")
    tmp.write_text(f"https://pat:{pat}@ecolabdev.visualstudio.com\n")
    tmp.chmod(0o600)
    tmp.replace(creds)

    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = f"credential.{ADO_HOST}.helper"
    env["GIT_CONFIG_VALUE_0"] = f"store --file={creds}"


_PRIVATE_BLOCK = re.compile(
    r"^(?P<indent>[ \t]*)- private:[ \t]*(?P<repo>\S+)[ \t]*\n"
    r"(?P=indent)[ \t]+revision:[ \t]*[\"']?(?P<rev>[^\"'\n]+?)[\"']?[ \t]*(?=\n|$)",
    re.MULTILINE,
)


def _rewrite_private_blocks(text: str) -> tuple[str, int]:
    def sub(m: re.Match[str]) -> str:
        repo = m.group("repo")
        url = KNOWN_PRIVATE_REPOS.get(repo)
        if url is None:
            fail(
                f"Unknown private package '{repo}' in packages.yml. "
                f"Add a mapping to KNOWN_PRIVATE_REPOS in scripts/dbt_deps_with_ado.py."
            )
        indent = m.group("indent")
        rev = m.group("rev")
        return (
            f'{indent}- git: "{url}"\n'
            f'{indent}  revision: "{rev}"'
        )

    return _PRIVATE_BLOCK.subn(sub, text)


@contextlib.contextmanager
def packages_yml_rewritten(project_dir: pathlib.Path):
    """Transiently rewrite packages.yml (and preserve package-lock.yml) if needed.

    dbt deps regenerates package-lock.yml from the rewritten packages.yml, so
    both files end up with the `git:` form unless we restore them. We snapshot
    both on entry and write them back on exit — that keeps reference/fdm_product
    byte-identical to its upstream snapshot regardless of how often we run.
    """
    pkg = project_dir / "packages.yml"
    lock = project_dir / "package-lock.yml"
    if not pkg.is_file():
        yield
        return
    original_pkg = pkg.read_text()
    rewritten, n = _rewrite_private_blocks(original_pkg)
    if n == 0:
        yield
        return
    original_lock = lock.read_bytes() if lock.is_file() else None
    try:
        pkg.write_text(rewritten)
        yield
    finally:
        pkg.write_text(original_pkg)
        if original_lock is None:
            lock.unlink(missing_ok=True)
        else:
            lock.write_bytes(original_lock)


def _packages_has_private(project_dir: pathlib.Path) -> bool:
    pkg = project_dir / "packages.yml"
    if not pkg.is_file():
        return False
    return _PRIVATE_BLOCK.search(pkg.read_text()) is not None


def main() -> None:
    if len(sys.argv) < 3:
        fail("Usage: dbt_deps_with_ado.py <dbt-bin> <project-dir>")
    dbt_bin = sys.argv[1]
    project_dir = pathlib.Path(sys.argv[2])
    if not project_dir.is_dir():
        fail(f"project-dir not a directory: {project_dir}")

    env = os.environ.copy()
    # ADO PAT auth is only needed when packages.yml actually declares a
    # `private:` block. Vendored bundles (the post-PR default) declare
    # edp_utils as `local: ./_vendored/edp_utils` and need no PAT —
    # skipping auth setup lets `make check-init` work for users without
    # ADO access at all.
    if _packages_has_private(project_dir):
        setup_ado_auth(env)

    with packages_yml_rewritten(project_dir):
        rc = subprocess.call(
            [dbt_bin, "deps", "--project-dir", str(project_dir)],
            env=env,
        )
    sys.exit(rc)


if __name__ == "__main__":
    main()
