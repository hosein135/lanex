#!/usr/bin/env python3
# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
"""The one CI verdict: every job ci.yml runs, its result, and what it protects.

ci.yml's last job ("CI result") passes the workflow's `needs` context here as
JSON. This writes one table to the Actions Summary tab and exits 1 unless every
job succeeded, so branch protection only has to require this single check and
a new job can never be forgotten in the protection rules.

Usage:  NEEDS='${{ toJSON(needs) }}' python scripts/ci/ci_result.py
Stdlib only.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Tuple

# What each job protects, in the order the table shows them. A job missing
# here still counts toward the verdict; it just gets no explanation.
JOBS: Dict[str, str] = {
    "lint": "Workflows (actionlint) and their security (zizmor), Python syntax and undefined names (ruff), "
            "shell scripts (shellcheck, LF endings), every JS module parses, no emoji in the UI.",
    "test": "The pytest suite on Python 3.10-3.13. 3.11+ use the exact package versions "
            "users get (windows/setup/constraints.txt); 3.10 uses the newest that fit, "
            "which is install.sh's own fallback there.",
    "frontend": "Runs the display functions against golden fixtures: a wrong number on "
                "screen fails here, not in a user's browser.",
    "package": "The wheel carries every frontend asset and template, installs into a clean "
               "venv and reports the version in pyproject.toml.",
    "gtkwave-handoff": "A real simulation opened in real GTKWave shows exactly the traces and "
                       "values the simulator wrote.",
    "lifecycle": "install.sh on Linux and macOS: install, start, doctor, then the one-command "
                 "uninstall leaves nothing of LanEx behind.",
    "rtl2gds": "A full RTL-to-GDS run of the SPM example on sky130 inside the LibreLane image.",
}

_MARK = {"success": "pass", "failure": "FAIL", "cancelled": "cancelled", "skipped": "skipped"}


def verdict(needs: Dict[str, dict]) -> Tuple[bool, List[str]]:
    """(all green?, summary lines) for a GitHub `needs` context."""
    order = [j for j in JOBS if j in needs] + sorted(j for j in needs if j not in JOBS)
    bad = [j for j in order if (needs[j] or {}).get("result") != "success"]
    lines = [
        "## CI result: " + ("all green" if not bad else f"{len(bad)} job(s) not green: "
                            + ", ".join(f"`{j}`" for j in bad)),
        "",
        "| Job | Result | What it protects |",
        "|---|---|---|",
    ]
    for job in order:
        result = (needs[job] or {}).get("result") or "unknown"
        lines.append(f"| `{job}` | {_MARK.get(result, result)} | {JOBS.get(job, '')} |")
    lines.append("")
    if bad:
        lines += ["Open the red job above for its own summary and log; "
                  "each one names the failing step.", ""]
    return not bad, lines


def main() -> int:
    raw = os.environ.get("NEEDS", "")
    try:
        needs = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        print("NEEDS is not JSON; pass ${{ toJSON(needs) }}", file=sys.stderr)
        return 2
    if not needs:
        print("NEEDS is empty: this job must list the jobs it judges", file=sys.stderr)
        return 2
    ok, lines = verdict(needs)
    text = "\n".join(lines) + "\n"
    dest = os.environ.get("GITHUB_STEP_SUMMARY")
    if dest:
        with open(dest, "a", encoding="utf-8") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
