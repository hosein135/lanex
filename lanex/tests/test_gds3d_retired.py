# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
"""GDS3D is no longer part of LanEx (2026-12-01).

Its upstream stopped in Aug 2024, its macOS build is Intel-only and it broke
on a tester's Mac; the Layout tab's own 3D view replaces it. These lock that:

* nothing the user sees or runs offers, installs, checks or launches GDS3D
  (a grep over the shipped UI and installers);
* what an older install left behind is read quietly: ``lanex --install-tool
  gds3d`` says one plain line and succeeds;
* ``lanex --uninstall`` still removes the ``gds3d`` command an older LanEx
  made, in each of the three forms it made it, and nothing else of that name.

The layer-stack files the 3D view reads (``lanex/data/gds3d``, in GDS3D's
process-file format) stay, and are not scanned here.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

_ROOTS = ("lanex/server/static", "scripts/install.sh", "windows/installer",
          "windows/setup", "windows/provision")


def _shipped():
    """Every shipped file a user sees or an installer runs: the tracked ones in
    a git checkout (a release build leaves ignored outputs such as
    windows/setup/build-manifest.json next to the sources), else all of them."""
    import subprocess

    try:
        out = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "--", *_ROOTS],
                             capture_output=True, timeout=30)
        if out.returncode == 0 and out.stdout:
            return sorted(REPO / p for p in out.stdout.decode("utf-8").split("\0") if p)
    except Exception:
        pass
    files = []
    for root in _ROOTS:
        r = REPO / root
        files += [r] if r.is_file() else sorted(r.rglob("*"))
    return files
_TEXT = {".js", ".mjs", ".html", ".css", ".sh", ".iss", ".ps1", ".json", ".txt", ".md"}

# A line may still name gds3d only to (a) name the 3D view's stack-file kind
# ("gds3d:<file>", the bundled stack files' format) or (b) skip a value an
# older install saved.
_ALLOWED = re.compile(r'gds3d:|startsWith\("gds3d"\)|!= "gds3d"|no longer|retired', re.I)


def _hits():
    for path in _shipped():
        if not path.is_file() or path.suffix.lower() not in _TEXT:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if "gds3d" in line.lower():
                yield path.relative_to(REPO).as_posix(), n, line.strip()


def test_no_shipped_ui_or_installer_offers_gds3d():
    bad = [h for h in _hits() if not _ALLOWED.search(h[2])]
    assert bad == [], "GDS3D is offered again:\n" + "\n".join(f"{f}:{n}: {t}" for f, n, t in bad)


def test_the_scan_sees_the_files_it_guards():
    names = {p.name for p in _shipped() if p.is_file()}
    assert {"tools.js", "layout.js", "install.sh", "lanex.iss", "setup.ps1", "provision.sh"} <= names


def test_no_install_button_pin_or_wizard_box_for_gds3d():
    static = REPO / "lanex" / "server" / "static"
    js = "\n".join(p.read_text(encoding="utf-8") for p in static.rglob("*.js"))
    assert 'installTool("gds3d")' not in js and "btn-install-gds3d" not in js
    assert 'key: "gds3d"' not in js
    iss = (REPO / "windows" / "installer" / "lanex.iss").read_text(encoding="utf-8")
    assert "IdxGds3d" not in iss and "GDS3D" not in iss
    ps = (REPO / "windows" / "setup" / "setup.ps1").read_text(encoding="utf-8")
    assert "Gds3dCommit" not in ps and "trilomix" not in ps


def test_install_tool_gds3d_from_an_old_script_says_one_line_and_succeeds(capsys):
    from lanex import cli

    assert cli._install_tool_cli("gds3d") == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1
    assert "no longer part of LanEx" in out[0] and "Layout tab" in out[0]


# --------------------------------------------- uninstall: the old gds3d command
@pytest.fixture
def old_install(tmp_path, monkeypatch):
    from lanex.controller import uninstall

    home = tmp_path / "home"
    lx = home / ".lanex"
    (home / ".local" / "bin").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return home, lx, home / ".local" / "bin" / "gds3d", uninstall


def test_uninstall_recognises_the_macos_wrapper_script(old_install):
    home, lx, cmd, uninstall = old_install
    app = lx / "tools" / "GDS3D" / "mac" / "GDS3D.app" / "Contents" / "MacOS" / "GDS3D"
    app.parent.mkdir(parents=True)
    app.write_bytes(b"\xcf\xfa\xed\xfe")
    # Exactly what the old macOS install wrote (printf + shlex.quote).
    cmd.write_text('#!/bin/sh\nexec %s "$@"\n' % shlex.quote(str(app)), encoding="utf-8")
    assert uninstall._gds3d_link([lx]) == cmd


def test_uninstall_recognises_the_linux_copy_of_its_own_build(old_install):
    home, lx, cmd, uninstall = old_install
    built = lx / "tools" / "GDS3D" / "linux" / "GDS3D"
    built.parent.mkdir(parents=True)
    built.write_bytes(b"\x7fELF lanex-built")
    cmd.write_bytes(built.read_bytes())
    assert uninstall._gds3d_link([lx]) == cmd


@pytest.mark.parametrize("content", [
    '#!/bin/sh\nexec /opt/gds3d/GDS3D "$@"\n',                       # someone else's app
    '#!/bin/sh\nset -e\nexec /x "$@"\n',                             # not the two-line wrapper
    "\x7fELF someone else's build",                                  # a different binary
])
def test_uninstall_leaves_a_gds3d_it_did_not_make(old_install, content):
    home, lx, cmd, uninstall = old_install
    built = lx / "tools" / "GDS3D" / "linux" / "GDS3D"
    built.parent.mkdir(parents=True)
    built.write_bytes(b"\x7fELF lanex-built")
    cmd.write_bytes(content.encode("utf-8"))
    assert uninstall._gds3d_link([lx]) is None


def test_uninstall_without_any_gds3d_lists_nothing_for_it(old_install):
    home, lx, cmd, uninstall = old_install
    assert uninstall._gds3d_link([lx]) is None
