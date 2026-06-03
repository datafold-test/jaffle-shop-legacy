#!/usr/bin/env python3
"""Kick off a Thunderbolt **scaffold-patch** goal for one already-scaffolded
bundle.

Mirrors `bolt_scaffold.py` but for a surgical YAML re-render — not a full
scaffold and not a translation. Use when an earlier scaffold ran under a
stale rendering rule and the bundle's column `data_type` values need
re-rendering against the current rule in `prompts/scaffold/initial-task.md`.

Diffs from `bolt_scaffold.py`:

- **No DOMAIN / TOPIC.** Patch goals are bundle-scoped; the tracker-derived
  domain/topic don't gate the work.
- **Asserts the bundle exists** rather than stamping a fresh skeleton.
- **Different seed task** at `prompts/scaffold-patch/initial-task.md`
  (templated on `{{bundle}}` only).

Everything else is the same as `bolt_scaffold.py`: role prompts +
toolboxes inherit from upstream Thunderbolt defaults (no `roles` in the
request), `default_llm_config` pinned via PROVIDER, dry-run by default.

Env vars (same as `bolt_scaffold.py`):
  DATAFOLD_BASE_URL   Required when --execute.
  DATAFOLD_API_KEY    Required when --execute.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = REPO_ROOT / "prompts" / "scaffold-patch"
INITIAL_TASK_FILE = PROMPTS_DIR / "initial-task.md"

DEFAULT_ORG_ID = 1
DEFAULT_DATA_SOURCE_ID = 2  # ecolab_snowflake — same as bolt_scaffold
DEFAULT_MAX_PARALLEL_AGENTS = 4
DEFAULT_PROVIDER = "cortex"
DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 64000

PROVIDER_CHOICES: dict[str, str] = {
    "cortex": "snowflake_cortex",
    "anthropic": "anthropic",
}


def substitute(text: str, **kwargs: str) -> str:
    out = text
    for key, value in kwargs.items():
        out = out.replace("{{" + key + "}}", value)
    return out


def build_default_llm_config(
    *,
    provider: str,
    snowflake_data_source_id: int | None,
) -> dict:
    config: dict = {
        "provider": PROVIDER_CHOICES[provider],
        "model": DEFAULT_MODEL,
        "max_tokens": DEFAULT_MAX_TOKENS,
    }
    if provider == "cortex":
        if snowflake_data_source_id is None:
            raise SystemExit(
                "--snowflake-data-source-id is required when --provider=cortex"
            )
        config["snowflake_data_source_id"] = snowflake_data_source_id
    return config


def build_request(
    *,
    bundle: str,
    org_id: int,
    repo_id: int,
    data_source_id: int,
    provider: str,
    snowflake_data_source_id: int | None,
    initial_task_body: str,
) -> dict:
    """Mirrors `bolt_scaffold.py::build_request`. `roles` intentionally
    omitted — `_default_migration_roles` fills in developer / lead /
    reviewer with `FULL_MIGRATION_TOOLBOXES` and the built-in
    `ROLE_PROMPTS`."""
    spec: dict = {
        "org_id": org_id,
        "max_parallel_agents": DEFAULT_MAX_PARALLEL_AGENTS,
        "default_llm_config": build_default_llm_config(
            provider=provider,
            snowflake_data_source_id=snowflake_data_source_id,
        ),
        "data_sources": [
            {
                "data_source_id": data_source_id,
                "label": "ecolab_snowflake",
                "description": (
                    "Ecolab Snowflake instance. Read-only — developer "
                    "queries INFORMATION_SCHEMA.COLUMNS to derive the "
                    "rendered data_type for each column."
                ),
            }
        ],
        "repos": [
            {
                "repo_id": repo_id,
                "label": "dma_ecolab_dbt",
                "description": (
                    f"Ecolab dbt workspace. Patch goal scoped to "
                    f"`new/{bundle}/`; you re-render column `data_type` "
                    f"values in the bundle's YAML companions per the "
                    f"current rendering rule."
                ),
                "access": "read_write",
            }
        ],
        "initial_tasks": [
            {
                "title": f"Backfill column data_type rendering — {bundle}",
                "description": initial_task_body,
            }
        ],
    }
    return {
        "name": f"Scaffold-patch: data_type re-render — {bundle}",
        "auto_start": True,
        "spec": spec,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="Already-scaffolded bundle under new/")
    parser.add_argument("--project-id", required=True, help="tb_projects.id (UUID)")
    parser.add_argument("--repo-id", type=int, required=True, help="Datafold integration repo ID")
    parser.add_argument("--org-id", type=int, default=DEFAULT_ORG_ID)
    parser.add_argument("--data-source-id", type=int, default=DEFAULT_DATA_SOURCE_ID)
    parser.add_argument(
        "--provider",
        choices=sorted(PROVIDER_CHOICES.keys()),
        default=DEFAULT_PROVIDER,
    )
    parser.add_argument(
        "--snowflake-data-source-id",
        type=int,
        default=None,
        help=(
            "Snowflake DS id used for Cortex `inference:complete` auth. "
            "Required when --provider=cortex; ignored otherwise. Defaults "
            "to --data-source-id."
        ),
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help=(
            "Actually POST to the Datafold API. Without this flag, the script "
            "writes the request body to tmp/ and exits (dry-run / review mode)."
        ),
    )
    args = parser.parse_args()

    bundle_dir = REPO_ROOT / "new" / args.bundle
    if not (bundle_dir / "dbt_project.yml").is_file():
        print(
            f"bundle {args.bundle!r} not stamped — scaffold-patch only re-renders "
            f"an existing bundle. Run `make scaffold BUNDLE={args.bundle}` (or "
            f"`make bolt-scaffold ...`) first if the bundle is new.",
            file=sys.stderr,
        )
        sys.exit(2)

    snowflake_ds_id: int | None = None
    if args.provider == "cortex":
        snowflake_ds_id = (
            args.snowflake_data_source_id
            if args.snowflake_data_source_id is not None
            else args.data_source_id
        )

    initial_task_body = substitute(
        INITIAL_TASK_FILE.read_text(),
        bundle=args.bundle,
    )

    request_body = build_request(
        bundle=args.bundle,
        org_id=args.org_id,
        repo_id=args.repo_id,
        data_source_id=args.data_source_id,
        provider=args.provider,
        snowflake_data_source_id=snowflake_ds_id,
        initial_task_body=initial_task_body,
    )

    out_dir = REPO_ROOT / "tmp"
    out_dir.mkdir(exist_ok=True)
    request_path = out_dir / f"scaffold-patch-{args.bundle}.request.json"
    request_path.write_text(json.dumps(request_body, indent=2))

    if not args.execute:
        print(f"[dry-run] rendered request -> {request_path}")
        print(
            "[dry-run] re-run with --execute (and DATAFOLD_BASE_URL + "
            "DATAFOLD_API_KEY env vars) to actually POST."
        )
        return

    base_url = os.environ.get("DATAFOLD_BASE_URL", "").rstrip("/")
    api_key = os.environ.get("DATAFOLD_API_KEY", "")
    if not base_url or not api_key:
        raise SystemExit(
            "DATAFOLD_BASE_URL and DATAFOLD_API_KEY must be set when --execute is passed."
        )

    print(f"posting request body -> {request_path}")
    url = f"{base_url}/api/internal/bolt/projects/{args.project_id}/goals"
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Key {api_key}",
            "Content-Type": "application/json",
        },
        json=request_body,
        timeout=60,
    )
    if resp.status_code >= 400:
        print(f"POST {url} failed [{resp.status_code}]:", file=sys.stderr)
        print(resp.text, file=sys.stderr)
        sys.exit(1)
    goal = resp.json()
    print(f"created goal {goal.get('id')}  status={goal.get('status')}")
    print(f"monitor: {base_url}/thunderbolt/{goal.get('id')}")


if __name__ == "__main__":
    main()
