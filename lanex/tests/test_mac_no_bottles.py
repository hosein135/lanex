# Copyright 2026 LanEx Contributors
# Licensed under the Apache License, Version 2.0
"""Homebrew builds no bottles for Intel Macs (Homebrew 7.0, September 2026), nor
for Apple Silicon before macOS 15. LanEx must never ask it for a formula it would
refuse or compile for hours (see lanex/controller/macbrew.py):

* the bottle check itself (tags, prefixes, the brew info query, the fallback);
* the Tools tab: no Install that cannot work, the plain reason instead;
* the installer strategies, podman, the guidance;
* the profile finalizer: a Mac's native tools never block the image and PDKs;
* scripts/install.sh: no brew python/pipx, LanEx's own pinned CPython instead,
  and optional checks are notes, not a failed install.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from lanex.controller import installer, macbrew, provisioning, tools

REPO = Path(__file__).resolve().parents[2]
INSTALL = REPO / "scripts" / "install.sh"

# formulae.brew.sh bottle tags, 2026-12-01 (yosys, verilator, icarus-verilog,
# graphviz, podman, python@3.12, pipx all had exactly these).
TODAY = ["arm64_golden_gate", "arm64_linux", "arm64_sequoia", "arm64_tahoe", "x86_64_linux"]
ARM_BREW = "/opt/homebrew/bin/brew"
INTEL_BREW = "/usr/local/bin/brew"


@pytest.fixture(autouse=True)
def _fresh_cache():
    macbrew.clear_cache()
    yield
    macbrew.clear_cache()


def _fake_bottles(monkeypatch, table, calls=None):
    def query(brew, formulae):
        if calls is not None:
            calls.append((brew, tuple(formulae)))
        return table
    monkeypatch.setattr(macbrew, "_query_bottles", query)


# ------------------------------------------------------------ bottle tags --
@pytest.mark.parametrize("tag,arch,macos,ok", [
    ("arm64_sequoia", "arm64", (15, 1), True),
    ("arm64_sequoia", "arm64", (26, 0), True),       # an older macOS's bottle pours on newer
    ("arm64_sequoia", "arm64", (14, 7), False),      # never a newer macOS's bottle
    ("arm64_tahoe", "arm64", (15, 6), False),
    ("arm64_sequoia", "x86_64", (15, 1), False),     # Intel brew never pours arm64 bottles
    ("sequoia", "x86_64", (15, 1), True),            # (an Intel bottle, if one existed)
    ("sequoia", "arm64", (15, 1), False),
    ("x86_64_linux", "x86_64", (15, 1), False),
    ("arm64_linux", "arm64", (15, 1), False),
    ("all", "x86_64", (10, 15), True),
    ("arm64_someday", "arm64", (26, 0), False),      # unknown codename = newer than we know
    ("arm64_someday", "arm64", (99,), True),
])
def test_tag_pourable(tag, arch, macos, ok):
    assert macbrew.tag_pourable(tag, arch, macos) is ok


def test_todays_tags_leave_out_intel_and_old_apple_silicon():
    assert macbrew.pourable(TODAY, "x86_64", (15, 7)) is False     # Akshat's Intel Mac
    assert macbrew.pourable(TODAY, "x86_64", (26, 1)) is False
    assert macbrew.pourable(TODAY, "arm64", (14, 7)) is False      # Sonoma
    assert macbrew.pourable(TODAY, "arm64", (15, 0)) is True
    assert macbrew.pourable(TODAY, "arm64", (27, 0)) is True


def test_only_homebrews_own_prefixes_count():
    assert macbrew.brew_arch(ARM_BREW) == "arm64"
    assert macbrew.brew_arch(INTEL_BREW) == "x86_64"   # Intel, or Intel brew under Rosetta
    assert macbrew.brew_arch("/Users/ada/homebrew/bin/brew") is None   # compiles everything
    assert macbrew.brew_arch(None) is None


def test_can_pour_asks_homebrew_once_for_every_formula(monkeypatch):
    calls = []
    _fake_bottles(monkeypatch, {f: TODAY for f in macbrew.FORMULA.values()}, calls)
    for key in ("verilator", "iverilog", "graphviz", "podman", "yosys"):
        assert macbrew.can_pour(key, brew=INTEL_BREW, macos=(15, 7)) is False
        assert macbrew.can_pour(key, brew=ARM_BREW, macos=(15, 7)) is True
        assert macbrew.can_pour(key, brew=ARM_BREW, macos=(14, 6)) is False
    # One `brew info` per (brew, macOS), covering all formulae.
    assert len(calls) == 3
    assert set(calls[0][1]) == set(macbrew.FORMULA.values())


def test_can_pour_follows_homebrew_not_a_fixed_rule(monkeypatch):
    # If Homebrew does build a bottle for a formula (or drops one), its answer wins.
    _fake_bottles(monkeypatch, {"verilator": ["sonoma", "arm64_sequoia"], "graphviz": [],
                                "icarus-verilog": ["all"]})
    assert macbrew.can_pour("verilator", brew=INTEL_BREW, macos=(15, 0)) is True
    assert macbrew.can_pour("graphviz", brew=ARM_BREW, macos=(26, 0)) is False   # disabled/none
    assert macbrew.can_pour("iverilog", brew=INTEL_BREW, macos=(12, 0)) is True


def test_can_pour_without_an_answer_uses_todays_rule(monkeypatch):
    _fake_bottles(monkeypatch, None)
    assert macbrew.can_pour("verilator", brew=ARM_BREW, macos=(15, 0)) is True
    assert macbrew.can_pour("verilator", brew=ARM_BREW, macos=(14, 0)) is False
    assert macbrew.can_pour("verilator", brew=INTEL_BREW, macos=(26, 0)) is False
    assert macbrew.can_pour("verilator", brew=ARM_BREW, macos=()) is True   # unknown: never refuse


def test_can_pour_never_asks_a_homebrew_outside_its_prefix(monkeypatch):
    calls = []
    _fake_bottles(monkeypatch, {f: TODAY for f in macbrew.FORMULA.values()}, calls)
    assert macbrew.can_pour("verilator", brew="/Users/ada/brew/bin/brew", macos=(15, 0)) is False
    assert macbrew.can_pour("verilator", brew=None, macos=(15, 0)) is False
    assert macbrew.can_pour("klayout", brew=ARM_BREW, macos=(15, 0)) is False   # no formula
    assert calls == []


def test_query_reads_brew_info_json(monkeypatch):
    out = {"formulae": [
        {"name": "verilator", "bottle": {"stable": {"files": {t: {} for t in TODAY}}}},
        {"name": "graphviz", "disabled": True,
         "bottle": {"stable": {"files": {"arm64_tahoe": {}}}}},
        {"name": "yosys", "bottle": {}},
    ], "casks": []}
    seen = {}

    class _P:
        stdout = json.dumps(out)
        returncode = 0

    def run(argv, **kw):
        seen["argv"], seen["env"] = argv, kw.get("env") or {}
        return _P()

    monkeypatch.setattr(macbrew.subprocess, "run", run)
    got = macbrew._query_bottles(ARM_BREW, ["verilator", "graphviz", "yosys"])
    assert got == {"verilator": sorted(TODAY), "graphviz": [], "yosys": []}
    assert seen["argv"][:3] == [ARM_BREW, "info", "--json=v2"]
    assert seen["env"]["HOMEBREW_NO_AUTO_UPDATE"] == "1"     # a query never updates brew


def test_query_failure_is_no_answer(monkeypatch):
    def boom(*a, **k):
        raise subprocess.TimeoutExpired("brew", 90)
    monkeypatch.setattr(macbrew.subprocess, "run", boom)
    assert macbrew._query_bottles(ARM_BREW, ["verilator"]) is None


# --------------------------------------------------------------- messages --
def test_messages_are_plain_and_say_what_lanex_does_instead():
    intel = macbrew.why_not("iverilog", brew=INTEL_BREW, macos=(15, 7))
    assert "Intel Macs" in intel and "LibreLane image" in intel
    old = macbrew.why_not("verilator", brew=ARM_BREW, macos=(14, 6))
    assert "macOS 15 and newer" in old and "14.6" in old and "Icarus" in old
    gv = macbrew.why_not("graphviz", brew=INTEL_BREW, macos=(15, 7))
    assert ".dot" in gv
    prefix = macbrew.why_not("verilator", brew="/Users/ada/brew/bin/brew", macos=(15, 0))
    assert "/Users/ada/brew" in prefix
    nobrew = macbrew.why_not("iverilog", brew=None, macos=(15, 0))
    assert "brew.sh" in nobrew and "LibreLane image" in nobrew
    for msg in (intel, old, gv, prefix, nobrew, macbrew.why_not("klayout")):
        assert "brew install" not in msg      # never a command that cannot work
        assert "--build-from-source" not in msg
    assert "Gatekeeper" in macbrew.KLAYOUT_MESSAGE and "klayout.de" in macbrew.KLAYOUT_MESSAGE
    assert "podman" in macbrew.why_not("podman", brew=INTEL_BREW, macos=(15, 0), instead=False)


def test_tool_note(monkeypatch):
    monkeypatch.setattr(macbrew, "_other_route", lambda: False)
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: False)
    monkeypatch.setattr(macbrew, "_brew_and_macos", lambda: (INTEL_BREW, (15, 7)))
    assert macbrew.tool_note("iverilog")["container_only"] is True
    assert macbrew.tool_note("verilator")["container_only"] is True
    assert macbrew.tool_note("graphviz")["unavailable"] is True
    assert macbrew.tool_note("klayout") == {"container_only": True, "note": macbrew.KLAYOUT_MESSAGE}
    assert macbrew.tool_note("gtkwave") is None and macbrew.tool_note("yosys") is None
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: True)
    assert macbrew.tool_note("iverilog") is None
    assert macbrew.tool_note("klayout") is not None          # the cask is gone on every Mac
    # conda or Nix can install them prebuilt: keep the Install button.
    monkeypatch.setattr(macbrew, "_other_route", lambda: True)
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: False)
    assert macbrew.tool_note("iverilog") is None and macbrew.tool_note("klayout") is None


def test_missing_hint_only_on_a_mac(monkeypatch):
    monkeypatch.setattr(macbrew, "tool_note", lambda key: {"container_only": True, "note": "N"})
    monkeypatch.setattr(sys, "platform", "linux")
    assert macbrew.missing_hint("iverilog") is None
    monkeypatch.setattr(sys, "platform", "darwin")
    assert macbrew.missing_hint("iverilog") == "N"


# ------------------------------------------------------------ installer --
def test_brew_strategy_skips_formulae_without_a_bottle(monkeypatch):
    monkeypatch.setattr(installer, "_brew_path", lambda: INTEL_BREW)
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: False)
    for key in ("yosys", "verilator", "iverilog", "graphviz", "podman"):
        assert installer._strategy_brew({}, key) is None, key
    assert installer._strategy_brew({}, "docker")[-1] == "docker-desktop"   # casks unaffected
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: True)
    assert installer._strategy_brew({}, "verilator") == [INTEL_BREW, "install", "verilator"]
    assert installer._strategy_brew({}, "iverilog") == [INTEL_BREW, "install", "icarus-verilog"]


def test_klayout_cask_is_never_asked_for(monkeypatch):
    monkeypatch.setattr(installer, "_brew_path", lambda: ARM_BREW)
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: True)
    assert installer._strategy_brew({}, "klayout") is None


def test_install_on_a_bottleless_mac_runs_no_brew_and_says_why(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_brew_path", lambda: INTEL_BREW)
    monkeypatch.setattr(installer, "_macos_version", lambda: (15, 7))
    monkeypatch.setattr(installer, "detect_environment",
                        lambda: {"os": "macos", "brew": True, "pip": True})
    monkeypatch.setattr(macbrew, "_query_bottles",
                        lambda brew, formulae: {f: TODAY for f in formulae})
    ran = []
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **k: ran.append(argv) or {"ok": False, "rc": 1})
    monkeypatch.setattr(installer, "_verify_install", lambda key: False)
    monkeypatch.setattr(installer, "_emit", lambda *a, **k: None)
    res = installer.install_tool("verilator")
    assert res["ok"] is False
    assert ran == []                                   # no strategy had a recipe
    assert "Intel Macs" in res["guidance"] and "LibreLane image" in res["guidance"]


def test_podman_without_a_bottle_goes_straight_to_its_page(monkeypatch):
    monkeypatch.setattr(installer, "_brew_path", lambda: INTEL_BREW)
    monkeypatch.setattr(installer, "_macos_engine_blocker", lambda key: None)
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: False)
    monkeypatch.setattr(macbrew, "why_not", lambda key, **k: "no bottle here.")
    ran, said, page = [], [], []
    monkeypatch.setattr(installer, "_run_argv", lambda argv, **k: ran.append(argv) or {"ok": True})
    monkeypatch.setattr(installer, "_emit", lambda kind, p: said.append(p.get("message", "")))
    monkeypatch.setattr(installer, "_install_podman_pkg_darwin",
                        lambda key: page.append(key) or {"ok": False, "manual": True})
    res = installer._install_engine_macos("podman")
    assert ran == [] and page == ["podman"] and res["manual"] is True
    assert any("no bottle here." in s for s in said)


# ----------------------------------------------------------- Tools tab --
def test_tools_row_on_a_bottleless_mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    notes = {"iverilog": {"container_only": True, "note": "runs from the image"},
             "graphviz": {"unavailable": True, "note": "left out"}}
    monkeypatch.setattr(macbrew, "tool_note", lambda key: notes.get(key))
    missing = {"installed": False, "path": "", "version": "",
               "error": "no candidate binary found on PATH"}
    monkeypatch.setattr(tools, "_probe", lambda b, v: dict(missing))
    by = {t["key"]: t for t in tools.EDA_TOOLS}
    iv = tools._tool_row(by["iverilog"])
    assert iv["container_only"] is True and iv["note"] == "runs from the image"
    assert iv["install_recipe"] == "runs from the image" and iv["unavailable"] is False
    gv = tools._tool_row(by["graphviz"])
    assert gv["unavailable"] is True and gv["container_only"] is False and gv["note"] == "left out"
    vl = tools._tool_row(by["verilator"])
    assert vl["note"] == "" and vl["container_only"] is False     # (bottles: unchanged)


def test_installed_tools_carry_no_note(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(macbrew, "tool_note", lambda key: {"container_only": True, "note": "x"})
    found = {"installed": True, "path": "/opt/x/bin/iverilog", "version": "13.0", "error": ""}
    monkeypatch.setattr(tools, "_probe", lambda b, v: dict(found))
    row = tools._tool_row(next(t for t in tools.EDA_TOOLS if t["key"] == "iverilog"))
    assert row["installed"] is True and row["note"] == "" and row["container_only"] is False


def test_no_mac_recipe_names_a_dead_brew_command():
    for t in tools.EDA_TOOLS:
        recipe = t.get("install")
        if isinstance(recipe, dict):
            mac = recipe.get("darwin", "")
            assert "brew:klayout" not in mac and "brew:yosys" not in mac, t["key"]


# ------------------------------------------------- simulate / lint / dot --
def test_dot_render_on_a_bottleless_mac_offers_no_install(monkeypatch, tmp_path):
    from lanex.controller import history, platform_env

    run = tmp_path / "run"
    run.mkdir()
    (run / "a.dot").write_text("digraph { a -> b }\n")
    monkeypatch.setattr(platform_env, "usable_which", lambda name, **k: None)
    monkeypatch.setattr(macbrew, "missing_hint", lambda key: "Graphviz is left out on this Mac.")
    res = history.render_dot(str(run), "a.dot")
    assert res["need"] == "graphviz" and res["installable"] is False
    assert res["error"] == "Graphviz is left out on this Mac."
    monkeypatch.setattr(macbrew, "missing_hint", lambda key: None)
    assert history.render_dot(str(run), "a.dot")["installable"] is True


def test_doctor_says_where_a_bottleless_macs_tools_come_from(monkeypatch):
    from lanex.controller import doctor, gtkwave_mac, platform_env

    monkeypatch.setattr(doctor.sys, "platform", "darwin")
    monkeypatch.setattr(platform_env, "usable_which", lambda name, **k: None)
    monkeypatch.setattr(gtkwave_mac, "resolve", lambda: "/x/gtkwave")
    notes = {"verilator": {"container_only": True}, "iverilog": {"container_only": True},
             "graphviz": {"unavailable": True}}
    monkeypatch.setattr(macbrew, "tool_note", lambda key: notes.get(key))
    got = doctor.check_tools({})["summary"]
    assert got.startswith("Not installed: Verilator, Icarus Verilog, Graphviz")
    assert "no ready-made build of them for this Mac" in got
    assert "Verilator and Icarus Verilog run from the LibreLane image" in got
    assert "Tools > Helpers installs" not in got
    monkeypatch.setattr(macbrew, "tool_note", lambda key: None)
    assert "Tools > Helpers installs them" in doctor.check_tools({})["summary"]


# ----------------------------------------------------------- provisioning --
def _mac_host_plan(tmp_path: Path) -> dict:
    from test_windows_provisioning import _manifest, _write   # (tests dir is on sys.path)

    manifest = _manifest()
    manifest["source"] = {"kind": "install.sh"}
    return provisioning.load_plan(
        _write(tmp_path, manifest),
        choices={"profile": "custom", "engine": "none", "image": False, "pdks": [],
                 "libraries": {}, "nativeTools": ["verilator", "iverilog", "gtkwave", "graphviz"]})


def test_a_bottleless_mac_finalizer_installs_no_native_tool_and_carries_on(
        monkeypatch, tmp_path, capsys):
    plan = _mac_host_plan(tmp_path)
    monkeypatch.setattr(provisioning.sys, "platform", "darwin")
    monkeypatch.setattr(macbrew, "missing_hint",
                        lambda key: None if key == "gtkwave" else f"{key} runs from the image.")
    initial = {"schema": 1, "ready": False, "checks": {
        f"native:{k}": {"ready": False} for k in plan["nativeTools"]}}
    monkeypatch.setattr(provisioning, "readiness_report", lambda *a, **k: initial)
    installed = []
    monkeypatch.setattr(installer, "install_tool",
                        lambda key: installed.append(key) or {"ok": True})
    report = provisioning.finalize(plan)
    assert installed == ["gtkwave"]                    # only what can be set up here
    assert report["installFailures"] == []
    out = capsys.readouterr().out
    assert "note: verilator runs from the image." in out
    assert "note: graphviz runs from the image." in out


def test_a_mac_native_tool_failure_never_blocks_the_rest(monkeypatch, tmp_path, capsys):
    # A Mac Homebrew does build for: a failed brew install is a note too.
    plan = _mac_host_plan(tmp_path)
    monkeypatch.setattr(provisioning.sys, "platform", "darwin")
    monkeypatch.setattr(macbrew, "missing_hint", lambda key: None)
    initial = {"schema": 1, "ready": False, "checks": {
        f"native:{k}": {"ready": False} for k in plan["nativeTools"]}}
    monkeypatch.setattr(provisioning, "readiness_report", lambda *a, **k: initial)
    installed = []
    monkeypatch.setattr(installer, "install_tool", lambda key: installed.append(key) or (
        {"ok": False, "reason": "network down"} if key == "verilator" else {"ok": True}))
    report = provisioning.finalize(plan)
    assert installed == ["verilator", "iverilog", "gtkwave", "graphviz"]
    assert report["installFailures"] == []
    assert "note: verilator was not set up: network down" in capsys.readouterr().out


def test_mac_readiness_marks_native_tools_optional_with_the_reason(monkeypatch, tmp_path):
    import importlib.metadata

    plan = _mac_host_plan(tmp_path)
    plan["nativeTools"] = ["verilator", "iverilog", "graphviz"]
    monkeypatch.setattr(provisioning.sys, "platform", "darwin")
    monkeypatch.setattr(importlib.metadata, "version",
                        lambda p: {"librelane": "3.0.4", "ciel": "2.6.1"}[p])
    monkeypatch.setattr(provisioning, "_binary_probe",
                        lambda name, args: {"ready": False, "missing": [name]})
    monkeypatch.setattr(macbrew, "missing_hint", lambda key: f"{key}: from the image")
    probed = []
    monkeypatch.setattr(provisioning, "_command_probe",
                        lambda argv, **k: probed.append(argv) or {"ready": False})
    report = provisioning.readiness_report(plan)
    for key in plan["nativeTools"]:
        c = report["checks"][f"native:{key}"]
        assert c["optional"] is True and c["missing"] == [f"{key}: from the image"]
    assert "functional:iverilog" not in report["checks"]   # nothing to smoke-test
    assert probed == []
    assert report["ready"] is True


def test_linux_host_keeps_native_tools_strict(monkeypatch, tmp_path):
    plan = _mac_host_plan(tmp_path)
    monkeypatch.setattr(provisioning.sys, "platform", "linux")
    assert provisioning._optional_native(plan, "verilator") is False
    assert provisioning._optional_native(plan, "gtkwave") is True
    assert provisioning._mac_cannot_install(plan, "verilator") is None
    plan["host"] = False
    monkeypatch.setattr(provisioning.sys, "platform", "darwin")
    assert provisioning._optional_native(plan, "verilator") is False


# ------------------------------------------------------------- install.sh --
def _bash() -> str:
    from test_install_script import _bash_executable

    return _bash_executable()


def _function(name: str) -> str:
    match = re.search(rf"^{name}\(\) \{{.*?^\}}$", INSTALL.read_text(encoding="utf-8"), re.M | re.S)
    assert match, name
    return match.group(0)


def _body(name: str) -> str:
    return _function(name)


def test_install_sh_asks_brew_for_no_python_and_no_pipx():
    script = INSTALL.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in script.splitlines() if not ln.lstrip().startswith("#"))
    for dead in ("brew install python", "brew install pipx", "brew install --cask klayout",
                 "brew install verilator", "brew install icarus-verilog", "brew install graphviz"):
        assert dead not in code, dead
    assert "[ \"$OS\" = \"macos\" ] && return 1" in _body("ensure_pipx")


def test_install_sh_pins_its_mac_python():
    script = INSTALL.read_text(encoding="utf-8")
    pins = dict(re.findall(r'^(MAC_PY_[A-Z0-9_]+)=("?[^"\n]*"?)$', script, re.M))
    assert re.fullmatch(r'"3\.12\.\d+"', pins["MAC_PY_VERSION"])
    assert re.fullmatch(r'"\d{8}"', pins["MAC_PY_BUILD"])
    for chip in ("X86_64", "ARM64"):
        assert re.fullmatch(r'"[0-9a-f]{64}"', pins[f"MAC_PY_SHA256_{chip}"])
        assert 20_000_000 < int(pins[f"MAC_PY_SIZE_{chip}"]) < 40_000_000
    stage = _body("mac_python_stage")
    assert "github.com/astral-sh/python-build-standalone/releases/download/" in stage
    assert "install_only.tar.gz" in stage and "%2B" in stage
    # It runs only when no Python 3.10+ is there, and only on a Mac.
    req = _body("require_python")
    assert req.index("best_python") < req.index("mac_python_stage")
    assert '"$OS" = "macos"' in req
    # A re-run keeps the interpreter LanEx was installed on.
    best = _body("best_python")
    assert best.index("$MAC_PY_DIR/bin/python3") < best.index("python3.13")
    # Uninstall takes it away again.
    assert 'rm -rf "$HOME/.lanex/python"' in _body("uninstall_main")


def _fake_python_tar(path: Path, body: bytes = b"#!/bin/sh\nexit 0\n") -> tuple[str, int]:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo("python/bin/python3")
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))
    data = buf.getvalue()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest(), len(data)


def _run_stage(tmp_path: Path, served: Path, sha: str, size: int, *, curl_fails: bool = False):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    script = "\n".join([
        # Git Bash: posix paths, so tar never reads C: as a host name.
        'if command -v cygpath >/dev/null 2>&1; then HOME="$(cygpath -u "$HOME")";'
        ' SRC="$(cygpath -u "$SRC")"; fi',
        "say() { echo \"== $*\"; }; note() { echo \"   $*\"; }; warn() { echo \"!! $*\"; }",
        "sleep() { :; }",
        "sysctl() { echo 0; }",                      # an Intel Mac
        # The fake download: the whole file, or (CURL_FAILS=1) a connection that
        # drops halfway.
        "curl() { local out=''; while [ $# -gt 0 ]; do case \"$1\" in -o) out=\"$2\"; shift;; esac;"
        " shift; done; echo \"curl $out\" >> \"$HOME/curl.log\";"
        " if [ \"${CURL_FAILS:-0}\" = 1 ]; then"
        " head -c $((SIZE / 2)) \"$SRC\" > \"$out\"; return 18; fi;"
        " cp \"$SRC\" \"$out\"; }",
        _function("mac_chip"), _function("sha256_of"), _function("best_python"),
        _function("mac_python_stage"),
        'MAC_PY_VERSION="3.12.16"; MAC_PY_BUILD="20261110"',
        f'MAC_PY_SHA256_X86_64="{sha}"; MAC_PY_SIZE_X86_64={size}',
        'MAC_PY_SHA256_ARM64="x"; MAC_PY_SIZE_ARM64=1',
        'MAC_PY_DIR="$HOME/.lanex/python/cpython-${MAC_PY_VERSION}+${MAC_PY_BUILD}"',
        "mac_python_stage; echo \"rc=$?\"",
        'ls -a "$HOME/.lanex/python"',
        '[ -x "$MAC_PY_DIR/bin/python3" ] && echo HAVE_PY',
    ])
    env = dict(os.environ, HOME=str(home), SRC=str(served), SIZE=str(size),
               CURL_FAILS="1" if curl_fails else "0")
    res = subprocess.run([_bash(), "-c", script], env=env, capture_output=True, text=True)
    return res, home


def test_mac_python_stage_unpacks_the_checked_build(tmp_path):
    served = tmp_path / "py.tgz"
    sha, size = _fake_python_tar(served)
    res, home = _run_stage(tmp_path, served, sha, size)
    assert "rc=0" in res.stdout, res.stdout + res.stderr
    assert "HAVE_PY" in res.stdout
    assert ".download-" not in res.stdout          # the download folder is cleaned up
    assert (home / "curl.log").read_text().count("curl ") == 1


def test_mac_python_stage_never_uses_a_file_that_does_not_match(tmp_path):
    served = tmp_path / "py.tgz"
    _sha, size = _fake_python_tar(served)
    res, home = _run_stage(tmp_path, served, "0" * 64, size)
    assert "rc=1" in res.stdout, res.stdout + res.stderr
    assert "HAVE_PY" not in res.stdout
    assert "did not match its pinned size and SHA-256" in res.stdout
    assert (home / "curl.log").read_text().count("curl ") == 5     # retried, never unpacked


def test_mac_python_stage_keeps_a_partial_download_for_the_next_run(tmp_path):
    served = tmp_path / "py.tgz"
    sha, size = _fake_python_tar(served)
    res, home = _run_stage(tmp_path, served, sha, size, curl_fails=True)
    assert "rc=1" in res.stdout and "HAVE_PY" not in res.stdout
    part = home / ".lanex" / "python" / ".download-20261110-x86_64-apple-darwin" / "python.tar.gz"
    assert part.stat().st_size == size // 2          # kept for the next run to continue


def _verdict(tmp_path: Path, report: dict) -> subprocess.CompletedProcess:
    out = tmp_path / "final.out"
    out.write_text("  * Installing...\n" + json.dumps(report) + "\n", encoding="utf-8")
    script = _function("finalize_verdict") + '\nfinalize_verdict "$OUT"; echo "rc=$?"'
    env = dict(os.environ, PY=Path(sys.executable).as_posix(), OUT=out.as_posix())
    return subprocess.run([_bash(), "-c", 'PY="$PY"; ' + script], env=env,
                          capture_output=True, text=True)


def test_install_sh_treats_optional_checks_as_notes(tmp_path):
    report = {"ready": True, "installFailures": [], "checks": {
        "native:verilator": {"ready": False, "optional": True,
                             "missing": ["Verilator runs from the LibreLane image."]},
        "native:gtkwave": {"ready": False, "optional": True, "missing": ["Docker is not running."]},
        "container:image": {"ready": True}}}
    res = _verdict(tmp_path, report)
    assert "rc=0" in res.stdout, res.stdout + res.stderr
    assert ("note: native:verilator is not set up: Verilator runs from the LibreLane image."
            in res.stderr)
    # A real problem still fails the install.
    report["checks"]["container:image"] = {"ready": False, "missing": ["image"]}
    res = _verdict(tmp_path, report)
    assert "rc=1" in res.stdout and "container:image: not ready image" in res.stdout


def test_install_sh_stays_valid_bash():
    res = subprocess.run([_bash(), "-n", str(INSTALL)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
