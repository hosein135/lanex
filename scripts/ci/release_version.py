#!/usr/bin/env python3
# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
"""A release tag must name the version the app itself reports.

windows-installer.yml runs this on every v* tag, before anything is built. The
v2.0.0-dev.1 tag shipped a wheel that said 1.0.0, so the release page and the
app's own About disagreed. Versions compare after PEP 440 normalisation, so
the tag v2.0.0-dev.1 matches pyproject's 2.0.0.dev1 (and 2.0.0-dev.1).

Usage:  release_version.py --tag v2.0.0 --wheel dist/lanex-2.0.0-py3-none-any.whl
        release_version.py --tag v2.0.0                 (reads pyproject.toml)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from packaging.version import InvalidVersion, Version

_ROOT = Path(__file__).resolve().parents[2]


def app_version(wheel: str | None) -> str:
    if wheel:
        # lanex-<version>-<python>-<abi>-<platform>.whl (wheel names escape "-").
        return Path(wheel).name.split("-")[1]
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import re
        text = (_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        m = re.search(r'^version\s*=\s*"([^"]+)"', text, flags=re.M)
        if not m:
            raise SystemExit("pyproject.toml has no [project] version")
        return m.group(1)
    with open(_ROOT / "pyproject.toml", "rb") as fh:
        return tomllib.load(fh)["project"]["version"]


def check(tag: str, app: str) -> str | None:
    """None when the tag names `app`, else the error to show."""
    bare = tag[1:] if tag.startswith("v") else tag
    try:
        same = Version(bare) == Version(app)
    except InvalidVersion as exc:
        return f"not a version: {exc}"
    if same:
        return None
    return (f"tag {tag} but the app reports {app}. Set [project] version in "
            f"pyproject.toml to {bare}, commit, then tag that commit.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", required=True)
    ap.add_argument("--wheel")
    args = ap.parse_args(argv)
    app = app_version(args.wheel)
    err = check(args.tag, app)
    if err:
        print(f"::error::{err}")
        return 1
    print(f"{args.tag} matches the app version {app}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
