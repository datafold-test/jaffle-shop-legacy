#!/usr/bin/env python3
"""Kick off a Thunderbolt SQL-translation goal for a dbt bundle.

Step 5 of the per-(domain, topic) migration pipeline. Steps 3 + 4 have
already stamped placeholder SQL bodies under
`new/<bundle>/models/{staging,intermediate,marts}/` (step 3) and
authored real LAD-filtered audit views under
`new/<bundle>/models/audit/` (step 4). This launcher kicks off the
Thunderbolt goal that fills the placeholder bodies with translated
dbt SQL and validates each mart with `data_diff` against the matching
step-4 audit view.

Mirrors `bolt_dkg.py` (step 2) and is the same shape as clicking
"SQL translation" in the New-goal form, editing the seed, and
clicking Create. Concretely:

  1. Fetches the curated `sql_translation` GoalTemplate from the
     Datafold API (`GET /api/internal/bolt/templates`). The template
     carries the per-role MIGRATION_ROLE_PROMPTS, FULL_MIGRATION_TOOLBOXES,
     and a per-role llm_config split (opus for lead, sonnet for
     developer/reviewer).
  2. Overrides only the template's `initial_tasks[0]` with our bundle-
     scoped task body rendered from `prompts/translate/initial-task.md`
     — same as editing the textbox in the UI's preset modal.
  3. Rewrites per-role `llm_config` to swap the template's Bedrock
     defaults (`opus_bedrock` / `sonnet_bedrock`) for cortex/anthropic.
     This deployment has no `SA_AWS_ROLE_ARN`, so Bedrock would fail
     at first invoke.
  4. Adds workspace-specific `data_sources` (ecolab_snowflake) and
     `repos` (dma-ecolab-dbt, read_write).
  5. POSTs to `/api/internal/bolt/projects/{project_id}/goals` — same
     endpoint the New-goal form uses.

**Interim approach.** The deployed `bolt create-goal` CLI does not yet
accept a `--initial-task-description` flag — without it the seed can't
be overridden from the command line. Once that flag lands upstream
this collapses to a thin wrapper around
`bolt create-goal --template sql_translation --initial-task-description …`.

Defaults to **dry-run**: renders the request payload to
`tmp/translate-<bundle>.request.json` for review and exits. Pass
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
PROMPTS_DIR = REPO_ROOT / "prompts" / "translate"
INITIAL_TASK_FILE = PROMPTS_DIR / "initial-task.md"
DEFAULT_ORG_ID = 1
DEFAULT_DATA_SOURCE_ID = 2  # ecolab_snowflake — matches steps 2 / 3 / 4
DEFAULT_TEMPLATE_ID = "sql_translation"
DEFAULT_MAX_PARALLEL_AGENTS = 4
DEFAULT_PROVIDER = "cortex"

# Quality gate wired onto every translation goal. It bounces a developer
# ticket back to OPEN *before* the reviewer claims it when the ticket branch
# committed nothing to the repo — the failure mode where a developer
# validates the mart via a `dbt run` from the `/tmp` scratch mount but never
# writes the translated body into the tracked worktree file.
#
# Base discovery is two-tier:
#
#   1. **Authoritative path — `$BOLT_TICKET_BASE_SHA`.** Thunderbolt
#      captures the goal-branch tip at ticket-branch creation time and
#      persists it on `tb_tickets.base_sha`; the orchestrator passes it
#      into every gate run as `BOLT_TICKET_BASE_SHA`. The script trusts
#      this SHA directly — no `merge-base`, no `for-each-ref`. It's
#      immutable per ticket, captured at the only moment that's
#      unambiguous (the `checkout -b` point), and never racing with
#      concurrent sibling-ticket merges into the goal branch.
#
#   2. **Fallback path — ref-ranking heuristic.** Used only when the env
#      var is unset (manual invocation, older orchestrator, ad-hoc CLI
#      runs). Ranks `origin/*` refs by `merge-base(ref, HEAD)` distance
#      to HEAD and picks the closest non-own ref. Handles linear and
#      parallel-fork topologies, but can occasionally pick an unrelated
#      open feature branch when the goal branch isn't a viable
#      candidate. Acceptable as a fallback; the SHA path is the right
#      answer.
#
# Common guardrails (both tiers):
#   * Skip the bare `origin` short name from `for-each-ref`: it surfaces
#     the `refs/remotes/origin/HEAD` symref as just `origin`, which
#     resolves to `origin/main` and would shadow closer goal/ticket refs.
#   * Prefer non-own refs over `origin/<my_branch>` (the ticket's own
#     pushed tip): a self-ref diff would only show "since last push"
#     instead of the full ticket scope.
#   * When the worktree is dirty, the OK output also lists `git status
#     --porcelain` so a silent OK can't gloss over uncommitted edits.
#
# `expose_as_tool` (default True) also surfaces this gate as
# `quality_gate_*` to the developer role, which already carries the
# QUALITY_GATES toolbox via the template default. The
# `BOLT_TICKET_BASE_SHA` value flows in through the toolbox in that path
# too.
_TICKET_HAS_CHANGES_SCRIPT = r"""#!/usr/bin/env bash
set -uo pipefail
head_sha=$(git rev-parse HEAD)
my_branch=$(git symbolic-ref --short HEAD 2>/dev/null || echo "")
base=""
base_ref=""
# Tier 1: orchestrator passed the ticket's fork-point SHA via
# $BOLT_TICKET_BASE_SHA. Trust it directly — no merge-base, no ranking.
# Validates the SHA exists locally (defends against a clone that didn't
# fetch the goal branch, e.g. a partial fetch); silently falls through
# to Tier 2 if not. `base_ref` is the SHA's short form for the log line
# since there's no symbolic name attached.
if [ -n "${BOLT_TICKET_BASE_SHA:-}" ]; then
  if git cat-file -e "${BOLT_TICKET_BASE_SHA}^{commit}" 2>/dev/null; then
    if [ "$BOLT_TICKET_BASE_SHA" != "$head_sha" ]; then
      base="$BOLT_TICKET_BASE_SHA"
      base_ref="ticket fork point ($(git rev-parse --short "$BOLT_TICKET_BASE_SHA"))"
    fi
  fi
fi
# Tier 2: fall back to ref-ranking when the env-var path didn't yield a
# base. Rank origin/* refs by `merge-base(ref, HEAD)` distance to HEAD;
# smallest distance wins, with non-own refs preferred over origin/<my_branch>.
if [ -z "$base" ]; then
  best_dist=""
  best_is_own=""
  for ref in $(git for-each-ref --format='%(refname:short)' refs/remotes/origin); do
    [ "$ref" = "origin" ] && continue
    ref_sha=$(git rev-parse "$ref" 2>/dev/null) || continue
    [ "$ref_sha" = "$head_sha" ] && continue
    mb=$(git merge-base "$ref" HEAD 2>/dev/null) || continue
    [ "$mb" = "$head_sha" ] && continue
    dist=$(git rev-list --count "$mb"..HEAD)
    is_own=0
    if [ -n "$my_branch" ] && [ "$ref" = "origin/$my_branch" ]; then is_own=1; fi
    better=0
    if [ -z "$best_dist" ]; then
      better=1
    elif [ "$best_is_own" -eq 1 ] && [ "$is_own" -eq 0 ]; then
      better=1
    elif [ "$best_is_own" -eq "$is_own" ] && [ "$dist" -lt "$best_dist" ]; then
      better=1
    fi
    if [ "$better" -eq 1 ]; then
      best_dist="$dist"
      best_is_own="$is_own"
      base="$mb"
      base_ref="merge-base($ref, HEAD)"
    fi
  done
fi
dirty=$(git status --porcelain)
if [ -z "$base" ]; then
  if [ -n "$dirty" ]; then
    echo "OK: uncommitted changes present in the working tree (no goal-branch base found)."
    echo ""
    echo "Working-tree changes (NOT committed — commit before submitting):"
    echo "$dirty"
    exit 0
  fi
  echo "FAIL: this ticket branch has no commits on top of the goal branch — nothing was committed."
  echo "Hint: a 'dbt run' from /tmp validates SQL in Snowflake but is NOT a commit. Write the file under the repo worktree and commit it."
  exit 1
fi
if git diff --quiet "$base"..HEAD && [ -z "$dirty" ]; then
  echo "FAIL: no file changes vs $base_ref — the deliverable was not written to the tracked repo."
  echo "Hint: validating in Snowflake from /tmp does not stage your file. Write it under the worktree and commit before review."
  exit 1
fi
short_base=$(git rev-parse --short "$base")
echo "OK: ticket branch has changes vs $base_ref (= $short_base)."
echo ""
echo "Committed changes (this ticket's branch vs $base_ref):"
git diff --name-only "$base"..HEAD
if [ -n "$dirty" ]; then
  echo ""
  echo "WARNING — working tree has uncommitted changes (commit them before submitting):"
  echo "$dirty"
fi
"""

TRANSLATION_QUALITY_GATES: list[dict] = [
    {
        "name": "ticket_has_changes",
        "description": (
            "Fails if this ticket branch has no committed (or uncommitted) file "
            "changes versus the goal branch. A successful `dbt run` from /tmp "
            "validates SQL in Snowflake but does NOT save your work — the "
            "deliverable must be written under the repo worktree and committed. "
            "Run this before submitting for review."
        ),
        "execution": {"script": _TICKET_HAS_CHANGES_SCRIPT},
        "timeout_seconds": 120,
        "expose_as_tool": True,
    }
]

# Role → (model id, max_tokens). Mirrors the upstream
# `_default_model_for(role)` (templates.py): opus_bedrock for lead,
# sonnet_bedrock for developer/reviewer. Same `claude-*` model strings
# regardless of provider — only the `provider` field changes when we
# swap Bedrock for cortex/anthropic below.
ROLE_MODEL_SIZING: dict[str, tuple[str, int]] = {
    "lead": ("claude-opus-4-7", 128000),
    "developer": ("claude-sonnet-4-6", 64000),
    "reviewer": ("claude-sonnet-4-6", 64000),
}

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


def fetch_template_spec(base_url: str, api_key: str, template_id: str) -> dict:
    """GET /api/internal/bolt/templates → find template_id → return spec dict.

    The spec is a serialized `PartialGoalSpec` — roles already carry their
    materialized `system_prompt` (from MIGRATION_ROLE_PROMPTS), `toolboxes`
    (FULL_MIGRATION_TOOLBOXES), and `llm_config`. Fields the template
    doesn't pin (data_sources, repos, org_id, max_parallel_agents) are
    absent from this payload; we add them in `build_request`.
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
    serialized PartialGoalSpec for `template_id`. Used in dry-run mode so
    the reviewer sees the full request body (role prompts + toolboxes +
    llm_config) without an HTTP fetch.
    """
    sys.path.insert(0, str(DATAFOLD_DIR))
    from datafold.thunderbolt.v2.templates import GOAL_TEMPLATES  # type: ignore

    for template in GOAL_TEMPLATES:
        if template.id == template_id:
            # PartialGoalSpec is a pydantic.create_model runtime build; the
            # runtime class IS a BaseModel even though static analyzers
            # can't see model_dump on it. `mode="json"` so set[ToolboxKind]
            # → list[str] and any Enum values serialize to JSON primitives.
            return template.spec.model_dump(exclude_none=True, mode="json")  # type: ignore[attr-defined]
    available = ", ".join(t.id for t in GOAL_TEMPLATES)
    raise SystemExit(f"Template {template_id!r} not found locally. Available: {available}")


def build_llm_config(
    *,
    role: str,
    provider: str,
    snowflake_data_source_id: int | None,
) -> dict:
    """Build a per-role LlmConfig dict. The template's Bedrock defaults
    don't work on this deployment (no `SA_AWS_ROLE_ARN`); we must use
    Cortex or Anthropic. The `claude-*` model strings are identical
    across providers — only the `provider` value (and the cortex DS id)
    differs.
    """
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
    bundle: str,
    domain: str,
    topic: str,
    org_id: int,
    repo_id: int,
    data_source_id: int,
    provider: str,
    snowflake_data_source_id: int | None,
    initial_task_body: str,
    enable_ci_checks_gate: bool = True,
) -> dict:
    """Layer workspace-specific fields + bundle-scoped initial task on top
    of the template's PartialGoalSpec. Returns a CreateGoalRequest body.

    Only `initial_tasks[0]` and per-role `llm_config` are rewritten —
    everything else (role names, system_prompts, toolboxes) flows
    through from the template as-is. This is the UI-equivalent flow:
    click the template, edit the seed, click Create.
    """
    # Rewrite per-role llm_config (Bedrock → cortex/anthropic). Toolboxes
    # and system_prompt stay untouched — the template's
    # `FULL_MIGRATION_TOOLBOXES` and `MIGRATION_ROLE_PROMPTS` are exactly
    # what we want.
    template_roles = template_spec.get("roles") or []
    rewritten_roles = []
    for role in template_roles:
        role_name = role.get("name")
        if role_name in ROLE_MODEL_SIZING:
            role = {
                **role,
                "llm_config": build_llm_config(
                    role=role_name,
                    provider=provider,
                    snowflake_data_source_id=snowflake_data_source_id,
                ),
            }
        rewritten_roles.append(role)

    goal_title = f"Translate SQL: {bundle} ({domain} / {topic})"

    # CI-checks gate — ON by default; opt out per-launch with --no-ci-checks-gate.
    # Runs this repo's full CI *lint* suite (the pre-commit hooks: sqlfluff lint,
    # yamllint, the project check_*.py hooks) + `dbt parse` for one bundle, via
    # scripts/quality_gate_checks.sh. PREREQUISITE: Ecolab Snowflake must be
    # reachable in-cluster (the sqlfluff dbt-templater + dbt parse connect). If
    # not, disable it (--no-ci-checks-gate) or every goal review fails on the gate.
    quality_gates = list(TRANSLATION_QUALITY_GATES)
    if enable_ci_checks_gate:
        quality_gates.append(
            {
                "name": "ci_checks",
                "description": (
                    "Run the repo's CI lint suite for this bundle — the pre-commit "
                    "hooks (sqlfluff lint, yamllint, the project check_*.py structural/"
                    "naming/contract checks) plus `dbt parse`, against Ecolab Snowflake. "
                    "Lint-only (no auto-fix); run before submitting for review."
                ),
                # script_path resolves against the rw repo root; working_directory
                # makes the bundle the CWD. Thunderbolt renders the Snowflake
                # profiles.yml from the `ecolab_snowflake` data source and injects
                # DBT_PROFILES_DIR / DBT_PROJECT_DIR (dbt_profile_from_data_source).
                "execution": {"script_path": "scripts/quality_gate_checks.sh"},
                "working_directory": f"new/{bundle}",
                "dbt_profile_from_data_source": "ecolab_snowflake",
                # The worker image lacks the lint toolchain. Thunderbolt builds a
                # managed venv with these (mirroring run_dbt) and prepends its bin to
                # the gate's PATH. pre-commit bootstraps the sqlfluff/yamllint hook
                # envs itself from .pre-commit-config.yaml; the managed venv only needs
                # the orchestrator + dbt + the `language: system` hooks' imports.
                "python_env_packages": [
                    "pre-commit",
                    "dbt-snowflake",
                    "pyyaml",
                    "ruamel.yaml",
                    "pathspec<0.13",
                ],
                # Generous: the first run pays the pre-commit hook-env bootstrap +
                # dbt deps + parse (cached after).
                "timeout_seconds": 1800,
                "expose_as_tool": True,
            }
        )

    spec: dict = {
        # Start from the template's serialized PartialGoalSpec — roles
        # already have system_prompt + toolboxes baked in. llm_config got
        # rewritten above; initial_tasks gets overridden below.
        **{
            k: v
            for k, v in template_spec.items()
            if v is not None and k not in ("roles", "initial_tasks", "quality_gates")
        },
        "roles": rewritten_roles,
        # Deterministic pre-review gates: ticket-has-changes (always) + the
        # CI-checks lint gate (on unless --no-ci-checks-gate), assembled above.
        "quality_gates": quality_gates,
        # Workspace-specific bits the template doesn't pin.
        "org_id": org_id,
        "max_parallel_agents": DEFAULT_MAX_PARALLEL_AGENTS,
        "data_sources": [
            {
                "data_source_id": data_source_id,
                "label": "ecolab_snowflake",
                "description": (
                    "Ecolab Snowflake instance. Read-only for the legacy "
                    "mart + IA source tables; the goal also materializes "
                    "translated dbt models via `dbt run` into the schema "
                    "configured on this data source. Per-mart validation "
                    "uses `config(alias='<mart>_<ticket_id>', schema="
                    "'<temp_schema>')` so concurrent developer tickets do "
                    "not collide."
                ),
            }
        ],
        "repos": [
            {
                "repo_id": repo_id,
                "label": "dma_ecolab_dbt",
                "description": (
                    f"Ecolab dbt workspace. Bundle `new/{bundle}/` has "
                    f"placeholder SQL bodies under "
                    f"`models/{{staging,intermediate,marts}}/` (step 3) "
                    f"and step-4 audit views under `models/audit/`. "
                    f"Replace the placeholder bodies with translated dbt "
                    f"SQL for `{domain}` / `{topic}` and validate each "
                    f"mart via `data_diff` against the matching audit "
                    f"view. Do not modify `models/audit/`."
                ),
                "access": "read_write",
            }
        ],
        # The override that motivates this launcher: the template's
        # generic dialect-translation seed (`_SQL_TRANSLATION_INITIAL_TASK`)
        # doesn't know about our bundle layout, audit-view diff target,
        # or AGENT_BRIEF — same as the UI flow where you edit the seed
        # textbox before clicking Create.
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
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--domain", required=True, help="Business domain, e.g. Finance")
    parser.add_argument("--topic", required=True, help="Data topic, e.g. 'Accounts Receivable'")
    parser.add_argument("--project-id", required=True, help="tb_projects.id (UUID)")
    parser.add_argument("--repo-id", type=int, required=True, help="Datafold integration repo ID")
    parser.add_argument("--org-id", type=int, default=DEFAULT_ORG_ID)
    parser.add_argument("--data-source-id", type=int, default=DEFAULT_DATA_SOURCE_ID)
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
        "--execute",
        action="store_true",
        help=(
            "Actually POST to the Datafold API. Without this flag, the script"
            " writes the request body to tmp/ and exits (dry-run / review mode)."
        ),
    )
    parser.add_argument(
        "--ci-checks-gate",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Add the CI-lint-suite quality gate (scripts/quality_gate_checks.sh) to the"
            " goal (default: on). Pass --no-ci-checks-gate to omit it — do so if Ecolab"
            " Snowflake is unreachable in-cluster, otherwise goal reviews fail on the gate."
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

    # Step 5 has two hard preconditions: placeholder bodies it replaces
    # (step 3) and audit views that define its diff target (step 4).
    # Check both before firing so a missing prerequisite surfaces locally
    # rather than wedging the goal halfway through Step 1 discovery.
    placeholder_dirs = [
        bundle_dir / "models" / "staging",
        bundle_dir / "models" / "intermediate",
        bundle_dir / "models" / "marts",
    ]
    placeholder_files = [
        p
        for d in placeholder_dirs
        if d.is_dir()
        for p in d.rglob("*.sql")
    ]
    if not placeholder_files:
        print(
            f"bundle {args.bundle!r} has no SQL under models/{{staging,intermediate,marts}}/ — "
            "run `make bolt-scaffold ... EXECUTE=1` (step 3) before kicking off step 5.",
            file=sys.stderr,
        )
        sys.exit(2)

    audit_dir = bundle_dir / "models" / "audit"
    audit_files = sorted(audit_dir.glob("*.sql")) if audit_dir.is_dir() else []
    if not audit_files:
        print(
            f"bundle {args.bundle!r} has no `models/audit/*.sql` baselines — "
            "run `make bolt-audit ... EXECUTE=1` (step 4) before kicking off step 5. "
            "The translation goal validates each translated mart against the "
            "matching audit view, so a missing baseline means no diff target.",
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
        data_source_id=str(args.data_source_id),
    )

    base_url = os.environ.get("DATAFOLD_BASE_URL", "").rstrip("/")
    api_key = os.environ.get("DATAFOLD_API_KEY", "")

    out_dir = REPO_ROOT / "tmp"
    out_dir.mkdir(exist_ok=True)
    request_path = out_dir / f"translate-{args.bundle}.request.json"

    if not args.execute:
        # Dry-run: materialize the template spec from the local datafold
        # checkout so the reviewer sees the full request body — roles,
        # toolboxes, llm_config, and the materialized MIGRATION_ROLE_PROMPTS
        # bodies. Falls back to a placeholder if the local import fails.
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
            bundle=args.bundle,
            domain=args.domain,
            topic=args.topic,
            org_id=args.org_id,
            repo_id=args.repo_id,
            data_source_id=args.data_source_id,
            provider=args.provider,
            snowflake_data_source_id=snowflake_ds_id,
            initial_task_body=initial_task_body,
            enable_ci_checks_gate=args.ci_checks_gate,
        )
        request_path.write_text(json.dumps(request_body, indent=2))
        print(f"[dry-run] template spec: {spec_source}")
        print(f"[dry-run] rendered request -> {request_path}")
        print(
            f"[dry-run] {len(placeholder_files)} placeholder SQL file(s) discovered "
            f"under new/{args.bundle}/models/{{staging,intermediate,marts}}/."
        )
        print(
            f"[dry-run] {len(audit_files)} audit baseline(s) discovered in "
            f"new/{args.bundle}/models/audit/."
        )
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
        bundle=args.bundle,
        domain=args.domain,
        topic=args.topic,
        org_id=args.org_id,
        repo_id=args.repo_id,
        data_source_id=args.data_source_id,
        provider=args.provider,
        snowflake_data_source_id=snowflake_ds_id,
        initial_task_body=initial_task_body,
        enable_ci_checks_gate=args.ci_checks_gate,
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
