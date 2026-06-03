#!/usr/bin/env bash
# Thunderbolt quality gate: run dma-ecolab-dbt's full CI *lint* suite for one bundle.
#
# Mirrors what CI runs (.github/workflows/pre-commit.yaml + check_dbt_project_evaluator.yml)
# — the pre-commit hook suite (sqlfluff lint, yamllint, the project's ~34 python check_*.py
# hooks) plus `dbt parse` — but LINT-ONLY and NON-MUTATING:
#
#   * The 4 auto-fixers (trailing-whitespace, end-of-file-fixer, sqlfluff-fix, format-yaml)
#     are SKIP'd, so nothing rewrites files. A quality gate must not mutate the working
#     tree (Thunderbolt's pre-flight path treats any mutation as a failure).
#   * Everything runs in a THROWAWAY COPY of the bundle, so the rw repo is never touched
#     and pre-commit gets a clean git toplevel scoped to the bundle (it needs the bundle to
#     BE the git root for --all-files and for the `language: system` hooks' cwd; doing that
#     in-place would leave a nested .git in the rw repo).
#   * Full output goes to stdout; a compact, structured GATE SUMMARY (which checks failed +
#     truncated detail) goes to stderr. The executor caps stdout/stderr as separate 16KB
#     tails, so the small summary survives intact even when a chatty run clips stdout —
#     the agent always sees *what* failed (see the summary block at the bottom).
#
# This does NOT reuse `make check`: that target hardcodes DBT_PROFILES_DIR=<bundle>, sources
# a local .env for Snowflake creds, and assumes a per-bundle .venv — all of which conflict
# with Thunderbolt, which injects its own rendered profiles.yml via DBT_PROFILES_DIR and
# provides the toolchain through a managed venv on PATH (python_env_packages).
#
# Runs from the bundle dir (the gate's working_directory, e.g. new/<bundle>).
set -uo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bundle_dir="$(pwd)"
bundle_name="$(basename "$bundle_dir")"

if [[ ! -f dbt_project.yml ]]; then
  echo "[quality_gate] no dbt_project.yml in $bundle_dir — point working_directory at the bundle root." >&2
  exit 2
fi

# Throwaway mirror: <tmp>/new/<bundle> + <tmp>/private_deps so the bundle's
# `local: ../../private_deps/edp_utils` package path still resolves from the copy.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/new"
cp -a "$bundle_dir" "$tmp/new/$bundle_name"
if [[ -d "$repo_root/private_deps" ]]; then
  cp -a "$repo_root/private_deps" "$tmp/private_deps"
fi
copy="$tmp/new/$bundle_name"
# Drop build artifacts copied from the live bundle: stale dbt_packages would shadow
# the fresh `dbt deps` (esp. the local edp_utils), and target/logs/.git just add noise
# to the git-init + `git add -A` below.
rm -rf "$copy/dbt_packages" "$copy/target" "$copy/logs" "$copy/.git"

# check-sync: stamp the canonical configs + check scripts into the copy so the gate runs
# the current suite (not whatever happens to be committed in the bundle).
for f in .sqlfluff .yamllint.yml .pre-commit-config.yaml scripts; do
  src="$repo_root/dbt_code_requirements/$f"
  [[ -e "$src" ]] && cp -a "$src" "$copy/"
done

# Strip symlinks from the copy before staging. `cp -a` preserves them verbatim, so a bundle
# that ships a symlink (e.g. a model file pointing at $DBT_PROFILES_DIR/profiles.yml or $HOME)
# could otherwise be followed by a report-only hook and leak file contents into the gate output.
# dbt bundles never legitimately contain symlinks, so deleting them is safe.
find "$copy" -type l -delete

cd "$copy"
# pre-commit needs a git repo; the copy is the toplevel so --all-files + the python hooks'
# cwd scope to the bundle. No identity needed (we never commit).
git init -q
git add -A

# Point dbt at the copy (Thunderbolt set DBT_PROJECT_DIR to the rw bundle) but keep its
# injected DBT_PROFILES_DIR — the rendered Ecolab Snowflake profile the dbt templater + parse
# authenticate with. edp_utils is a `local:` package, so plain `dbt deps` needs no ADO PAT.
export DBT_PROJECT_DIR="$copy"

# Full step output streams to stdout; a compact, structured summary is written to stderr at
# the very end. The gate executor (datafold/thunderbolt/quality_gates.py) caps stdout and
# stderr as SEPARATE 16KB tails before handing them to the agent, so a chatty pre-commit run
# (~34 hooks) can blow past the stdout cap and scroll an early hook's failure off the top.
# The summary on stderr — which hooks failed + a truncated detail — has its own budget and is
# tiny, so the agent is guaranteed to see *what* failed even when stdout is clipped.
pc_log="$tmp/precommit.log"
deps_status="ok"; lint_status="skipped"; parse_status="skipped"
rc=0

if ! dbt deps 2>&1; then
  deps_status="FAILED"
  rc=1
else
  # Run every hook EXCEPT the 4 fixers — leaves the report-only checks (sqlfluff lint, yamllint,
  # the project check_*.py hooks). pre-commit bootstraps each hook's own env from the config's
  # additional_dependencies. tee: the agent sees full output on stdout, we parse failures from
  # the log. --color never so the status words stay greppable (no ANSI in the pipe). $? after a
  # pipeline reflects tee, so read pre-commit's real code from PIPESTATUS[0].
  SKIP="trailing-whitespace,end-of-file-fixer,sqlfluff-fix,format-yaml" \
    pre-commit run --all-files --color never 2>&1 | tee "$pc_log"
  if [[ "${PIPESTATUS[0]}" -eq 0 ]]; then lint_status="ok"; else lint_status="FAILED"; rc=1; fi

  # check-dpe-static: dbt parse validates the manifest compiles (no warehouse writes).
  if dbt parse --project-dir "$copy" 2>&1; then parse_status="ok"; else parse_status="FAILED"; rc=1; fi
fi

{
  echo "============================================================"
  echo "GATE SUMMARY: ci_checks  (bundle: $bundle_name)"
  echo "============================================================"
  echo "dbt deps : $deps_status"
  echo "lint     : $lint_status   (pre-commit: sqlfluff-lint, yamllint, project check_*.py)"
  echo "dbt parse: $parse_status"
  if [[ "$lint_status" == "FAILED" ]]; then
    echo
    echo "Failed hooks (re-run one with: pre-commit run <hook-id> --all-files):"
    grep -oE '^- hook id: .+' "$pc_log" | sed -E 's/^- hook id: /  - /' | sort -u
    echo
    echo "Failure detail (per hook, first 15 lines):"
    # Anchor on pre-commit's dot-padded status line (`<hook name>....Passed/Failed/Skipped`),
    # not a bare trailing word — otherwise a hook's own output line ending in "Failed"/"Skipped"
    # would be mistaken for a status line and truncate or misattribute the detail.
    awk '
      /\.\.\.+(Passed|Failed|Skipped)$/ { cap = /Failed$/; if (cap) { print "  " $0; n = 0 } ; next }
      cap { if (n++ < 15) print "    " $0 }
    ' "$pc_log"
  fi
  echo
  [[ "$rc" -eq 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
} >&2

exit "$rc"
