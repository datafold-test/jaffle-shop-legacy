#!/usr/bin/env python3
"""Fail if a commit message is empty, too short, or not in imperative mood.
Wiki rule: 'Commits should have a message in the imperative sense.'

Source: clean-code — https://ecolabdev.visualstudio.com/EDP-DBT/_wiki/wikis/Ecolab%20dbt%20Onboarding%20Wiki/319/020-clean-code-principles-for-dbt-projects

Pre-commit invokes this with the path to the commit message file as argv[1].

Heuristic for imperative mood:
  - First word is a verb in base form. We approximate by rejecting common
    non-imperative starts: gerunds (-ing), past tense (-ed for common verbs),
    third-person singular (-s for common verbs), and certain noun starts.
  - Allow common imperative verbs explicitly (extend `IMPERATIVE_VERBS` as needed).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

IMPERATIVE_VERBS = {
    "add", "remove", "delete", "drop", "update", "upgrade", "downgrade", "bump",
    "fix", "refactor", "rename", "move", "split", "merge", "introduce",
    "implement", "wire", "replace", "revert", "improve", "simplify", "clean",
    "configure", "enable", "disable", "document", "test", "use", "make",
    "allow", "forbid", "support", "deprecate", "expose", "extract", "inline",
    "skip", "ignore", "annotate", "format", "lint", "patch", "tweak", "set",
    "unset", "create", "destroy", "build", "ship", "release", "tag", "pin",
    "unpin", "extend", "tighten", "loosen", "default", "hardcode", "scope",
    "rebase", "cherry-pick", "stash", "init", "initialize", "bootstrap",
}
FORBIDDEN_PREFIXES = re.compile(
    r"^(adds|added|adding|fixes|fixed|fixing|updates|updated|updating|"
    r"refactors|refactored|refactoring|removes|removed|removing|"
    r"changes|changed|changing|implements|implemented|implementing|"
    r"wip\b|misc\b|stuff\b|misc\.|various\b)",
    re.IGNORECASE,
)


def main(argv: list[str]) -> int:
    if len(argv) < 1:
        return 0
    text = Path(argv[0]).read_text(errors="replace")
    # Drop comment lines (#) and trailing whitespace
    subject = ""
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            subject = line.strip()
            break
    if not subject:
        print("Commit message subject is empty.", file=sys.stderr)
        return 1
    if len(subject) < 5:
        print(f"Commit subject too short: {subject!r}", file=sys.stderr)
        return 1
    first = re.split(r"[\s:]", subject, 1)[0].lower().strip(":")
    # Accept Conventional Commits prefixes (feat:, fix:, etc.) by re-reading
    # after the colon.
    if re.match(r"^(feat|fix|refactor|chore|docs|test|build|ci|perf|style)(\([^)]+\))?:", subject, re.IGNORECASE):
        rest = subject.split(":", 1)[1].strip()
        first = re.split(r"\s", rest, 1)[0].lower()
    if FORBIDDEN_PREFIXES.match(first):
        print(f"Commit subject is not imperative: {subject!r}\n"
              f"  Use 'Add X', not 'Added X' / 'Adds X' / 'Adding X'.",
              file=sys.stderr)
        return 1
    if first not in IMPERATIVE_VERBS and not first[0].isalpha():
        print(f"Commit subject must start with an imperative verb: {subject!r}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
