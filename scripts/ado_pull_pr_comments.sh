#!/usr/bin/env bash
# Pull review comments — and their code context — from an OPEN Azure DevOps
# pull request for a bundle's repo on `ecolabdev` / `EDP-DBT`, so the feedback
# can be folded back into the bundle's initial-task.md / REQUIREMENTS.md /
# AGENT_BRIEF.md.
#
# READ-ONLY: never mutates the PR or the repo. Mirrors ado_push_bundle.sh's
# auth + mapping conventions (PAT from $ADO_PAT_FILE; bundle→repo map in
# scripts/ado_bundle_repos.tsv).
#
# Usage:
#   scripts/ado_pull_pr_comments.sh <bundle>            # NEW comments since last run
#   ALL=1   scripts/ado_pull_pr_comments.sh <bundle>    # every comment (ignores watermark; doesn't move it)
#   PR_ID=42 scripts/ado_pull_pr_comments.sh <bundle>   # target a specific PR id
#
# Incremental runs (the "easy to find new comments" part):
#   A per-(repo,PR) watermark — the max comment `lastUpdatedDate` seen — is
#   stored in .ado_pr_state/<repo>-pr<id>.json. Each normal run emits only
#   comments published/edited AFTER the watermark, then advances it. Edited
#   comments resurface (their lastUpdatedDate bumps). ALL=1 prints everything
#   but leaves the watermark untouched.
#
# Output:
#   Markdown digest to stdout AND to tmp/ado_pr_comments/<repo>-pr<id>.md.
#   System/auto threads (reviewer-added, build status, etc.) are skipped;
#   only human `text` comments are shown.
#
# Inputs / env:
#   $ADO_PAT_FILE    path to PAT file (via .env). Needs `Code: Read`.
#   ALL=1            print all comments, ignore + preserve the watermark.
#   PR_ID=<n>        target a specific PR instead of auto-selecting.
#   CONTEXT_LINES=N  lines of code context around a file-anchored comment (default 3).
#   STATE_DIR=<dir>  watermark dir (default <repo_root>/.ado_pr_state).
#   OUT_DIR=<dir>    digest dir (default <repo_root>/tmp/ado_pr_comments).
#
# Requires: curl, jq.
set -uo pipefail

BUNDLE="${1:-}"

ADO_ORG="ecolabdev"
ADO_PROJECT="EDP-DBT"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MAPPING_FILE="$REPO_ROOT/scripts/ado_bundle_repos.tsv"
CONTEXT_LINES="${CONTEXT_LINES:-3}"
STATE_DIR="${STATE_DIR:-$REPO_ROOT/.ado_pr_state}"
OUT_DIR="${OUT_DIR:-$REPO_ROOT/tmp/ado_pr_comments}"

usage() {
    cat >&2 <<EOF
usage: scripts/ado_pull_pr_comments.sh <bundle>
       ALL=1 scripts/ado_pull_pr_comments.sh <bundle>      # every comment
       PR_ID=<n> scripts/ado_pull_pr_comments.sh <bundle>  # specific PR
EOF
}

if [[ -z "$BUNDLE" ]]; then usage; exit 2; fi
for bin in curl jq; do
    command -v "$bin" >/dev/null 2>&1 || { echo "FAIL: '$bin' is required but not on PATH." >&2; exit 1; }
done

BUNDLE_DIR="$REPO_ROOT/new/$BUNDLE"   # used to resolve code context; absence is non-fatal

# --- PAT (same contract as ado_push_bundle.sh / ado_check.sh)
if [[ -z "${ADO_PAT_FILE:-}" ]]; then
    echo "FAIL: ADO_PAT_FILE is not set. Add it to .env (see .env.example)." >&2; exit 1
fi
if [[ ! -r "$ADO_PAT_FILE" ]]; then
    echo "FAIL: ADO_PAT_FILE=$ADO_PAT_FILE is not a readable file." >&2; exit 1
fi
PAT="$(tr -d '[:space:]' < "$ADO_PAT_FILE")"
if [[ -z "$PAT" ]]; then
    echo "FAIL: ADO_PAT_FILE=$ADO_PAT_FILE is empty." >&2; exit 1
fi

# --- Mapping lookup (TSV with `#` comments + blank lines tolerated)
if [[ ! -r "$MAPPING_FILE" ]]; then
    echo "FAIL: mapping file $MAPPING_FILE not found." >&2; exit 2
fi
ADO_REPO="$(awk -v b="$BUNDLE" -F'\t' '
    /^[[:space:]]*#/ {next}
    NF>=2 && $1==b {print $2; exit}
' "$MAPPING_FILE")"
if [[ -z "$ADO_REPO" ]]; then
    echo "FAIL: no ADO repo mapping for bundle '$BUNDLE' in $MAPPING_FILE." >&2; exit 2
fi

API="https://dev.azure.com/$ADO_ORG/$ADO_PROJECT/_apis/git/repositories/$ADO_REPO"

# Curl wrapper. Echoes "<HTTP_CODE>\t<BODY>". `-u :$PAT` is ADO's documented
# Basic-auth scheme for PATs (empty user, PAT as password).
http() {
    local url="$1" out code body
    out="$(curl -sS -u ":$PAT" -H 'Accept: application/json' -w '\n%{http_code}' "$url")"
    code="$(printf '%s' "$out" | tail -n1)"
    body="$(printf '%s' "$out" | sed '$d')"
    printf '%s\t%s' "$code" "$body"
}

fail_http() {  # $1=code $2=body $3=what
    case "$1" in
        401|403) echo "FAIL: HTTP $1 from ADO ($3). PAT likely lacks 'Code: Read' on $ADO_PROJECT." >&2 ;;
        404)     echo "FAIL: HTTP 404 from ADO ($3). Repo '$ADO_REPO' or PR not found." >&2 ;;
        *)       echo "FAIL: unexpected HTTP $1 from ADO ($3)." >&2 ;;
    esac
    echo "      Response: $(printf '%s' "$2" | head -c 400)" >&2
    exit 1
}

# --- Resolve the PR.
if [[ -n "${PR_ID:-}" ]]; then
    PR_ID_SEL="$PR_ID"
else
    echo "==> Looking up active PRs on $ADO_ORG/$ADO_PROJECT/$ADO_REPO" >&2
    resp="$(http "$API/pullrequests?searchCriteria.status=active&\$top=50&api-version=7.0")"
    code="$(printf '%s' "$resp" | cut -f1)"; body="$(printf '%s' "$resp" | cut -f2-)"
    [[ "$code" == "200" ]] || fail_http "$code" "$body" "listing active PRs"
    n="$(printf '%s' "$body" | jq '.value | length')"
    if [[ "$n" -eq 0 ]]; then
        echo "No active (open) pull requests on $ADO_REPO. Nothing to pull." >&2
        exit 0
    fi
    # Prefer the PR whose source branch is feature/datafold (what we push);
    # otherwise the most recently created active PR. Ties broken by highest id.
    PR_ID_SEL="$(printf '%s' "$body" | jq -r '
        ([.value[] | select(.sourceRefName=="refs/heads/feature/datafold")]
         | sort_by(.pullRequestId) | last | .pullRequestId) //
        ([.value[]] | sort_by(.creationDate) | last | .pullRequestId)
    ')"
    if [[ "$n" -gt 1 ]]; then
        echo "    $n active PRs found; selected #$PR_ID_SEL. Override with PR_ID=<n>. Candidates:" >&2
        printf '%s' "$body" | jq -r '.value[] | "      #\(.pullRequestId)  \(.sourceRefName) -> \(.targetRefName)  \(.title)"' >&2
    fi
fi

# --- PR metadata + threads.
resp="$(http "$API/pullrequests/$PR_ID_SEL?api-version=7.0")"
code="$(printf '%s' "$resp" | cut -f1)"; meta="$(printf '%s' "$resp" | cut -f2-)"
[[ "$code" == "200" ]] || fail_http "$code" "$meta" "fetching PR #$PR_ID_SEL"

resp="$(http "$API/pullRequests/$PR_ID_SEL/threads?api-version=7.0")"
code="$(printf '%s' "$resp" | cut -f1)"; threads="$(printf '%s' "$resp" | cut -f2-)"
[[ "$code" == "200" ]] || fail_http "$code" "$threads" "fetching threads for PR #$PR_ID_SEL"

# --- Watermark (incremental support).
mkdir -p "$STATE_DIR"
STATE_FILE="$STATE_DIR/${ADO_REPO}-pr${PR_ID_SEL}.json"
WATERMARK=""
if [[ -r "$STATE_FILE" ]]; then
    WATERMARK="$(jq -r '.last_seen // ""' "$STATE_FILE" 2>/dev/null || echo "")"
fi
ALL_BOOL=false
[[ -n "${ALL:-}" ]] && ALL_BOOL=true

# New global high-water mark across ALL comments (so the watermark always
# advances past everything we observed, human or system).
NEW_WM="$(printf '%s' "$threads" | jq -r '[.value[].comments[]?.lastUpdatedDate] | max // empty')"

# --- Select threads that have at least one human ("text") comment newer than
# the watermark (or all, under ALL=1). Emit one compact JSON object per thread.
selected="$(printf '%s' "$threads" | jq -c \
    --arg since "$WATERMARK" --argjson all "$ALL_BOOL" '
    .value[]
    | . as $t
    | (($t.comments // []) | map(select(.commentType=="text"
          and ($all or ($since=="" ) or (.lastUpdatedDate > $since))))) as $new
    | select(($new | length) > 0)
    | {
        id: $t.id,
        status: ($t.status // "active"),
        filePath: ($t.threadContext.filePath // null),
        startLine: ($t.threadContext.rightFileStart.line // $t.threadContext.leftFileStart.line // null),
        endLine:   ($t.threadContext.rightFileEnd.line   // $t.threadContext.leftFileEnd.line   // null),
        side: (if ($t.threadContext.rightFileStart != null) then "right"
               elif ($t.threadContext.leftFileStart != null) then "left" else null end),
        comments: ($new | map({author: (.author.displayName // "unknown"),
                               date: .lastUpdatedDate, content: .content}))
      }')"

count="$(printf '%s' "$selected" | jq -s 'length')"

PR_TITLE="$(printf '%s' "$meta" | jq -r '.title // "(no title)"')"
PR_SRC="$(printf '%s' "$meta" | jq -r '.sourceRefName // "?"')"
PR_TGT="$(printf '%s' "$meta" | jq -r '.targetRefName // "?"')"
PR_WEB="https://dev.azure.com/$ADO_ORG/$ADO_PROJECT/_git/$ADO_REPO/pullrequest/$PR_ID_SEL"

# --- Render markdown.
mkdir -p "$OUT_DIR"
OUT_FILE="$OUT_DIR/${ADO_REPO}-pr${PR_ID_SEL}.md"

render() {
    echo "# ADO PR review feedback — $ADO_REPO PR #$PR_ID_SEL"
    echo
    echo "- **Title:** $PR_TITLE"
    echo "- **Branches:** \`${PR_SRC#refs/heads/}\` → \`${PR_TGT#refs/heads/}\`"
    echo "- **PR:** $PR_WEB"
    echo "- **Bundle:** \`new/$BUNDLE\`"
    if $ALL_BOOL; then
        echo "- **Scope:** ALL comments (watermark ignored)"
    elif [[ -n "$WATERMARK" ]]; then
        echo "- **Scope:** comments updated after \`$WATERMARK\`"
    else
        echo "- **Scope:** first run — all comments to date"
    fi
    echo "- **New threads in this run:** $count"
    echo
    echo "> Use this as input to refine the bundle's \`initial-task.md\`, \`REQUIREMENTS.md\`,"
    echo "> or \`AGENT_BRIEF.md\` — file-anchored notes usually map to AGENT_BRIEF/REQUIREMENTS"
    echo "> rules; PR-level notes often belong in initial-task.md scope."
    echo
    if [[ "$count" -eq 0 ]]; then
        echo "_No new human comments since last run._"
        return
    fi
    echo "---"
    printf '%s\n' "$selected" | while IFS= read -r t; do
        [[ -z "$t" ]] && continue
        local fp start end side status tid
        fp="$(printf '%s' "$t" | jq -r '.filePath // ""')"
        start="$(printf '%s' "$t" | jq -r '.startLine // ""')"
        end="$(printf '%s' "$t" | jq -r '.endLine // ""')"
        side="$(printf '%s' "$t" | jq -r '.side // ""')"
        status="$(printf '%s' "$t" | jq -r '.status')"
        tid="$(printf '%s' "$t" | jq -r '.id')"
        echo
        if [[ -n "$fp" ]]; then
            local lr="$start"; [[ -n "$end" && "$end" != "$start" ]] && lr="$start-$end"
            echo "### \`$fp\`:$lr — _${status}_ (thread $tid)"
            # Code context from the local bundle file (right side = current file).
            local local_file="$BUNDLE_DIR/${fp#/}"
            if [[ "$side" != "left" && -f "$local_file" && -n "$start" ]]; then
                local from=$(( start - CONTEXT_LINES )); (( from < 1 )) && from=1
                local to=$(( ${end:-$start} + CONTEXT_LINES ))
                echo
                echo "\`\`\`sql"
                awk -v a="$from" -v b="$to" -v s="$start" -v e="${end:-$start}" \
                    'NR>=a && NR<=b { printf "%s%4d | %s\n", (NR>=s && NR<=e ? ">" : " "), NR, $0 }' \
                    "$local_file"
                echo "\`\`\`"
            fi
        else
            echo "### PR-level comment — _${status}_ (thread $tid)"
        fi
        echo
        printf '%s' "$t" | jq -r '.comments[] | "- **\(.author)** _(\(.date))_:\n\n\(.content | gsub("\n";"\n  "))\n"'
    done
}

render | tee "$OUT_FILE"

# --- Advance watermark (normal runs only; ALL=1 must not move it).
if ! $ALL_BOOL && [[ -n "$NEW_WM" ]]; then
    printf '{\n  "repo": "%s",\n  "pr_id": %s,\n  "last_seen": "%s"\n}\n' \
        "$ADO_REPO" "$PR_ID_SEL" "$NEW_WM" > "$STATE_FILE"
fi

echo >&2
echo "==> Wrote digest: $OUT_FILE" >&2
$ALL_BOOL || echo "==> Watermark ($STATE_FILE): ${NEW_WM:-unchanged}" >&2
