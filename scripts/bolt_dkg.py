#!/usr/bin/env python3
"""Kick off a Thunderbolt goal that parses a (domain, topic) FileSource into the DKG.

Step 2 of the per-(domain, topic) migration pipeline. The deterministic
import (`make topic-dkg-import`) has already loaded the legacy `.sql`
files as `File` nodes under `fsrc:<domain_slug>.<topic_slug>`. This
launcher:

  1. Fetches the curated `dkg` GoalTemplate from the Datafold API
     (`GET /api/internal/bolt/templates`) — gives us the polished
     `KG_ROLE_PROMPTS` lead/developer/reviewer system prompts and the
     `_dkg_toolboxes_for(role)` toolbox split, both maintained in the
     datafold repo.
  2. Overrides the template's `initial_tasks` with our topic-scoped task
     body rendered from `prompts/dkg-per-topic/initial-task.md`.
  3. Adds the workspace-specific `data_sources` (ecolab_snowflake DS for
     `Dataset.resolution` auto-stamping) and `repos` (dma-ecolab-dbt as
     read-only for spec.yaml / agent-brief lookups).
  4. POSTs to `/api/internal/bolt/projects/{project_id}/goals` — same
     endpoint the New-goal form uses.

**Interim approach.** Step 4 calls the internal HTTP API directly
because the deployed `bolt create-goal` CLI does not yet accept a
`--initial-task-description` flag — without it we can't override the
template's `initial_tasks` from the command line. Once that flag lands
upstream, this launcher collapses to a thin wrapper around
`bolt create-goal --template dkg --initial-task-description …` and the
HTTP path here goes away.

This launcher used to render a hand-written GoalSpec YAML with three
custom role prompts (lead.md / developer.md / reviewer.md). The
comparison run on Finance / Accounts Receivable showed 40–72% coverage
across three samples — well below the curated template's prompt set,
which already encodes the workflow patterns we were re-inventing
(notably TABLE_LINEAGE_TASK's "extract complete list of ALL objects"
manifest step). Switching to the template path removes the per-launcher
prompt maintenance and inherits future prompt improvements automatically.

Defaults to **dry-run**: renders the request payload to
`tmp/dkg-per-topic-<fsrc_slug>.request.json` for review and exits. Pass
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
DATAFOLD_DIR = Path("/data/lennart/datafold")  # local datafold checkout (for dry-run preview)
DEFAULT_ORG_ID = 1
DEFAULT_DATA_SOURCE_ID = 2  # ecolab_snowflake — must match `make topic-dkg-import`
DEFAULT_SCOPE = "full_gapless"
DEFAULT_GOAL_NAME = "dkg-per-topic"

# Per-goal-name title templates. `{domain}`, `{topic}`, `{fsrc_slug}` get
# str.format()'d into both the seed-ticket title and the goal name.
GOAL_TITLE_TEMPLATES: dict[str, str] = {
    "dkg-per-topic": "Populate DKG: {domain} / {topic} (fsrc:{fsrc_slug})",
    "dkg-column-patch": "Patch DKG columns: {domain} / {topic} (fsrc:{fsrc_slug})",
}
DEFAULT_TEMPLATE_ID = "dkg"
DEFAULT_MAX_PARALLEL_AGENTS = 4
DEFAULT_PROVIDER = "cortex"

# Role → (model id, max_tokens). Mirrors the Anthropic-native /
# Cortex-hosted entries in
# `datafold/knowledge_graph/agent_prompts.py::MODEL_PRESETS` so the
# `claude-*` model strings are the same regardless of provider — only the
# `provider` field changes. lead keeps the template's opus-tier sizing
# (deep planning); developer + reviewer use the worker-tier sonnet.
ROLE_MODEL_SIZING: dict[str, tuple[str, int]] = {
    "lead": ("claude-opus-4-7", 128000),
    "developer": ("claude-sonnet-4-6", 64000),
    "reviewer": ("claude-sonnet-4-6", 64000),
}

PROVIDER_CHOICES: dict[str, str] = {
    "cortex": "snowflake_cortex",
    "anthropic": "anthropic",
}

# Per-role extras layered on top of the curated `dkg` template's
# `_dkg_toolboxes_for(role)` defaults. The upstream template deliberately
# omits `database` so the agent stays focused on parsing; we add it back
# for developer + reviewer because the parser alone can't resolve
# `SELECT *` (no column list without `INFORMATION_SCHEMA`) or verify a
# guessed catalog on a 2-part `tbl:` id before upserting. Lead doesn't
# need raw DB access — it has `knowledge_graph_search` for narrative
# survey. The attached `data_sources` (ecolab_snowflake) is the credential
# wire, so no extra plumbing is required at the goal-spec level.
EXTRA_TOOLBOXES_PER_ROLE: dict[str, set[str]] = {
    "developer": {"database"},
    "reviewer": {"database"},
    "lead": set(),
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


def render_file_list(src_dir: Path) -> tuple[int, str]:
    """Enumerate .sql files under src_dir and render as a markdown bullet list.

    Returns (count, bullet_list_text). Paths are emitted relative to src_dir
    and sorted alphabetically. Subdirectories are included via rglob so this
    works for scopes that nest files (today phase1/output is flat; future
    scopes may not be).
    """
    files = sorted(p.relative_to(src_dir) for p in src_dir.rglob("*.sql"))
    if not files:
        return 0, "_(no .sql files found — re-run `make topic-dkg-import` first)_"
    bullets = "\n".join(f"- `{p}`" for p in files)
    return len(files), bullets


def fetch_template_spec(base_url: str, api_key: str, template_id: str) -> dict:
    """GET /api/internal/bolt/templates → find template_id → return spec dict.

    The spec is a serialized `PartialGoalSpec` — roles already carry their
    materialized system_prompt (from KG_ROLE_PROMPTS), toolboxes, and
    llm_config. Fields the template doesn't pin (data_sources, repos,
    org_id) are absent from this payload; we add them in build_request.
    """
    url = f"{base_url.rstrip('/')}/api/internal/bolt/templates"
    resp = requests.get(
        url,
        headers={"Authorization": f"Key {api_key}"},
        timeout=30,
    )
    resp.raise_for_status()
    templates = resp.json()
    for t in templates:
        if t.get("id") == template_id:
            return t["spec"]
    available = ", ".join(t.get("id", "?") for t in templates)
    raise SystemExit(f"Template {template_id!r} not found. Available: {available}")


def materialize_template_spec_locally(template_id: str) -> dict:
    """Import GOAL_TEMPLATES from the local datafold checkout and return the
    serialized PartialGoalSpec for `template_id`. Used in dry-run mode to
    preview the *full* request body (including role prompts + toolboxes +
    llm_config) without an HTTP fetch.

    Datafold imports pull in sqlalchemy / fastapi / settings — the user's
    python env on the datafold pod has them installed. If imports fail, we
    fall back to a placeholder so the dry-run still produces something.
    """
    sys.path.insert(0, str(DATAFOLD_DIR))
    from datafold.thunderbolt.v2.templates import GOAL_TEMPLATES  # type: ignore

    for template in GOAL_TEMPLATES:
        if template.id == template_id:
            # PartialGoalSpec is a pydantic.create_model runtime build; the
            # runtime class IS a BaseModel even though static analyzers
            # can't see model_dump on it.
            # `mode="json"` so set[ToolboxKind] → list[str] and any Enum / UUID
            # values serialize to plain JSON primitives. Plain model_dump
            # leaves the set in place, which json.dumps then chokes on.
            return template.spec.model_dump(exclude_none=True, mode="json")  # type: ignore[attr-defined]
    available = ", ".join(t.id for t in GOAL_TEMPLATES)
    raise SystemExit(f"Template {template_id!r} not found locally. Available: {available}")


def build_llm_config(
    *,
    role: str,
    provider: str,
    snowflake_data_source_id: int | None,
) -> dict:
    """Build a per-role LlmConfig dict. Bedrock defaults in the template
    don't work on this deployment (no `SA_AWS_ROLE_ARN`); we must use
    Cortex or Anthropic. The `claude-*` model strings are identical
    across providers — only the `provider` value (and the cortex DS id)
    differs."""
    model, max_tokens = ROLE_MODEL_SIZING[role]
    config: dict = {
        "provider": PROVIDER_CHOICES[provider],
        "model": model,
        "max_tokens": max_tokens,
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
    template_spec: dict,
    domain: str,
    topic: str,
    fsrc_slug: str,
    org_id: int,
    repo_id: int,
    data_source_id: int,
    provider: str,
    snowflake_data_source_id: int | None,
    initial_task_body: str,
    goal_title: str,
) -> dict:
    """Layer workspace-specific fields + topic-scoped initial task on top of
    the template's PartialGoalSpec. Returns a CreateGoalRequest body.
    """
    # Rewrite per-role llm_config + extend toolboxes:
    #  - llm_config: template ships Bedrock presets (`opus-4-7` / `sonnet`
    #    via `_default_model_for`); this deployment has no Bedrock auth.
    #    Same model strings, different provider.
    #  - toolboxes: extend (not replace) the curated `_dkg_toolboxes_for`
    #    default with `EXTRA_TOOLBOXES_PER_ROLE` — see that constant's
    #    docstring for why we add `database` for developer + reviewer.
    template_roles = template_spec.get("roles") or []
    rewritten_roles = []
    for role in template_roles:
        role_name = role.get("name")
        if role_name in ROLE_MODEL_SIZING:
            extras = EXTRA_TOOLBOXES_PER_ROLE.get(role_name, set())
            role = {
                **role,
                "llm_config": build_llm_config(
                    role=role_name,
                    provider=provider,
                    snowflake_data_source_id=snowflake_data_source_id,
                ),
                "toolboxes": sorted(set(role.get("toolboxes") or []) | extras),
            }
        rewritten_roles.append(role)

    spec: dict = {
        # Start from the template's serialized PartialGoalSpec — roles
        # already have system_prompt + toolboxes baked in. llm_config gets
        # rewritten above to swap Bedrock → cortex/anthropic.
        **{k: v for k, v in template_spec.items() if v is not None and k != "roles"},
        "roles": rewritten_roles,
        # Override / add: workspace-specific bits the template doesn't pin.
        "org_id": org_id,
        "max_parallel_agents": DEFAULT_MAX_PARALLEL_AGENTS,
        "data_sources": [
            {
                "data_source_id": data_source_id,
                "label": "ecolab_snowflake",
                "description": (
                    "Ecolab Snowflake instance. Wired in so "
                    "`upsert_nodes_and_edges` auto-attaches "
                    "`resolution = {data_source_id, path, updated_time}` "
                    "to fully-qualified Datasets — do not write resolution by hand."
                ),
            }
        ],
        "repos": [
            {
                "repo_id": repo_id,
                "label": "dma_ecolab_dbt",
                "description": (
                    "Ecolab dbt workspace. Read-only here — agents read "
                    "`datafold/knowledge_graph/spec.yaml`, `AGENT_BRIEF.md`, "
                    "and the prompts directory for ontology + ID conventions. "
                    "Parsing output lands in the DKG, not on disk."
                ),
                "access": "read",
            }
        ],
        # The override that motivated this whole rewrite — replace the
        # template's curated default with our topic-scoped body. The
        # template's `roles` carry `assigned_to`-friendly default behavior
        # via `seed_ticket_role()`, so we leave `assigned_to` unset and let
        # the server route the seed ticket.
        "initial_tasks": [
            {
                "title": goal_title,
                "description": initial_task_body,
            }
        ],
    }
    return {
        "name": goal_title,
        "auto_start": True,
        "spec": spec,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True, help="Business domain, e.g. Finance")
    parser.add_argument("--topic", required=True, help="Data topic, e.g. 'Accounts Receivable'")
    parser.add_argument("--project-id", required=True, help="tb_projects.id (UUID)")
    parser.add_argument("--repo-id", type=int, required=True, help="Datafold integration repo ID")
    parser.add_argument("--org-id", type=int, default=DEFAULT_ORG_ID)
    parser.add_argument(
        "--data-source-id",
        type=int,
        default=DEFAULT_DATA_SOURCE_ID,
        help="DKG GraphToolBox data source (FQN validation + `resolution` auto-stamp).",
    )
    parser.add_argument(
        "--template-id",
        default=DEFAULT_TEMPLATE_ID,
        help=f"Bolt GoalTemplate id (default: {DEFAULT_TEMPLATE_ID!r}).",
    )
    parser.add_argument(
        "--provider",
        choices=sorted(PROVIDER_CHOICES.keys()),
        default=DEFAULT_PROVIDER,
        help=(
            f"LLM provider for all three roles (default: {DEFAULT_PROVIDER!r}). "
            "Overrides the template's Bedrock defaults — this deployment has "
            "no Bedrock auth."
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
        "--scope",
        default=DEFAULT_SCOPE,
        help=f"Legacy SQL scope (matches Makefile SCOPE). Default: {DEFAULT_SCOPE}",
    )
    parser.add_argument(
        "--goal-name",
        default=DEFAULT_GOAL_NAME,
        choices=sorted(GOAL_TITLE_TEMPLATES.keys()),
        help=(
            f"Which goal prompt to use (default: {DEFAULT_GOAL_NAME!r}). "
            "Maps to `prompts/<goal-name>/initial-task.md` and names the "
            "request-JSON dry-run file `tmp/<goal-name>-<fsrc_slug>.request.json`. "
            "Only `dkg-per-topic` reads SQL files off disk; other goals "
            "patch the existing DKG, so the `old/<scope>/...` directory check is skipped."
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

    snowflake_ds_id: int | None = None
    if args.provider == "cortex":
        snowflake_ds_id = (
            args.snowflake_data_source_id
            if args.snowflake_data_source_id is not None
            else args.data_source_id
        )

    fsrc_slug = f"{slugify(args.domain)}.{slugify(args.topic)}"

    prompts_dir = REPO_ROOT / "prompts" / args.goal_name
    initial_task_file = prompts_dir / "initial-task.md"
    if not initial_task_file.is_file():
        print(f"prompt file not found: {initial_task_file}", file=sys.stderr)
        sys.exit(2)

    # Only the SQL-parsing goal needs the legacy `old/<scope>/...` source tree.
    # Patch-style goals operate on the existing DKG and don't read SQL off disk.
    if args.goal_name == "dkg-per-topic":
        src_dir = REPO_ROOT / "old" / args.scope / args.domain / args.topic
        if not src_dir.is_dir():
            print(
                f"old/{args.scope}/{args.domain}/{args.topic} not found — "
                "run `make topic-dkg-import` first (and confirm SCOPE matches)",
                file=sys.stderr,
            )
            sys.exit(2)
        file_count, file_list = render_file_list(src_dir)
    else:
        file_count, file_list = 0, ""

    initial_task_body = substitute(
        initial_task_file.read_text(),
        domain=args.domain,
        topic=args.topic,
        fsrc_slug=fsrc_slug,
        scope=args.scope,
        file_count=str(file_count),
        file_list=file_list,
    )

    goal_title = GOAL_TITLE_TEMPLATES[args.goal_name].format(
        domain=args.domain, topic=args.topic, fsrc_slug=fsrc_slug,
    )

    base_url = os.environ.get("DATAFOLD_BASE_URL", "").rstrip("/")
    api_key = os.environ.get("DATAFOLD_API_KEY", "")

    out_dir = REPO_ROOT / "tmp"
    out_dir.mkdir(exist_ok=True)
    request_path = out_dir / f"{args.goal_name}-{fsrc_slug}.request.json"

    if not args.execute:
        # Dry-run: materialize the template spec from the local datafold
        # checkout so the reviewer sees the *full* request body — roles,
        # toolboxes, llm_config, and the materialized KG_ROLE_PROMPTS
        # bodies. Falls back to a placeholder if the local import fails
        # (e.g. running outside the datafold pod env).
        try:
            template_spec = materialize_template_spec_locally(args.template_id)
            spec_source = f"materialized locally from {DATAFOLD_DIR}"
        except Exception as exc:  # noqa: BLE001 — fallback path, surface the cause
            template_spec = {
                "__placeholder__": (
                    f"Template {args.template_id!r} spec not materialized locally "
                    f"({type(exc).__name__}: {exc}). At --execute time it will "
                    f"come from `GET /api/internal/bolt/templates`."
                )
            }
            spec_source = f"placeholder ({type(exc).__name__})"
        request_body = build_request(
            template_spec=template_spec,
            domain=args.domain,
            topic=args.topic,
            fsrc_slug=fsrc_slug,
            org_id=args.org_id,
            repo_id=args.repo_id,
            data_source_id=args.data_source_id,
            provider=args.provider,
            snowflake_data_source_id=snowflake_ds_id,
            initial_task_body=initial_task_body,
            goal_title=goal_title,
        )
        request_path.write_text(json.dumps(request_body, indent=2))
        print(f"[dry-run] template spec: {spec_source}")
        print(f"[dry-run] rendered request -> {request_path}")
        print(
            "[dry-run] re-run with --execute (and DATAFOLD_BASE_URL + "
            "DATAFOLD_API_KEY env vars) to actually POST."
        )
        return

    if not base_url or not api_key:
        raise SystemExit(
            "DATAFOLD_BASE_URL and DATAFOLD_API_KEY must be set when --execute is passed."
        )

    template_spec = fetch_template_spec(base_url, api_key, args.template_id)
    request_body = build_request(
        template_spec=template_spec,
        domain=args.domain,
        topic=args.topic,
        fsrc_slug=fsrc_slug,
        org_id=args.org_id,
        repo_id=args.repo_id,
        data_source_id=args.data_source_id,
        provider=args.provider,
        snowflake_data_source_id=snowflake_ds_id,
        initial_task_body=initial_task_body,
        goal_title=goal_title,
    )
    request_path.write_text(json.dumps(request_body, indent=2))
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
