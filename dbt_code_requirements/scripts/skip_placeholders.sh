#!/usr/bin/env bash
# Wrapper that drops files containing `TODO(translation):` from the list pre-commit
# passes to the wrapped tool. Used only for `sqlfluff-lint` — placeholder bodies
# scaffolded with the standard `TODO(translation):` marker aren't valid final-state
# SQL and shouldn't gate the PR. The translation goal replaces them with real SQL,
# at which point sqlfluff-lint runs normally.
#
# Project-owned Python hooks handle their own placeholder skip in-code (e.g.
# check_staging_model_refs.py); this wrapper exists only for third-party tools
# that can't be modified.
#
# Usage (from .pre-commit-config.yaml):
#   entry: dbt_code_requirements/scripts/skip_placeholders.sh sqlfluff lint
set -euo pipefail

# pre-commit appends file paths at the tail; flags/args come first.
args=()
files=()
for arg in "$@"; do
  if [[ -f "$arg" ]]; then files+=("$arg"); else args+=("$arg"); fi
done

real_files=()
for f in "${files[@]}"; do
  grep -qF 'TODO(translation):' "$f" 2>/dev/null || real_files+=("$f")
done

[[ ${#real_files[@]} -eq 0 ]] && exit 0
exec "${args[@]}" "${real_files[@]}"
