#!/usr/bin/env python3
"""Kick off a Thunderbolt scaffolding goal for a dbt bundle.

Step 3 of the per-(domain, topic) migration pipeline. The deterministic
bundle skeleton (`make scaffold BUNDLE=…`) has already stamped
`new/<bundle>/` with `dbt_project.yml` / `profiles.yml` /
`packages.yml` + empty layer dirs. This launcher kicks off the
Thunderbolt goal that authors the structural scaffold (placeholder SQL +
companion YAMLs) for staging / intermediate / marts.

Mirrors `bolt_dkg.py` (step 2): the only thing this repo owns is a
single seed task in `prompts/scaffold/initial-task.md`; everything else
— role prompts, toolboxes, llm_config — comes from upstream Thunderbolt
defaults. There is no curated `scaffold` GoalTemplate, so we omit
`roles` from the request and let `GoalSpec`'s
`_default_migration_roles` populate developer / lead / reviewer with
`FULL_MIGRATION_TOOLBOXES` and the built-in `ROLE_PROMPTS` bodies.

`default_llm_config` is set in-script: this deployment has no Bedrock
auth, so PROVIDER=cortex (default) routes through Snowflake Cortex on
SNOWFLAKE_DS_ID; PROVIDER=anthropic hits the Anthropic API. Same model
strings either way (`claude-opus-4-7` lead-tier sizing applied as a
default).

Defaults to **dry-run**: renders the request payload to
`tmp/scaffold-<bundle>.request.json` for review and exits. Pass
`--execute` to actually POST.

Env vars:
  DATAFOLD_BASE_URL   Base URL of the Datafold deployment (e.g.
                      https://ecolab.singletenant.datafold.com).
                      Required when --execute.
  DATAFOLD_API_KEY    API token for the internal API. Sent as the
                      `Authorization: Key <token>` header (not Bearer —
                      see authorization_scheme.py). Required when
                      --execute. Create via Settings → Service Accounts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = REPO_ROOT / "prompts" / "scaffold"
INITIAL_TASK_FILE = PROMPTS_DIR / "initial-task.md"
DEFAULT_ORG_ID = 1
DEFAULT_DATA_SOURCE_ID = 2  # ecolab_snowflake — matches step 2 (bolt_dkg.py)
DEFAULT_MAX_PARALLEL_AGENTS = 4
DEFAULT_PROVIDER = "cortex"

# Default LLM sizing for the goal. Migration default roles share one
# `default_llm_config`; no per-role override here (lead/dev/reviewer
# inherit). Sonnet keeps cost reasonable for the scaffold workload —
# mostly file authoring against a fixed shape, not deep planning.
DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 64000

PROVIDER_CHOICES: dict[str, str] = {
    "cortex": "snowflake_cortex",
    "anthropic": "anthropic",
}


def slugify(value: str) -> str:
    """Match the slug logic in Makefile RESOLVED_BUNDLE / topic-dkg-import."""
    s = re.sub(r"[^a-z0-9]+", "_", value.lower())
    return s.strip("_")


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
    """Build a `default_llm_config` dict for the goal. The org default
    on this deployment is Bedrock-shaped, and there's no
    `SA_AWS_ROLE_ARN` — so we pin a provider explicitly here. Mirrors
    the per-role construction in `bolt_dkg.py::build_llm_config`."""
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
    domain: str,
    topic: str,
    org_id: int,
    repo_id: int,
    data_source_id: int,
    provider: str,
    snowflake_data_source_id: int | None,
    initial_task_body: str,
) -> dict:
    """Build a CreateGoalRequest body. `roles` is intentionally omitted —
    GoalSpec's `_default_migration_roles` factory fills in developer /
    lead / reviewer with `FULL_MIGRATION_TOOLBOXES` and the built-in
    `ROLE_PROMPTS`. No curated `scaffold` template exists upstream, so
    there's nothing template-specific to inherit."""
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
                    "Ecolab Snowflake instance. Read-only — developer uses "
                    "INFORMATION_SCHEMA lookups when the DKG does not have "
                    "a source table."
                ),
            }
        ],
        "repos": [
            {
                "repo_id": repo_id,
                "label": "dma_ecolab_dbt",
                "description": (
                    f"Ecolab dbt workspace. Bundle root scaffold for "
                    f"`new/{bundle}/` is already in place; you write the "
                    f"staging/intermediate/marts slice for `{domain}` / "
                    f"`{topic}`."
                ),
                "access": "read_write",
            }
        ],
        "initial_tasks": [
            {
                "title": f"Scaffold structure: {bundle} ({domain} / {topic})",
                "description": initial_task_body,
            }
        ],
    }
    return {
        "name": f"Scaffold structure: {bundle} ({domain} / {topic})",
        "auto_start": True,
        "spec": spec,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--domain", required=True, help="Source system, e.g. ebs, manual")
    parser.add_argument("--topic", required=True, help="Entity / topic, e.g. aging_bucket")
    parser.add_argument("--project-id", required=True, help="tb_projects.id (UUID)")
    parser.add_argument("--repo-id", type=int, required=True, help="Datafold integration repo ID")
    parser.add_argument("--org-id", type=int, default=DEFAULT_ORG_ID)
    parser.add_argument("--data-source-id", type=int, default=DEFAULT_DATA_SOURCE_ID)
    parser.add_argument(
        "--provider",
        choices=sorted(PROVIDER_CHOICES.keys()),
        default=DEFAULT_PROVIDER,
        help=(
            f"LLM provider for `default_llm_config` (default: {DEFAULT_PROVIDER!r}). "
            "This deployment has no Bedrock auth, so we pin a provider explicitly "
            "rather than letting the org default flow through."
        ),
    )
    parser.add_argument(
        "--snowflake-data-source-id",
        type=int,
        default=None,
        help=(
            "Snowflake DS id used for Cortex `inference:complete` auth. "
            "Required when --provider=cortex; ignored otherwise. Defaults "
            "to --data-source-id (same Snowflake instance)."
        ),
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help=(
            "Actually POST to the Datafold API. Without this flag, the script"
            " writes the request body to tmp/ and exits (dry-run / review mode)."
        ),
    )
    args = parser.parse_args()

    bundle_dir = REPO_ROOT / "new" / args.bundle
    if not (bundle_dir / "dbt_project.yml").is_file():
        print(
            f"bundle {args.bundle!r} not stamped — run `make scaffold BUNDLE={args.bundle}` first",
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

    fsrc_slug = f"{slugify(args.domain)}.{slugify(args.topic)}"
    initial_task_body = substitute(
        INITIAL_TASK_FILE.read_text(),
        bundle=args.bundle,
        domain=args.domain,
        topic=args.topic,
        fsrc_slug=fsrc_slug,
    )

    request_body = build_request(
        bundle=args.bundle,
        domain=args.domain,
        topic=args.topic,
        org_id=args.org_id,
        repo_id=args.repo_id,
        data_source_id=args.data_source_id,
        provider=args.provider,
        snowflake_data_source_id=snowflake_ds_id,
        initial_task_body=initial_task_body,
    )

    out_dir = REPO_ROOT / "tmp"
    out_dir.mkdir(exist_ok=True)
    request_path = out_dir / f"scaffold-{args.bundle}.request.json"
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
