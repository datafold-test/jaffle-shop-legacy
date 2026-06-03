#!/usr/bin/env python3
"""Kick off a Thunderbolt audit-baseline goal for a dbt bundle.

Step 4 of the per-(domain, topic) migration pipeline. The Thunderbolt
scaffold goal (`bolt-scaffold`, step 3) has already stamped placeholder
`models/audit/<legacy_table>.sql` files in `new/<bundle>/` — one per
legacy `*_dim_g` / `*_fact_g` mart. This launcher kicks off the goal
that authors the **real LAD-filtered view bodies** for those
placeholders, so step 5's row-level diff has a baseline that excludes
Late-Arriving-Data rows.

Mirrors `bolt_scaffold.py` (step 3) with one delta: the lead's toolbox
is extended with `knowledge_graph_read`. The default migration roles
only expose `knowledge_graph_search` to the lead, which delegates every
Cypher query through `kg_search(question)` → a child sub-agent. That
NL indirection drops precise WHERE-clause shape from the seed's Cypher
snippets — the child reconstructs its own query, which can drift from
the prompt. Direct `knowledge_graph_read` access lets the lead run our
Cypher verbatim via `run_cypher_read_only`. See
`_EXTRA_TOOLBOXES_PER_ROLE`. The role list is declared explicitly
here (since the lead toolbox differs from `_default_migration_roles`),
but role prompts are still inherited from the upstream `ROLE_PROMPTS`
defaults by omitting `system_prompt` per role.

`default_llm_config` is set in-script (same logic as `bolt_scaffold.py`):
PROVIDER=cortex (default) routes through Snowflake Cortex on
SNOWFLAKE_DS_ID; PROVIDER=anthropic hits the Anthropic API directly.

Defaults to **dry-run**: renders the request payload to
`tmp/audit-<bundle>.request.json` for review and exits. Pass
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
PROMPTS_DIR = REPO_ROOT / "prompts" / "audit"
INITIAL_TASK_FILE = PROMPTS_DIR / "initial-task.md"
DEFAULT_ORG_ID = 1
DEFAULT_DATA_SOURCE_ID = 2  # ecolab_snowflake — matches steps 2 + 3
DEFAULT_MAX_PARALLEL_AGENTS = 4
DEFAULT_PROVIDER = "cortex"

# Default LLM sizing for the goal. Mirrors bolt_scaffold.py — sonnet for
# the whole goal (lead included). The audit view is structurally simpler
# than the scaffold (one layer, one file per legacy mart, prescribed
# template) so sonnet should be sufficient; bump to opus on the lead via
# per-role config if the first run shows the decomposition planning
# struggling.
DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 64000

PROVIDER_CHOICES: dict[str, str] = {
    "cortex": "snowflake_cortex",
    "anthropic": "anthropic",
}

# Mirror of `datafold.thunderbolt.v2.models.FULL_MIGRATION_TOOLBOXES`
# (as ToolboxKind string values). Kept here so we can declare `roles`
# explicitly without fetching a default spec from the API. Drift risk:
# if upstream adds a new toolbox, this list misses it for the lead role
# only — every role still gets FULL via _default_migration_roles if we
# omit `roles`, but to add KNOWLEDGE_GRAPH_READ to the lead we have to
# enumerate. Keep in sync with `datafold/thunderbolt/v2/models.py`.
_FULL_MIGRATION_TOOLBOXES: set[str] = {
    "filesystem",
    "ticketing",
    "versioning",
    "knowledge_graph_search",
    "database",
    "data_replication",
    "data_diff",
    "dbt",
    "dataset",
    "subagent",
    "python_scripting",
}

# Per-role extras layered on top of FULL_MIGRATION_TOOLBOXES. The lead
# is the only role that runs the DKG discovery in Step 1 of the seed,
# and the curated `kg_search(question)` indirection (the single tool the
# default `knowledge_graph_search` toolbox exposes) costs us precise
# Cypher matching — the parent's literal Cypher gets paraphrased into NL
# and the child sub-agent reconstructs its own query, which can drift
# from the prompt's carefully-crafted WHERE clauses. Granting
# `knowledge_graph_read` directly lets the lead run our Cypher
# verbatim via `run_cypher_read_only`. Mirrors `bolt_dkg.py`'s
# `EXTRA_TOOLBOXES_PER_ROLE` pattern.
_EXTRA_TOOLBOXES_PER_ROLE: dict[str, set[str]] = {
    "lead": {"knowledge_graph_read"},
    "developer": set(),
    "reviewer": set(),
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
    """Build a CreateGoalRequest body. `roles` is declared explicitly so
    we can layer `_EXTRA_TOOLBOXES_PER_ROLE` (lead gets `knowledge_graph_read`)
    on top of `FULL_MIGRATION_TOOLBOXES`. `system_prompt` is omitted per
    role so the built-in `ROLE_PROMPTS` body is used (same effect as
    `_default_migration_roles` for prompts; toolboxes differ on lead)."""
    roles = [
        {
            "name": role_name,
            "toolboxes": sorted(_FULL_MIGRATION_TOOLBOXES | _EXTRA_TOOLBOXES_PER_ROLE[role_name]),
        }
        for role_name in ("developer", "lead", "reviewer")
    ]

    spec: dict = {
        "org_id": org_id,
        "max_parallel_agents": DEFAULT_MAX_PARALLEL_AGENTS,
        "default_llm_config": build_default_llm_config(
            provider=provider,
            snowflake_data_source_id=snowflake_data_source_id,
        ),
        "roles": roles,
        "data_sources": [
            {
                "data_source_id": data_source_id,
                "label": "ecolab_snowflake",
                "description": (
                    "Ecolab Snowflake instance. Read-only for the legacy "
                    "mart + IA source tables; the goal also materializes "
                    "audit views via `dbt run` into the schema configured "
                    "on this data source."
                ),
            }
        ],
        "repos": [
            {
                "repo_id": repo_id,
                "label": "dma_ecolab_dbt",
                "description": (
                    f"Ecolab dbt workspace. Bundle `new/{bundle}/` is "
                    f"scaffolded; audit placeholders exist at "
                    f"`models/audit/<legacy_table>.sql`. Replace those "
                    f"placeholder bodies with real LAD-filtered views "
                    f"for `{domain}` / `{topic}`."
                ),
                "access": "read_write",
            }
        ],
        "initial_tasks": [
            {
                "title": f"Audit baselines: {bundle} ({domain} / {topic})",
                "description": initial_task_body,
            }
        ],
    }
    return {
        "name": f"Audit baselines: {bundle} ({domain} / {topic})",
        "auto_start": True,
        "spec": spec,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--domain", required=True, help="Business domain, e.g. Finance")
    parser.add_argument("--topic", required=True, help="Data topic, e.g. 'Accounts Receivable'")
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
            "This deployment has no Bedrock auth, so we pin a provider explicitly."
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
    audit_dir = bundle_dir / "models" / "audit"
    audit_files = sorted(audit_dir.glob("*.sql")) if audit_dir.is_dir() else []
    if not audit_files:
        print(
            f"bundle {args.bundle!r} has no `models/audit/*.sql` placeholders — "
            "run `make bolt-scaffold ... EXECUTE=1` (step 3) before kicking off step 4.",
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
    request_path = out_dir / f"audit-{args.bundle}.request.json"
    request_path.write_text(json.dumps(request_body, indent=2))

    if not args.execute:
        print(f"[dry-run] rendered request -> {request_path}")
        print(
            f"[dry-run] {len(audit_files)} audit placeholder(s) discovered in "
            f"new/{args.bundle}/models/audit/."
        )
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
