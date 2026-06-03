#!/usr/bin/env bash
# Mirror old/<LEGACY>/ from a folder in the ADO tool__get_dml_code repo.
# Picks the newest folder matching the prefix mapped from LEGACY.
#
# The remote folder name usually encodes a timestamp suffix:
# <prefix>_<hash>_<YYYYMMDD>_<HHMMSS>. Sort uses the trailing date/time fields
# so a same-day re-extract with a different hash still resolves to the latest
# run. A fixed folder name with no suffix (e.g. "v2") is also supported.
#
# Reuses ADO_PAT_FILE (the same PAT used by `make dbt-deps` and `ado-check`).
set -uo pipefail

LEGACY="${1:-phase1}"

case "$LEGACY" in
    phase1) PREFIX="phase1_inscope" ;;
    # v2 is a fixed folder name (no timestamp suffix) — the matcher below
    # handles an exact-name match in addition to the timestamped prefix form.
    v2)     PREFIX="v2" ;;
    *)
        echo "FAIL: no mapping for LEGACY=$LEGACY. Add a case in scripts/refresh_legacy_code.sh." >&2
        exit 1
        ;;
esac

REPO_URL="https://ecolabdev.visualstudio.com/EDP-DBT/_git/tool__get_dml_code"
REPO_HOST="ecolabdev.visualstudio.com/EDP-DBT/_git/tool__get_dml_code"
DEST="old/$LEGACY"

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

if [[ ! -d "$(dirname "$DEST")" ]]; then
    echo "FAIL: $(dirname "$DEST") does not exist (run from repo root)." >&2
    exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

AUTH_URL="https://pat:${PAT}@${REPO_HOST}"

echo "Cloning $REPO_URL (sparse, blob-filtered)…"
if ! GIT_TERMINAL_PROMPT=0 git clone \
        --filter=blob:none --depth=1 --sparse --no-checkout \
        --branch main \
        "$AUTH_URL" "$TMP/repo" >/dev/null 2>&1; then
    echo "FAIL: git clone of $REPO_URL failed. Check PAT scopes (Code:Read on EDP-DBT)." >&2
    exit 1
fi

cd "$TMP/repo"

# Find the folder for this prefix. Two shapes are supported:
#   - timestamped: <prefix>_<hash>_<YYYYMMDD>_<HHMMSS> — sort key is the
#     trailing _<YYYYMMDD>_<HHMMSS> (last two underscore-separated fields),
#     so date/time wins over any hash variation.
#   - exact: a folder named exactly <prefix> (e.g. "v2", no suffix) — given
#     the lowest sort key so any timestamped sibling, if one ever appears,
#     takes precedence; on its own it still resolves.
NEWEST="$(git ls-tree -d --name-only HEAD \
            | awk -v p="$PREFIX" '
                $0 == p { print "00000000_000000", $0; next }
                $0 ~ "^"p"_" {
                    n = split($0, a, "_")
                    if (n >= 2) print a[n-1]"_"a[n], $0
                }' \
            | sort \
            | tail -n1 \
            | awk '{print $2}')"

if [[ -z "$NEWEST" ]]; then
    echo "FAIL: no folder matching ${PREFIX} or ${PREFIX}_* found in $REPO_URL on main." >&2
    exit 1
fi

echo "Newest match: $NEWEST"

git sparse-checkout set "$NEWEST" >/dev/null
git checkout -q main

SHA="$(git rev-parse HEAD)"
cd - >/dev/null

if [[ ! -d "$TMP/repo/$NEWEST" ]]; then
    echo "FAIL: sparse-checkout produced no files for $NEWEST." >&2
    exit 1
fi

mkdir -p "$DEST"
echo "Mirroring $NEWEST/ → $DEST/ (rsync --delete)…"
# --exclude=.source so the provenance file we write isn't deleted on re-run
# before we rewrite it (cosmetic — we write it right after either way).
rsync -a --delete --exclude=.source "$TMP/repo/$NEWEST/" "$DEST/"

cat > "$DEST/.source" <<EOF
# Provenance for $DEST — written by scripts/refresh_legacy_code.sh.
# Do not edit by hand; rerun \`make refresh-legacy-code LEGACY=$LEGACY\` to refresh.
remote_repo: $REPO_URL
remote_branch: main
remote_folder: $NEWEST
remote_commit: $SHA
fetched_at: $(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF

echo "OK: $DEST mirrored from $NEWEST @ ${SHA:0:12}"
