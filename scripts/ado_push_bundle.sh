#!/usr/bin/env bash
# Push a dbt bundle from `new/<BUNDLE>/` to its Azure DevOps repo on
# `ecolabdev` / `EDP-DBT`. The ADO repo must already exist — ecolab
# creates it for us; this script never creates repos. One-way: never
# pulls; the local bundle is the source of truth.
#
# Usage:
#   scripts/ado_push_bundle.sh <bundle>            # push to existing repo
#   scripts/ado_push_bundle.sh <bundle> check      # probe only; no mutation
#
# Inputs:
#   $ADO_PAT_FILE   path to PAT file (sourced via .env; same PAT as
#                   `make ado-check` / `make dbt-deps`). Needs only
#                   `Code: Read` + `Code: Contribute`.
#
# Mapping:
#   scripts/ado_bundle_repos.tsv  rows of "<bundle>\t<ado_repo_name>".
#                                 Missing row → hard error, no implicit
#                                 naming.
#
# Target branch:
#   Always pushes to `refs/heads/feature/datafold` — never to `main`.
#   Ecolab takes the branch from there (PR into their `main` is their
#   call, not ours).
#
# Force-push:
#   FORCE=1  overwrite `feature/datafold` even if it has diverged.
#            Default is a normal push; non-fast-forward fails loudly so
#            a human decides whether to force.
set -uo pipefail

BUNDLE="${1:-}"
ACTION="${2:-push}"  # push | check

ADO_ORG="ecolabdev"
ADO_PROJECT="EDP-DBT"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MAPPING_FILE="$REPO_ROOT/scripts/ado_bundle_repos.tsv"
TEMPLATE_GITIGNORE="$REPO_ROOT/dbt_code_requirements/gitignore.template"

usage() {
    cat >&2 <<EOF
usage: scripts/ado_push_bundle.sh <bundle> [check|push]
       FORCE=1 scripts/ado_push_bundle.sh <bundle>     # force-push feature/datafold
EOF
}

ADO_BRANCH="feature/datafold"

if [[ -z "$BUNDLE" || ( "$ACTION" != "push" && "$ACTION" != "check" ) ]]; then
    usage; exit 2
fi

BUNDLE_DIR="$REPO_ROOT/new/$BUNDLE"
if [[ ! -d "$BUNDLE_DIR" ]]; then
    echo "FAIL: bundle directory $BUNDLE_DIR not found." >&2
    exit 2
fi

# --- PAT
if [[ -z "${ADO_PAT_FILE:-}" ]]; then
    echo "FAIL: ADO_PAT_FILE is not set. Add it to .env (see .env.example)." >&2
    exit 1
fi
if [[ ! -r "$ADO_PAT_FILE" ]]; then
    echo "FAIL: ADO_PAT_FILE=$ADO_PAT_FILE is not a readable file." >&2
    exit 1
fi
PAT="$(tr -d '[:space:]' < "$ADO_PAT_FILE")"
if [[ -z "$PAT" ]]; then
    echo "FAIL: ADO_PAT_FILE=$ADO_PAT_FILE is empty." >&2
    exit 1
fi

# --- Mapping lookup. TSV with `#` comments + blank lines tolerated.
if [[ ! -r "$MAPPING_FILE" ]]; then
    echo "FAIL: mapping file $MAPPING_FILE not found." >&2
    exit 2
fi
ADO_REPO="$(awk -v b="$BUNDLE" -F'\t' '
    /^[[:space:]]*#/ {next}
    NF>=2 && $1==b {print $2; exit}
' "$MAPPING_FILE")"
if [[ -z "$ADO_REPO" ]]; then
    echo "FAIL: no ADO repo mapping for bundle '$BUNDLE' in $MAPPING_FILE." >&2
    echo "      Add a row, then retry:" >&2
    echo "          printf '%s\\t%s\\n' '$BUNDLE' '<ado_repo_name>' >> $MAPPING_FILE" >&2
    exit 2
fi

API_BASE="https://dev.azure.com/$ADO_ORG/$ADO_PROJECT/_apis/git/repositories"
PUSH_URL="https://pat:${PAT}@dev.azure.com/$ADO_ORG/$ADO_PROJECT/_git/$ADO_REPO"
DISPLAY_URL="https://dev.azure.com/$ADO_ORG/$ADO_PROJECT/_git/$ADO_REPO"

# Curl wrapper. Echoes "<HTTP_CODE>\t<BODY>". `-u :$PAT` is Azure DevOps'
# documented Basic-auth scheme for PATs (empty user, PAT as password).
http() {
    local method="$1" url="$2" body_file="${3:-}"
    local out code body
    if [[ -n "$body_file" ]]; then
        out="$(curl -sS -u ":$PAT" -X "$method" \
                    -H "Content-Type: application/json" \
                    --data "@$body_file" -w '\n%{http_code}' "$url")"
    else
        out="$(curl -sS -u ":$PAT" -X "$method" \
                    -w '\n%{http_code}' "$url")"
    fi
    code="$(printf '%s' "$out" | tail -n1)"
    body="$(printf '%s' "$out" | sed '$d')"
    printf '%s\t%s' "$code" "$body"
}

echo "==> Probing repo $ADO_ORG/$ADO_PROJECT/$ADO_REPO"
probe="$(http GET "$API_BASE/$ADO_REPO?api-version=7.0")"
code="$(printf '%s' "$probe" | cut -f1)"
body="$(printf '%s' "$probe" | cut -f2-)"

case "$code" in
    200)
        echo "    exists."
        ;;
    404)
        echo "FAIL: ADO repo '$ADO_REPO' does not exist in $ADO_PROJECT." >&2
        echo "      This script does not create repos — ask ecolab to create" >&2
        echo "      '$ADO_REPO' on $ADO_ORG/$ADO_PROJECT, then re-run." >&2
        exit 1
        ;;
    401|403)
        echo "FAIL: HTTP $code from ADO when probing repo. PAT likely lacks 'Code: Read' on $ADO_PROJECT." >&2
        echo "      Response: $body" >&2
        exit 1
        ;;
    *)
        echo "FAIL: unexpected HTTP $code from ADO when probing repo." >&2
        echo "      Response: $body" >&2
        exit 1
        ;;
esac

if [[ "$ACTION" == "check" ]]; then
    exit 0
fi

# --- Ensure bundle has a .gitignore. Newly-scaffolded bundles get one via
# scripts/scaffold_bundle.py; backfill for pre-existing bundles here.
if [[ ! -f "$BUNDLE_DIR/.gitignore" ]]; then
    if [[ ! -r "$TEMPLATE_GITIGNORE" ]]; then
        echo "FAIL: bundle is missing .gitignore and template $TEMPLATE_GITIGNORE not readable." >&2
        exit 2
    fi
    echo "==> Stamping .gitignore from $TEMPLATE_GITIGNORE"
    cp "$TEMPLATE_GITIGNORE" "$BUNDLE_DIR/.gitignore"
fi

cd "$BUNDLE_DIR"

if [[ ! -d .git ]]; then
    echo "==> git init"
    git init -q
fi

# Drop entries that the .gitignore now excludes but were staged earlier
# (e.g. `.venv/` from a pre-gitignore scaffold). Safe to re-run: matches
# nothing on already-clean repos.
CACHED_IGNORED="$(git ls-files -i -c --exclude-from=.gitignore 2>/dev/null || true)"
if [[ -n "$CACHED_IGNORED" ]]; then
    echo "==> Un-staging $(printf '%s\n' "$CACHED_IGNORED" | wc -l) previously-cached ignored paths"
    printf '%s\n' "$CACHED_IGNORED" | xargs -d '\n' git rm --cached -q --
fi

git add -A

# Local branch tracks the ADO target branch so the working tree in
# new/<bundle>/ stays consistent with what's on the remote.
git branch -M "$ADO_BRANCH" 2>/dev/null || true

if git diff --cached --quiet 2>/dev/null && git rev-parse --verify HEAD >/dev/null 2>&1; then
    echo "==> No staged changes; pushing existing HEAD."
elif git diff --cached --quiet 2>/dev/null; then
    echo "FAIL: nothing to commit and no existing commit on $ADO_BRANCH." >&2
    exit 2
else
    # --no-verify: bundle pre-commit hooks (sqlfluff, custom dbt checks)
    # belong to the bundle's own quality gates and are exercised by
    # `make check` upstream of this script. Push is a transport step and
    # shouldn't re-gate; without --no-verify, a lint failure here leaves
    # the bundle's git in a no-HEAD state and the push fails confusingly
    # with "src refspec HEAD does not match".
    if ! git -c user.email=ado-push@local -c user.name="ado-push" \
           commit --no-verify -q -m "sync bundle '$BUNDLE' from dma-ecolab-dbt"; then
        echo "FAIL: git commit in $BUNDLE_DIR failed (even with --no-verify)." >&2
        echo "      Inspect: cd $BUNDLE_DIR && git status" >&2
        exit 1
    fi
    echo "==> Committed $(git rev-parse --short HEAD)"
fi

FORCE_FLAG=""
if [[ -n "${FORCE:-}" ]]; then
    FORCE_FLAG="--force"
fi

echo "==> Pushing to $DISPLAY_URL ($ADO_BRANCH; $([ -n "$FORCE_FLAG" ] && echo force-push || echo normal push))"
# --no-verify: same rationale as the commit step above — the bundle's
# pre-push hooks are checked by `make check`, not by the transport step
# that moves them to ecolab.
if ! GIT_TERMINAL_PROMPT=0 git push --no-verify $FORCE_FLAG "$PUSH_URL" "HEAD:refs/heads/$ADO_BRANCH"; then
    cat >&2 <<EOF
FAIL: git push to $DISPLAY_URL ($ADO_BRANCH) failed.
      Common causes:
        - Non-fast-forward: ADO's $ADO_BRANCH has commits we don't have.
          Inspect the divergence first; a human can re-run with FORCE=1 if
          overwriting is the right call (local is source of truth, but
          force-push is deliberate, not the default).
        - 403 / permission: PAT lacks 'Code: Contribute' on $ADO_PROJECT,
          or your identity lacks GenericContribute on the repo.
        - Branch policy on '$ADO_BRANCH': may require opening a PR via ADO
          rather than pushing directly.
EOF
    exit 1
fi

echo "OK: pushed bundle '$BUNDLE' → $DISPLAY_URL ($ADO_BRANCH)"
