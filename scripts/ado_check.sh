#!/usr/bin/env bash
# Verify that the ADO PAT setup works end-to-end, in isolation from `dbt deps`.
#
# Checks, in order:
#   1. $ADO_PAT_FILE is set (typically via .env)
#   2. $ADO_PAT_FILE points at a readable, non-empty file
#   3. `git ls-remote` against the EDP-DBT/edp_utils repo with that PAT
#      succeeds (i.e. the PAT has at least Code:Read on that project)
#
# Exits 0 with a one-line OK message, or non-zero with the specific reason.
set -uo pipefail

REPO_URL="https://ecolabdev.visualstudio.com/EDP-DBT/_git/edp_utils"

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

# Disable any interactive credential prompt so a bad PAT fails fast.
if ! GIT_TERMINAL_PROMPT=0 \
     git ls-remote "https://pat:${PAT}@ecolabdev.visualstudio.com/EDP-DBT/_git/edp_utils" HEAD \
     >/dev/null 2>&1; then
    echo "FAIL: git ls-remote $REPO_URL failed with the PAT from $ADO_PAT_FILE." >&2
    echo "      Likely causes: PAT expired, wrong scopes (need Code:Read), or no project access." >&2
    exit 1
fi

echo "OK: ADO PAT from $ADO_PAT_FILE can read $REPO_URL"
