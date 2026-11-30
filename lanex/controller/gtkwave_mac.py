# Copyright 2026 LanEx Contributors
# Licensed under the Apache License, Version 2.0
"""Which GTKWave is usable, and how LanEx gets one on macOS.

Homebrew no longer ships GTKWave in any form. The old CASK (``gtkwave.app``)
was disabled and then deleted, and homebrew-core has no formula: its
``tap_migrations.json`` still points ``gtkwave`` at homebrew/cask, so
``brew install gtkwave`` answers "migrated to homebrew/cask" and
``brew install --cask gtkwave`` answers "No Cask with this name exists". Any
``brew`` command for GTKWave is a dead end.

Upstream GTKWave (github.com/gtkwave/gtkwave) is active and its own CI builds
and tests it on macOS with Homebrew's GTK libraries. So on a Mac LanEx builds
it the same way, from one pinned upstream commit, into its own folder
(``$LANEX_HOME/tools/gtkwave``). Nothing is linked into ``/usr/local/bin`` and
the user's old ``gtkwave.app`` is never touched.

The old cask also left a ``gtkwave`` launcher on PATH: a Perl script that needs
``Switch.pm``, which modern macOS no longer ships, so it dies with a Perl
``@INC`` error. A PATH lookup finds that launcher and calls GTKWave installed.
Here only a working binary counts, in this order:

* LanEx's own build (``$LANEX_HOME/tools/gtkwave/bin/gtkwave``);
* a Homebrew ``opt/gtkwave`` binary, for a Mac that still has one from a tap;
* otherwise the PATH hit, unless it is the legacy Perl launcher.

Off macOS this is the ordinary user-bin lookup.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# The source LanEx builds. A commit, not a branch: git checks the content
# against it, so this is a pinned, verified download. Bump it only to a commit
# whose upstream CI run passed its "Build (macos-arm64)" job.
GTKWAVE_REPO = "https://github.com/gtkwave/gtkwave.git"
GTKWAVE_COMMIT = "e40ba7937336824f12f7db870ea36f6f090dd90d"  # 2026-11-03, CI run 41671161593 green

# What upstream's macOS CI installs before ``meson setup`` (plus ninja and
# pkgconf, which that runner image already has).
BREW_DEPS = (
    "meson", "ninja", "pkgconf",
    "gtk+3", "gtk4", "gtk-mac-integration", "json-glib",
    "gobject-introspection", "shared-mime-info", "desktop-file-utils", "librsvg",
)

# Build options: no introspection data, tests, Judy arrays or MIME database
# update, none of which the viewer needs. Upstream's own .app build turns
# introspection off the same way.
MESON_OPTIONS = (
    "--buildtype=release",
    "-Dintrospection=false",
    "-Dtests=false",
    "-Djudy=disabled",
    "-Dupdate_mime_database=false",
)

INSTALL_HINT = ("LanEx builds it for you: click Install on GTKWave in the Tools tab "
                "(about 5 to 10 minutes the first time).")

BROKEN_MESSAGE = (
    "The GTKWave on this Mac is the old GTKWave app, which no longer runs on "
    "this version of macOS (it needs a Perl module macOS removed), and Homebrew "
    "no longer offers GTKWave. " + INSTALL_HINT + " Your old app is not touched."
)

NOT_INSTALLED_MESSAGE = "GTKWave is not installed. "

_BREW_PREFIXES = ("/opt/homebrew", "/usr/local")

# Exit codes of the build script, one per step, so a failure names the step.
_STEP_EXIT = {
    10: "Installing GTKWave's libraries with Homebrew failed",
    11: "Downloading the GTKWave source from GitHub failed",
    12: "The downloaded GTKWave source did not match the pinned commit, so it was not used",
    13: "Configuring the GTKWave build failed",
    14: "Compiling GTKWave failed",
    15: "Installing the built GTKWave failed",
    16: "The built GTKWave did not start",
}


def install_dir() -> Path:
    """Where LanEx's own GTKWave build lives."""
    from . import platform_env

    return platform_env.home() / "tools" / "gtkwave"


def source_dir() -> Path:
    from . import platform_env

    return platform_env.home() / "tools" / "gtkwave-src"


def built_binary() -> Path:
    return install_dir() / "bin" / "gtkwave"


def _formula_candidates() -> List[str]:
    return [f"{p}/opt/gtkwave/bin/gtkwave" for p in _BREW_PREFIXES]


def _executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def is_legacy_launcher(path: Optional[str]) -> bool:
    """True for the legacy cask's Perl launcher (or anything inside gtkwave.app
    that resolves to it)."""
    if not path:
        return False
    try:
        real = os.path.realpath(path)
    except Exception:
        real = path
    in_app = "gtkwave.app/" in real.replace("\\", "/").lower()
    try:
        with open(real, "rb") as f:
            head = f.read(256)
    except Exception:
        # Unreadable: only the cask's bundle is presumed to be the old launcher.
        return in_app
    return head.startswith(b"#!") and b"perl" in head.split(b"\n", 1)[0]


def _path_hit() -> Optional[str]:
    from . import platform_env

    return platform_env.resolve_user_bin("gtkwave")


def resolve() -> Optional[str]:
    """Path of a usable gtkwave binary, or None."""
    if sys.platform != "darwin":
        return _path_hit()
    for cand in [str(built_binary()), *_formula_candidates()]:
        if _executable(cand) and not is_legacy_launcher(cand):
            return cand
    hit = _path_hit()
    if hit and not is_legacy_launcher(hit):
        return hit
    return None


def status() -> Dict[str, Any]:
    """``{ready, path, legacy, message}``; *legacy* is the broken launcher's
    path when one is shadowing PATH."""
    path = resolve()
    legacy = None
    if sys.platform == "darwin":
        hit = _path_hit()
        if hit and is_legacy_launcher(hit):
            legacy = hit
    msg = ""
    if not path:
        if legacy:
            msg = BROKEN_MESSAGE
        elif sys.platform == "darwin":
            msg = NOT_INSTALLED_MESSAGE + INSTALL_HINT
        else:
            msg = NOT_INSTALLED_MESSAGE + "Install it from the Tools tab."
    return {"ready": bool(path), "path": path, "legacy": legacy, "message": msg}


def build_script(brew: str, prefix: Path, src: Path) -> str:
    """The bash script that builds the pinned GTKWave into *prefix*.

    Every step that can fail exits with its own code (see ``_STEP_EXIT``). The
    source is fetched by commit and checked against it; a fetch is retried, and
    a half-downloaded or wrong tree is never built. The previous build stays in
    place until the new one has compiled."""
    q = shlex.quote
    deps = " ".join(q(d) for d in BREW_DEPS)
    opts = " ".join(q(o) for o in MESON_OPTIONS)
    new = prefix.parent / (prefix.name + ".new")
    return "\n".join([
        "set -u",
        f'eval "$({q(brew)} shellenv)"',
        # A Mac with no Command Line Tools has a git shim that pops a dialog.
        'command -v git >/dev/null 2>&1 || exit 11',
        'echo "Installing the libraries GTKWave needs with Homebrew (several minutes the first time)"',
        f"{q(brew)} install {deps} || exit 10",
        f"mkdir -p {q(str(src.parent))}",
        f"if [ ! -d {q(str(src))}/.git ]; then rm -rf {q(str(src))}; git init -q {q(str(src))} || exit 11; fi",
        f'echo "Downloading GTKWave {GTKWAVE_COMMIT[:12]} from GitHub"',
        "ok=0",
        "for i in 1 2 3; do",
        f"  if git -C {q(str(src))} fetch --depth 1 {q(GTKWAVE_REPO)} {q(GTKWAVE_COMMIT)}; then ok=1; break; fi",
        '  echo "Download failed, trying again ($i of 3)"; sleep $((i * 5))',
        "done",
        '[ "$ok" = 1 ] || exit 11',
        f"git -C {q(str(src))} checkout -q --force --detach FETCH_HEAD || exit 11",
        f'[ "$(git -C {q(str(src))} rev-parse HEAD)" = {q(GTKWAVE_COMMIT)} ] || exit 12',
        f"git -C {q(str(src))} clean -q -fdx || exit 11",
        f"cd {q(str(src))} || exit 11",
        'echo "Building GTKWave"',
        f"rm -rf {q(str(new))}",
        # The prefix is final (it is baked into the binary's library path);
        # the install goes through a staging copy so a failed build leaves the
        # previous GTKWave working.
        f"meson setup build --prefix={q(str(prefix))} {opts} || exit 13",
        "meson compile -C build || exit 14",
        f"DESTDIR={q(str(new))} meson install -C build || exit 15",
        f"staged={q(str(new))}{q(str(prefix))}",
        '[ -x "$staged/bin/gtkwave" ] || exit 15',
        f"rm -rf {q(str(prefix))} && mkdir -p {q(str(prefix.parent))} "
        f'&& mv "$staged" {q(str(prefix))} || exit 15',
        f"rm -rf {q(str(new))}",
        f"{q(str(prefix / 'bin' / 'gtkwave'))} --version || exit 16",
        f"printf '%s\\n' {q(GTKWAVE_COMMIT)} > {q(str(prefix / 'lanex-commit.txt'))}",
        f'echo "GTKWave installed to {prefix}"',
    ])


def failure_reason(rc: Optional[int], log_hint: str = "") -> str:
    """One plain sentence for a failed build, with the next step."""
    what = _STEP_EXIT.get(rc or 0, "Building GTKWave failed")
    nxt = {
        10: " Check the connection and that Homebrew works (brew doctor), then click Install again.",
        11: " Check the connection and click Install again; a partial download is never used.",
        12: " Click Install again; if it keeps happening, report it.",
    }.get(rc or 0, " Click Install again; if it fails the same way, send the install log.")
    return what + "." + nxt + (f" {log_hint}" if log_hint else "")


def command_line_tools_present() -> bool:
    """Apple's Command Line Tools (compiler and git) are installed."""
    import subprocess

    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True,
                              timeout=10).returncode == 0
    except Exception:
        return False


def remove_build() -> List[str]:
    """Delete LanEx's own GTKWave build and source (never Homebrew's libraries,
    which other programs may use, and never the user's old app). Returns the
    paths removed."""
    import shutil

    removed = []
    for d in (install_dir(), source_dir(), install_dir().parent / "gtkwave.new"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
            removed.append(str(d))
    return removed
