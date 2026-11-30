# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""macOS install-path fixes: engine installs, XQuartz.

Locks the round-59 macOS foolproofing:

* ``brew install --cask docker-desktop`` conflicts with leftovers of a previous
  Docker install → retried with ``--force``; podman's "no bottle available"
  (Tier-3 brew) is routed to Docker Desktop guidance; a fresh podman gets its
  one-time ``podman machine`` VM set up.
* Container-tool display checks on macOS reason about XQuartz (installed /
  running / TCP listening), not about the server's own ``$DISPLAY``.

All hermetic: subprocess/argv runners are monkeypatched, nothing executes.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from lanex.controller import container_tools, installer, platform_env
from lanex.controller import tools as tools_mod


# --------------------------------------------------------- brew failures ----

def test_brew_conflict_detects_leftover_binary():
    # Verbatim from the user's failing docker-desktop cask install.
    out = ("Error: It seems there is already a Binary at "
           "'/usr/local/bin/docker-credential-desktop'.")
    assert installer._brew_conflict_needs_force(out) is True
    assert installer._brew_conflict_needs_force(
        "Error: It seems there is already an App at '/Applications/Docker.app'.") is True
    assert installer._brew_conflict_needs_force("Error: something else") is False
    assert installer._brew_conflict_needs_force("") is False


def test_brew_no_bottle_detected():
    # Verbatim from the user's failing podman install (Tier-3 brew config).
    assert installer._brew_no_bottle("Error: podman: no bottle available!") is True
    assert installer._brew_no_bottle("==> Fetching podman") is False


# ------------------------------------------------- macOS engine installs ----

class _ArgvRecorder:
    """Fake _run_argv: returns queued results, records every argv."""

    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def __call__(self, argv, label="", key="", **kw):
        self.calls.append(list(argv))
        return self.results.pop(0) if self.results else {"ok": True, "rc": 0, "output": []}


def test_docker_install_retries_with_force_on_leftover_conflict(monkeypatch):
    rec = _ArgvRecorder([
        {"ok": False, "rc": 1, "output":
            ["Error: It seems there is already a Binary at "
             "'/usr/local/bin/docker-credential-desktop'."]},
        {"ok": True, "rc": 0, "output": ["installed"]},
    ])
    started = []
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer, "_run_argv", rec)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "start_engine",
                        lambda engine, **kw: started.append(engine) or {"ok": True})
    res = installer._install_engine_macos("docker")
    assert res["ok"] is True
    assert rec.calls[0][-1] == "docker-desktop"
    assert rec.calls[1][-1] == "--force"
    # Docker Desktop must be STARTED (and waited for) or "installed" still can't pull.
    assert started == ["docker"]


def test_docker_install_falls_back_to_dmg_on_unrelated_failure(monkeypatch):
    # brew failed for a non-conflict reason: no blind --force retry, but no dead
    # end either — the official DMG installer is the fallback.
    rec = _ArgvRecorder([{"ok": False, "rc": 1, "output": ["Error: download failed"]}])
    fell_back = []
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer, "_run_argv", rec)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "_verify_install", lambda key: False)
    monkeypatch.setattr(installer, "_install_docker_dmg_darwin",
                        lambda key: fell_back.append(key) or {"ok": True, "method": "dmg"})
    res = installer._install_engine_macos("docker")
    assert res["ok"] is True and res["method"] == "dmg"
    assert len(rec.calls) == 1  # no blind --force retry
    assert fell_back == ["docker"]


def test_podman_no_bottle_falls_back_to_official_pkg(monkeypatch):
    # Tier-3 brew (e.g. Intel Mac on a macOS brew stopped prebuilding for) used
    # to dead-end on "install Docker Desktop instead" — now the official pkg
    # installer (prebuilt for both CPUs) takes over.
    rec = _ArgvRecorder([{"ok": False, "rc": 1,
                          "output": ["Error: podman: no bottle available!",
                                     "This is a Tier 3 configuration"]}])
    fell_back = []
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    # LanEx's own bottle check said yes (it now asks first; see
    # test_mac_no_bottles), and brew still refused: the same page.
    from lanex.controller import macbrew
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: True)
    monkeypatch.setattr(installer, "_run_argv", rec)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "_verify_install", lambda key: False)
    monkeypatch.setattr(installer, "_install_podman_pkg_darwin",
                        lambda key: fell_back.append(key) or {"ok": True, "method": "pkg"})
    res = installer._install_engine_macos("podman")
    assert res["ok"] is True and res["method"] == "pkg"
    assert fell_back == ["podman"]


def test_engine_install_without_brew_uses_official_installers(monkeypatch):
    # No Homebrew is NOT a dead end anymore: docker → DMG, podman → pkg.
    calls = []
    monkeypatch.setattr(installer, "_brew_path", lambda: None)
    monkeypatch.setattr(installer, "_install_docker_dmg_darwin",
                        lambda key: calls.append(("dmg", key)) or {"ok": True})
    monkeypatch.setattr(installer, "_install_podman_pkg_darwin",
                        lambda key: calls.append(("pkg", key)) or {"ok": True})
    assert installer._install_engine_macos("docker")["ok"] is True
    assert installer._install_engine_macos("podman")["ok"] is True
    assert calls == [("dmg", "docker"), ("pkg", "podman")]


def test_podman_success_sets_up_machine(monkeypatch):
    rec = _ArgvRecorder([
        {"ok": True, "rc": 0, "output": []},        # brew install podman
        {"ok": True, "rc": 0, "output": []},        # podman machine init
        {"ok": True, "rc": 0, "output": []},        # podman machine start
    ])
    monkeypatch.setattr(installer, "_brew_path", lambda: "/opt/homebrew/bin/brew")
    from lanex.controller import macbrew
    monkeypatch.setattr(macbrew, "can_pour", lambda key, **k: True)   # a Mac with bottles
    monkeypatch.setattr(installer, "_run_argv", rec)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "_podman_path", lambda: "/opt/homebrew/bin/podman")

    class _Done:
        returncode = 0
        stdout = ""       # no machine exists yet
        stderr = ""

    monkeypatch.setattr(installer.subprocess, "run", lambda *a, **k: _Done())
    res = installer._install_engine_macos("podman")
    assert res["ok"] is True
    assert rec.calls[1][-2:] == ["machine", "init"]
    assert rec.calls[2][-2:] == ["machine", "start"]


def test_podman_machine_skips_init_when_machine_exists(monkeypatch):
    rec = _ArgvRecorder([{"ok": True, "rc": 0, "output": []}])  # machine start only
    monkeypatch.setattr(installer, "_run_argv", rec)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "_podman_path", lambda: "/opt/homebrew/bin/podman")

    class _Done:
        returncode = 0
        stdout = "podman-machine-default\n"
        stderr = ""

    monkeypatch.setattr(installer.subprocess, "run", lambda *a, **k: _Done())
    installer._setup_podman_machine("podman")
    assert len(rec.calls) == 1
    assert rec.calls[0][-2:] == ["machine", "start"]


def test_install_tool_routes_engines_to_macos_helper(monkeypatch):
    seen = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_install_engine_macos",
                        lambda key: (seen.append(key) or {"ok": True, "method": "brew"}))
    res = installer.install_tool("docker")
    assert res["ok"] is True and seen == ["docker"]


def test_strategy_brew_uses_current_cask_name(monkeypatch):
    monkeypatch.setattr(installer, "_brew_path", lambda: None)
    argv = installer._strategy_brew({}, "docker")
    assert argv[-1] == "docker-desktop" and "--cask" in argv


def test_scoop_no_longer_offers_engine_clients():
    # scoop's docker/podman are bare CLIs with no engine — they verified as
    # "installed" while every container operation failed.
    assert installer._strategy_scoop({}, "docker") is None
    assert installer._strategy_scoop({}, "podman") is None
    assert installer._strategy_scoop({}, "klayout") is not None


# ------------------------------------------------------- XQuartz display ----

def test_darwin_display_not_installed_offers_install():
    v = container_tools._darwin_display_status(
        {"installed": False, "running": False, "tcp_ok": None, "brew": True})
    assert v["ok"] is False
    assert v["action"] == "install-xquartz" and v["can_install"] is True
    assert "brew install --cask xquartz" in v["reason"]
    # Without Homebrew there is no one-click install, only the download.
    v = container_tools._darwin_display_status(
        {"installed": False, "running": False, "tcp_ok": None, "brew": False})
    assert v["can_install"] is False and "xquartz.org" in v["reason"]


def test_darwin_display_installed_not_running_is_launchable():
    # LanEx starts XQuartz itself, so a stopped XQuartz must not block the
    # container route in the UI.
    v = container_tools._darwin_display_status(
        {"installed": True, "running": False, "tcp_ok": None})
    assert v["ok"] is True
    assert "starts it" in v["reason"]


def test_darwin_display_running_but_tcp_refused_offers_restart():
    v = container_tools._darwin_display_status(
        {"installed": True, "running": True, "tcp_ok": False})
    assert v["ok"] is False
    assert v["action"] == "restart-xquartz"
    assert "closes the XQuartz windows" in v["reason"]


def test_darwin_display_ok_mentions_xhost():
    v = container_tools._darwin_display_status(
        {"installed": True, "running": True, "tcp_ok": True})
    assert v["ok"] is True
    assert "xhost" in v["reason"]


def test_xquartz_status_measures_tcp_instead_of_trusting_the_pref(monkeypatch):
    monkeypatch.setattr(container_tools, "_xquartz_installed", lambda: True)
    monkeypatch.setattr(container_tools, "_xquartz_running", lambda: True)
    monkeypatch.setattr(container_tools, "_xquartz_tcp_pref", lambda: None)
    monkeypatch.setattr(container_tools, "_brew_available", lambda: True)
    monkeypatch.setattr(container_tools, "_xquartz_tcp_listening", lambda timeout=1.0: False)
    assert container_tools._xquartz_status()["tcp_ok"] is False
    monkeypatch.setattr(container_tools, "_xquartz_tcp_listening", lambda timeout=1.0: True)
    assert container_tools._xquartz_status()["tcp_ok"] is True
    monkeypatch.setattr(container_tools, "_xquartz_running", lambda: False)
    assert container_tools._xquartz_status()["tcp_ok"] is None


def test_xquartz_tcp_listening_uses_a_real_connect(monkeypatch):
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    addr = srv.getsockname()
    try:
        monkeypatch.setattr(container_tools, "_XQUARTZ_TCP", addr)
        assert container_tools._xquartz_tcp_listening() is True
    finally:
        srv.close()
    assert container_tools._xquartz_tcp_listening() is False


class _XQ:
    """A fake XQuartz: records the commands LanEx runs against it."""

    def __init__(self, monkeypatch, *, installed=True, running=False, tcp=False,
                 starts_listening=True, pref=None, stuck=False):
        self.installed, self.running, self.tcp = installed, running, tcp
        self.starts_listening, self.pref = starts_listening, pref
        self.stuck = stuck  # ignores the polite quit; only pkill stops it
        self.calls = []
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setattr(container_tools, "_xquartz_installed", lambda: self.installed)
        monkeypatch.setattr(container_tools, "_xquartz_running", lambda: self.running)
        monkeypatch.setattr(container_tools, "_xquartz_tcp_listening",
                            lambda timeout=1.0: self.running and self.tcp)
        monkeypatch.setattr(container_tools, "_xquartz_tcp_pref", lambda: self.pref)
        monkeypatch.setattr(container_tools, "_brew_available", lambda: True)
        monkeypatch.setattr(container_tools.subprocess, "run", self.run)
        monkeypatch.setattr(container_tools, "_wait",
                            lambda cond, seconds, step=0.25: bool(cond()))
        monkeypatch.setattr(container_tools, "_xquartz_info",
                            lambda: {"domain": "org.xquartz.X11", "version": "2.8.5"})

    def run(self, argv, **kw):
        self.calls.append(list(argv))
        if argv[:2] == ["defaults", "write"]:
            self.pref = True
        elif argv[0].endswith("osascript"):
            if not self.stuck:
                self.running = False
        elif argv[0].endswith("pkill"):
            self.running = False
        elif argv[0].endswith("open"):
            self.running = True
            # A start after the pref is written listens on TCP.
            self.tcp = self.starts_listening and self.pref is True

        class R:
            returncode = 0
            stdout = ""
        return R()


def test_ensure_xquartz_starts_a_stopped_xquartz_after_writing_the_pref(monkeypatch):
    xq = _XQ(monkeypatch, running=False)
    res = container_tools.ensure_xquartz()
    assert res["ok"] is True and res["started"] is True and res["restarted"] is False
    write = xq.calls.index(["defaults", "write", "org.xquartz.X11", "nolisten_tcp", "-bool", "false"])
    start = xq.calls.index(["/usr/bin/open", "-a", "XQuartz"])
    assert write < start  # no restart needed: the pref is read at start-up


def test_ensure_xquartz_never_restarts_without_the_users_click(monkeypatch):
    xq = _XQ(monkeypatch, running=True, tcp=False, pref=True)
    res = container_tools.ensure_xquartz()
    assert res["ok"] is False and res["action"] == "restart-xquartz"
    assert not any(c[0].endswith("osascript") for c in xq.calls)
    res = container_tools.ensure_xquartz(restart=True)
    assert res["ok"] is True and res["restarted"] is True
    assert any(c[0].endswith("osascript") for c in xq.calls)


def test_ensure_xquartz_running_and_listening_does_nothing_else(monkeypatch):
    xq = _XQ(monkeypatch, running=True, tcp=True, pref=True)
    assert container_tools.ensure_xquartz() == {"ok": True}
    assert not any(c[0].endswith(("open", "osascript")) for c in xq.calls)


def test_ensure_xquartz_not_installed_offers_install(monkeypatch):
    _XQ(monkeypatch, installed=False)
    res = container_tools.ensure_xquartz()
    assert res["ok"] is False and res["action"] == "install-xquartz" and res["can_install"]


def test_ensure_xquartz_start_that_never_listens_says_what_to_do(monkeypatch):
    xq = _XQ(monkeypatch, running=False, starts_listening=False)
    res = container_tools.ensure_xquartz(wait_s=1)
    assert res["ok"] is False
    assert "Allow connections from network clients" in res["error"]
    # Retried once with a hard stop before giving up, then the measured
    # setting and the step that clears it.
    assert sum(1 for c in xq.calls if c[0].endswith("open")) == 2
    assert "XQuartz 2.8.5" in res["error"] and "reads on" in res["error"]
    assert "Log out of macOS" in res["error"]


def test_ensure_xquartz_second_start_that_listens_is_ok(monkeypatch):
    xq = _XQ(monkeypatch, running=False)
    opens = []

    def run(argv, **kw):
        r = _XQ.run(xq, argv, **kw)
        if argv[0].endswith("open"):
            opens.append(1)
            xq.tcp = len(opens) >= 2  # the first start came up without TCP
        return r

    container_tools.subprocess.run = run
    res = container_tools.ensure_xquartz(wait_s=1)
    assert res == {"ok": True, "started": True, "restarted": True}


def test_ensure_xquartz_restart_stops_a_stuck_xquartz(monkeypatch):
    xq = _XQ(monkeypatch, running=True, tcp=False, pref=True, stuck=True)
    res = container_tools.ensure_xquartz(restart=True)
    assert res["ok"] is True and res["restarted"] is True
    kills = [c for c in xq.calls if c[0].endswith("pkill")]
    assert kills and kills[0][1] == "-TERM"  # asked nicely before -KILL


def test_ensure_xquartz_restart_that_cannot_stop_it_says_log_out(monkeypatch):
    xq = _XQ(monkeypatch, running=True, tcp=False, pref=True, stuck=True)

    def run(argv, **kw):
        r = _XQ.run(xq, argv, **kw)
        xq.running = True  # nothing stops it
        return r

    container_tools.subprocess.run = run
    res = container_tools.ensure_xquartz(restart=True)
    assert res["ok"] is False and "log out of macOS" in res["error"]
    assert any(c[:2] == ["/usr/bin/pkill", "-KILL"] for c in xq.calls)


def test_xquartz_pref_is_written_for_both_xquartz_generations(monkeypatch):
    xq = _XQ(monkeypatch)
    assert container_tools.write_xquartz_tcp_pref() is True
    writes = [c[2] for c in xq.calls if c[:2] == ["defaults", "write"]]
    assert writes == ["org.xquartz.X11", "org.macosforge.xquartz.X11"]


def test_xquartz_pref_is_read_from_the_installed_xquartz_domain(monkeypatch):
    monkeypatch.setattr(container_tools, "_xquartz_info",
                        lambda: {"domain": "org.macosforge.xquartz.X11", "version": "2.7.11"})
    asked = []

    class R:
        returncode = 0
        stdout = "0\n"

    def run(argv, **kw):
        asked.append(argv)
        return R()

    monkeypatch.setattr(container_tools.subprocess, "run", run)
    assert container_tools._xquartz_tcp_pref() is True
    assert asked == [["defaults", "read", "org.macosforge.xquartz.X11", "nolisten_tcp"]]


def test_xquartz_info_reads_the_bundle(monkeypatch, tmp_path):
    import plistlib

    app = tmp_path / "XQuartz.app"
    (app / "Contents").mkdir(parents=True)
    with open(app / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump({"CFBundleIdentifier": "org.macosforge.xquartz.X11",
                       "CFBundleShortVersionString": "2.7.11"}, f)
    monkeypatch.setattr(container_tools, "XQUARTZ_APP", str(app))
    assert container_tools._xquartz_info() == {"domain": "org.macosforge.xquartz.X11",
                                               "version": "2.7.11"}
    monkeypatch.setattr(container_tools, "XQUARTZ_APP", str(tmp_path / "missing.app"))
    assert container_tools._xquartz_info()["domain"] == "org.xquartz.X11"


def test_ensure_xquartz_noop_off_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert container_tools.ensure_xquartz() == {"ok": True}


def test_open_in_container_tool_returns_the_restart_offer(monkeypatch, tmp_path):
    _XQ(monkeypatch, running=True, tcp=False, pref=True)
    monkeypatch.setattr(tools_mod, "resolve_engine", lambda: {"ready": True, "engine": "docker"})
    monkeypatch.setattr(container_tools, "_image_present", lambda *a, **k: True)
    res = container_tools.open_in_container_tool("klayout", design_dir=tmp_path, work_dir=tmp_path)
    assert res["ok"] is False and res["need"] == "display"
    assert res["action"] == "restart-xquartz"


def test_install_xquartz_runs_the_cask_and_writes_the_pref(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    state = {"installed": False, "pref": 0}

    def write_pref():
        state["pref"] += 1
        return True

    monkeypatch.setattr(container_tools, "_xquartz_installed", lambda: state["installed"])
    monkeypatch.setattr(container_tools, "write_xquartz_tcp_pref", write_pref)
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer, "_emit", lambda *a, **k: None)
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        state["installed"] = True
        return {"rc": 0, "output": []}

    monkeypatch.setattr(installer, "_run_argv", fake_run)
    res = installer._install_xquartz_macos("xquartz")
    assert res["ok"] is True
    assert seen == [["/usr/local/bin/brew", "install", "--cask", "xquartz"]]
    assert state["pref"] == 1


def test_install_script_sets_up_xquartz_with_a_container_engine():
    script = (Path(__file__).resolve().parents[2] / "scripts" / "install.sh").read_text(encoding="utf-8")
    body = script[script.index("xquartz_stage() {"):]
    body = body[:body.index("\n}\n")]
    assert "brew install --cask xquartz" in body
    assert "defaults write org.xquartz.X11 nolisten_tcp -bool false" in body
    assert "die " not in body  # optional: a warning, never a failed install
    engine = script[script.index("engine_stage() {"):]
    engine = engine[:engine.index("\n}\n")]
    assert "xquartz_stage" in engine


# ----------------------------------------------------------------- GTKWave ----
# On a Mac GTKWave runs in a small pinned container drawing into XQuartz
# (Homebrew has no GTKWave, and no GTK bottles for Intel Macs or macOS 14-).

def _perl_launcher(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/usr/bin/perl\nuse Switch;\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _native_bin(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xcf\xfa\xed\xfe" + b"\0" * 64)  # Mach-O magic
    path.chmod(0o755)
    return path


def _gtkwave_home(monkeypatch, tmp_path):
    """LANEX_HOME in tmp, so LanEx's GTKWave folder lives under it."""
    home = tmp_path / "lanex-home"
    monkeypatch.setenv("LANEX_HOME", str(home))
    return home


class _Engine:
    """A fake Docker: which images exist, and every command LanEx runs."""

    def __init__(self, monkeypatch, *, ready=True, images=(), build_rcs=(0,), check=(0, "3.3.121-1")):
        from lanex.controller import gtkwave_mac

        self.ready, self.images = ready, set(images)
        self.build_rcs, self.check = list(build_rcs), check
        self.runs, self.subs = [], []
        monkeypatch.setattr(gtkwave_mac, "_engine",
                            lambda: {"ready": self.ready, "engine": "docker" if self.ready else None,
                                     "env": {}, "sg_wrap": False})
        monkeypatch.setattr(container_tools, "_image_present",
                            lambda engine, image, sg_wrap=False: image in self.images)
        monkeypatch.setattr(installer, "_run_argv", self.run_argv)
        monkeypatch.setattr(installer.subprocess, "run", self.sub)
        monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
        monkeypatch.setattr(installer.time, "sleep", lambda s: None)

    def run_argv(self, argv, **kw):
        self.runs.append(list(argv))
        rc = self.build_rcs.pop(0) if self.build_rcs else 0
        if rc == 0 and argv[1] == "build":
            self.images.add(argv[argv.index("-t") + 1])
        return {"rc": rc}

    def sub(self, argv, **kw):
        self.subs.append(list(argv))

        class R:
            returncode, stdout, stderr = 0, "", ""
        r = R()
        if argv[1:3] == ["run", "--rm"]:
            r.returncode, r.stdout = self.check
        elif argv[1] == "images":
            r.stdout = "\n".join(sorted(self.images))
        elif argv[1] == "rmi":
            self.images.discard(argv[2])
        return r


def test_gtkwave_legacy_launcher_is_recognised(tmp_path):
    from lanex.controller import gtkwave_mac

    assert gtkwave_mac.is_legacy_launcher(str(_perl_launcher(tmp_path / "a" / "gtkwave")))
    assert not gtkwave_mac.is_legacy_launcher(str(_native_bin(tmp_path / "b" / "gtkwave")))
    assert not gtkwave_mac.is_legacy_launcher(None)


def test_gtkwave_recipe_is_pinned_and_checked():
    from lanex.controller import gtkwave_mac as g

    # Base by multi-arch digest, packages from one dated Debian snapshot.
    assert "@sha256:" in g.BASE_IMAGE and len(g.BASE_IMAGE.split("@sha256:")[1]) == 64
    assert g.DOCKERFILE.splitlines()[1] == f"FROM {g.BASE_IMAGE}"
    assert f"snapshot.debian.org/archive/debian/{g.DEBIAN_SNAPSHOT} trixie main" in g.DOCKERFILE
    assert "Acquire::Retries=5" in g.DOCKERFILE
    # The live-archive fallback says so, as Windows Setup does.
    assert "using the live Debian archive" in g.DOCKERFILE
    # The image counts only with every library GTKWave needs.
    assert "ldd /usr/bin/gtkwave | grep 'not found'" in g.DOCKERFILE
    assert "ldd /usr/bin/gtkwave" in g.IMAGE_CHECK and "dpkg-query" in g.IMAGE_CHECK
    # The tag follows the recipe, so a new recipe builds a new image.
    import hashlib
    assert g.IMAGE_TAG == "lanex-gtkwave:" + hashlib.sha256(g.DOCKERFILE.encode()).hexdigest()[:12]
    assert "brew" not in g.DOCKERFILE


def test_gtkwave_resolve_prefers_container_and_rejects_legacy(monkeypatch, tmp_path):
    from lanex.controller import desktop, gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    home = _gtkwave_home(monkeypatch, tmp_path)
    legacy = _perl_launcher(tmp_path / "usr" / "local" / "bin" / "gtkwave")
    tap = tmp_path / "opt" / "gtkwave"
    monkeypatch.setattr(gtkwave_mac, "_path_hit", lambda: str(legacy))
    monkeypatch.setattr(gtkwave_mac, "_formula_candidates", lambda: [str(tap)])
    monkeypatch.setattr(gtkwave_mac, "_executable", lambda p: Path(p).is_file())
    st = gtkwave_mac.status()
    assert st["ready"] is False and st["legacy"] == str(legacy)
    assert "brew install gtkwave" not in st["message"] and "@INC" not in st["message"]
    assert "Tools tab" in st["message"] and "container" in st["message"]
    assert installer._verify_install("gtkwave") is False
    # A tap's opt/gtkwave binary counts...
    _native_bin(tap)
    assert gtkwave_mac.resolve() == str(tap)
    # ...but LanEx's container GTKWave, once set up, wins.
    gtkwave_mac.save_marker("GTKWave 3.3.121-1")
    launcher = home / "tools" / "gtkwave" / "bin" / "gtkwave"
    assert gtkwave_mac.resolve() == str(launcher) and launcher.is_file()
    st = gtkwave_mac.status()
    assert st["container"] is True and st["version"] == "GTKWave 3.3.121-1"
    assert installer._verify_install("gtkwave") is True
    assert desktop._resolve_bin(desktop._TOOLS["gtkwave"]) == str(launcher)
    # An image from an older recipe does not count.
    (home / "tools" / "gtkwave" / "image.txt").write_text("lanex-gtkwave:old\nx\n", encoding="utf-8")
    assert gtkwave_mac.resolve() == str(tap)


def test_gtkwave_launcher_runs_this_lanex_python(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    _gtkwave_home(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "executable", "/Users/x/.local/pipx/venvs/lanex/bin/python")
    path = gtkwave_mac.write_launcher()
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert "exec /Users/x/.local/pipx/venvs/lanex/bin/python -m lanex.controller.gtkwave_mac --run \"$@\"" in text
    # A reinstalled LanEx (another venv) gets a launcher for its own Python.
    monkeypatch.setattr(sys, "executable", "/opt/other/bin/python")
    assert "/opt/other/bin/python" in gtkwave_mac.write_launcher().read_text(encoding="utf-8")


def test_gtkwave_not_installed_message_on_mac(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    _gtkwave_home(monkeypatch, tmp_path)
    monkeypatch.setattr(gtkwave_mac, "_path_hit", lambda: None)
    monkeypatch.setattr(gtkwave_mac, "_formula_candidates", lambda: [])
    st = gtkwave_mac.status()
    assert st["ready"] is False and st["legacy"] is None
    assert "brew" not in st["message"].lower()
    assert "Tools tab" in st["message"] and "container" in st["message"]


def test_gtkwave_resolve_off_macos_is_the_plain_lookup(monkeypatch):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(gtkwave_mac, "_path_hit", lambda: "/usr/bin/gtkwave")
    assert gtkwave_mac.resolve() == "/usr/bin/gtkwave"


def test_gtkwave_run_argv_mounts_only_the_named_folders(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(container_tools, "user_flags", lambda engine: [])
    proj = tmp_path / "proj"
    (proj / "sim").mkdir(parents=True)
    dump = proj / "sim" / "dump.vcd"
    dump.write_text("$enddefinitions $end\n")
    save = proj / "sim" / "dump.gtkw"
    save.write_text("")
    argv = gtkwave_mac.run_argv("docker", ["-a", str(save), str(dump)], str(proj))
    assert argv[:4] == ["docker", "run", "--rm", "--init"]
    assert "DISPLAY=host.docker.internal:0" in argv
    tag = argv.index(gtkwave_mac.IMAGE_TAG)
    assert argv[tag + 1:] == ["gtkwave", "-a", str(save), str(dump)]
    mounts = [argv[i + 1] for i, a in enumerate(argv[:tag]) if a == "-v"]
    # The project folder covers sim/, so only it is mounted, at the same path.
    p = str(proj.resolve())
    assert mounts == [f"{p}:{p}"]
    assert argv[argv.index("-w") + 1] == p


def test_gtkwave_precheck_says_what_is_missing(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    eng = _Engine(monkeypatch, ready=False)
    r = gtkwave_mac.precheck()
    assert r["ok"] is False and r["need"] == "engine" and "Docker" in r["error"]
    eng.ready = True
    r = gtkwave_mac.precheck()
    # need "gtkwave": the RTL IDE then offers to set it up on the next click.
    assert r["ok"] is False and r["need"] == "gtkwave" and "Tools tab" in r["error"]
    eng.images.add(gtkwave_mac.IMAGE_TAG)
    monkeypatch.setattr(container_tools, "ensure_xquartz",
                        lambda **k: {"ok": False, "need": "display", "error": "x",
                                     "action": "restart-xquartz"})
    r = gtkwave_mac.precheck()
    assert r["action"] == "restart-xquartz"   # the same offer as the other viewers
    assert gtkwave_mac.precheck(need_display=False)["ok"] is True
    monkeypatch.setattr(container_tools, "ensure_xquartz", lambda **k: {"ok": True})
    assert gtkwave_mac.precheck()["ok"] is True


def test_gtkwave_macos_install_needs_docker(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    _gtkwave_home(monkeypatch, tmp_path)
    eng = _Engine(monkeypatch, ready=False)
    started = []
    monkeypatch.setattr(installer, "_docker_app_path", lambda: "/Applications/Docker.app")
    monkeypatch.setattr(installer, "start_engine", lambda engine, key=None: started.append(engine) or {})
    r = installer._install_gtkwave_macos("gtkwave")
    assert started == ["docker"]          # Docker Desktop was started first
    assert r["ok"] is False and r["need"] == "engine" and not eng.runs


def test_gtkwave_macos_install_builds_checks_and_cleans_up(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    home = _gtkwave_home(monkeypatch, tmp_path)
    legacy = _perl_launcher(tmp_path / "bin" / "gtkwave")
    monkeypatch.setattr(gtkwave_mac, "_path_hit", lambda: str(legacy))
    monkeypatch.setattr(gtkwave_mac, "_formula_candidates", lambda: [])
    # A dropped connection on the first build is retried; an older recipe's
    # image is removed once the new one works.
    eng = _Engine(monkeypatch, images={"lanex-gtkwave:old"}, build_rcs=[1, 0])
    r = installer._install_gtkwave_macos("gtkwave")
    assert r["ok"] is True and r["version"] == "GTKWave 3.3.121-1"
    builds = [a for a in eng.runs if a[1] == "build"]
    assert len(builds) == 2 and builds[0][builds[0].index("-t") + 1] == gtkwave_mac.IMAGE_TAG
    assert (home / "tools" / "gtkwave" / "image" / "Dockerfile").read_text(encoding="utf-8") == gtkwave_mac.DOCKERFILE
    check = [a for a in eng.subs if a[1:3] == ["run", "--rm"]][0]
    assert check[-3:] == ["sh", "-c", gtkwave_mac.IMAGE_CHECK]
    assert eng.images == {gtkwave_mac.IMAGE_TAG}
    assert r["path"] == str(home / "tools" / "gtkwave" / "bin" / "gtkwave")
    assert legacy.exists()  # the user's old app is never deleted


def test_gtkwave_macos_install_fails_plainly(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    _gtkwave_home(monkeypatch, tmp_path)
    eng = _Engine(monkeypatch, build_rcs=[1, 1, 1])
    r = installer._install_gtkwave_macos("gtkwave")
    assert r["ok"] is False and "Check the connection" in r["reason"]
    assert len(eng.runs) == 3                          # three tries, then a plain answer
    from lanex.controller import gtkwave_mac
    assert not gtkwave_mac.container_ready()
    # Built, but a library is missing in it: not counted.
    eng2 = _Engine(monkeypatch, build_rcs=[0], check=(1, ""))
    r = installer._install_gtkwave_macos("gtkwave")
    assert r["ok"] is False and "incomplete" in r["reason"]
    assert not gtkwave_mac.container_ready()


def test_gtkwave_macos_uninstall_removes_image_and_folder(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    home = _gtkwave_home(monkeypatch, tmp_path)
    gtkwave_mac.save_marker("GTKWave 3.3.121-1")
    gtkwave_mac.write_launcher()
    legacy = _perl_launcher(tmp_path / "bin" / "gtkwave")
    other = _native_bin(home / "tools" / "other" / "keep")
    eng = _Engine(monkeypatch, images={gtkwave_mac.IMAGE_TAG, "lanex-gtkwave:old"})
    r = installer.uninstall_tool("gtkwave")
    assert r["ok"] is True and not eng.images
    assert not (home / "tools" / "gtkwave").exists()
    assert other.exists() and legacy.exists()
    again = installer.uninstall_tool("gtkwave")
    assert again["ok"] is True and again.get("already_absent") is True


def test_gtkwave_macos_uninstall_with_docker_stopped_says_what_stays(monkeypatch, tmp_path):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    _gtkwave_home(monkeypatch, tmp_path)
    gtkwave_mac.save_marker("GTKWave 3.3.121-1")
    _Engine(monkeypatch, ready=False)
    r = installer.uninstall_tool("gtkwave")
    assert r["ok"] is True and f"docker rmi {gtkwave_mac.IMAGE_TAG}" in r["note"]


def test_gtkwave_open_on_mac_returns_the_container_offer(monkeypatch, tmp_path):
    from lanex.controller import desktop, gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    _gtkwave_home(monkeypatch, tmp_path)
    gtkwave_mac.save_marker("GTKWave 3.3.121-1")
    monkeypatch.setattr(gtkwave_mac, "precheck",
                        lambda **k: {"ok": False, "need": "display", "error": "XQuartz…",
                                     "action": "restart-xquartz", "engine": "docker"})
    dump = tmp_path / "dump.vcd"
    dump.write_text("$enddefinitions $end\n")
    spawned = []
    monkeypatch.setattr(desktop, "spawn_viewer", lambda *a, **k: spawned.append(a) or {"id": 1, "log": ""})
    r = desktop.open_in_tool("gtkwave", dump)
    assert r == {"ok": False, "need": "display", "error": "XQuartz…", "action": "restart-xquartz"}
    assert not spawned


def test_gtkwave_install_routes_to_the_macos_path(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_install_gtkwave_macos", lambda key: {"ok": True, "via": key})
    # Routed on every Mac, with or without brew.
    for brew in ("/usr/local/bin/brew", None):
        monkeypatch.setattr(installer, "_brew_path", lambda b=brew: b)
        assert installer.install_tool("gtkwave") == {"ok": True, "via": "gtkwave"}


def test_gtkwave_readiness_line_is_plain_words(monkeypatch):
    from lanex.controller import gtkwave_mac, provisioning

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(gtkwave_mac, "status", lambda: {
        "ready": False, "path": None, "legacy": "/usr/local/bin/gtkwave",
        "message": gtkwave_mac.BROKEN_MESSAGE})
    probe = provisioning._gtkwave_darwin_probe()
    assert probe["ready"] is False
    assert probe["missing"] == [gtkwave_mac.BROKEN_MESSAGE]
    assert "brew install gtkwave" not in gtkwave_mac.BROKEN_MESSAGE
    assert "Tools tab" in gtkwave_mac.BROKEN_MESSAGE


def test_gtkwave_container_readiness_needs_no_running_docker(monkeypatch):
    from lanex.controller import gtkwave_mac, provisioning

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(gtkwave_mac, "status", lambda: {
        "ready": True, "path": "/h/tools/gtkwave/bin/gtkwave", "legacy": None, "message": "",
        "container": True, "version": "GTKWave 3.3.121-1"})
    monkeypatch.setattr(provisioning, "_command_probe",
                        lambda argv, **k: (_ for _ in ()).throw(AssertionError("ran a command")))
    probe = provisioning._gtkwave_darwin_probe()
    assert probe["ready"] is True and probe["detail"] == "GTKWave 3.3.121-1"


def test_gtkwave_tools_tab_row_uses_the_shared_check(monkeypatch):
    from lanex.controller import gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(gtkwave_mac, "status", lambda: {
        "ready": False, "path": None, "legacy": "/usr/local/bin/gtkwave",
        "message": gtkwave_mac.BROKEN_MESSAGE})
    # What the generic probe says about the Perl launcher: "installed", with an error.
    info = {"installed": True, "path": "/usr/local/bin/gtkwave", "version": "",
            "error": "exit code 2"}
    out = tools_mod._gtkwave_darwin_info(info)
    assert out["installed"] is False and out["error"] == gtkwave_mac.BROKEN_MESSAGE
    # The container's version is the one read at setup (no container started).
    monkeypatch.setattr(gtkwave_mac, "status", lambda: {
        "ready": True, "path": "/h/tools/gtkwave/bin/gtkwave", "legacy": None, "message": "",
        "container": True, "version": "GTKWave 3.3.121-1"})
    out = tools_mod._gtkwave_darwin_info({"installed": False, "path": "", "version": "", "error": ""})
    assert out["installed"] is True and out["version"] == "GTKWave 3.3.121-1"


def test_install_script_runs_no_dead_brew_gtkwave_command():
    # Homebrew has no GTKWave formula or cask: any brew command for it fails.
    script = (Path(__file__).resolve().parents[2] / "scripts" / "install.sh").read_text(encoding="utf-8")
    assert "brew install gtkwave" not in script
    assert "brew link --overwrite gtkwave" not in script
    assert "install --cask gtkwave" not in script
    body = script[script.index("brew_stage() {"):]
    body = body[:body.index("\n}\n")]
    # The plain path (nothing chosen) says where GTKWave comes from.
    assert 'has_word "$CH_NATIVE" gtkwave' in body and "Tools tab" in body


def test_x11_flags_podman_uses_containers_host_alias(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert "DISPLAY=host.containers.internal:0" in container_tools._x11_flags("podman")
    assert "DISPLAY=host.docker.internal:0" in container_tools._x11_flags("docker")
    # Default stays the docker spelling (Docker Desktop).
    assert "DISPLAY=host.docker.internal:0" in container_tools._x11_flags()


# ------------------------------------------------------------ PATH shim ----

def test_ensure_darwin_path_appends_only_missing_existing_dirs(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(platform_env.os.path, "isdir",
                        lambda d: d in ("/opt/homebrew/bin", "/usr/local/bin"))
    platform_env.ensure_darwin_path()
    import os
    parts = os.environ["PATH"].split(":")
    # Appended (never prepended) so the user's own PATH order wins.
    assert parts[:2] == ["/usr/bin", "/bin"]
    assert "/opt/homebrew/bin" in parts and "/usr/local/bin" in parts
    before = os.environ["PATH"]
    platform_env.ensure_darwin_path()   # idempotent
    assert os.environ["PATH"] == before


def test_ensure_darwin_path_noop_off_macos(monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin")
    platform_env.ensure_darwin_path()   # test env is linux — must not touch PATH
    import os
    assert os.environ["PATH"] == "/usr/bin"


def test_brew_path_probes_fixed_prefixes(monkeypatch):
    monkeypatch.setattr(platform_env, "usable_which", lambda n, path=None: None)
    monkeypatch.setattr(installer.os, "access",
                        lambda p, m: p == "/opt/homebrew/bin/brew")
    assert installer._brew_path() == "/opt/homebrew/bin/brew"


def test_resolve_user_bin_finds_klayout_app_bundle(monkeypatch):
    # The brew cask / official .dmg install KLayout as an .app bundle with no
    # CLI on PATH — the Tools tab showed it "missing" while plainly installed.
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform_env, "usable_which", lambda n, path=None: None)
    monkeypatch.setattr(platform_env, "user_bin_dirs", lambda: [])
    app_bin = "/Applications/klayout.app/Contents/MacOS/klayout"
    monkeypatch.setattr(platform_env.os.path, "isfile", lambda p: p == app_bin)
    monkeypatch.setattr(platform_env.os, "access", lambda p, m: p == app_bin)
    assert platform_env.resolve_user_bin("klayout") == app_bin
    # No fabricated hits for tools without a known bundle.
    assert platform_env.resolve_user_bin("magic") is None


# ------------------------------ bug 1: sudo-in-cask needs a GUI askpass ----

def test_ensure_darwin_path_adds_docker_app_bin(monkeypatch):
    # docker-credential-desktop lives inside Docker.app; without its bin dir on
    # PATH `docker pull` dies "docker-credential-desktop: executable file not
    # found in $PATH" even with Docker Desktop installed.
    docker_bin = "/Applications/Docker.app/Contents/Resources/bin"
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setattr(platform_env.os.path, "isdir", lambda d: d == docker_bin)
    platform_env.ensure_darwin_path()
    assert docker_bin in os.environ["PATH"].split(":")


def test_darwin_askpass_helper_is_runnable_osascript(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform_env, "home", lambda: tmp_path)
    p = installer._darwin_askpass_path()
    assert p is not None
    script = Path(p)
    assert script.is_file() and os.access(p, os.X_OK)
    body = script.read_text()
    assert body.startswith("#!/bin/sh")
    assert "osascript" in body and "with hidden answer" in body


def test_darwin_askpass_none_off_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert installer._darwin_askpass_path() is None


def test_install_env_sets_sudo_askpass_on_macos(monkeypatch, tmp_path):
    # Homebrew adds `sudo -A` (graphical prompt) only when SUDO_ASKPASS is set —
    # that's what makes the docker-desktop cask installable with no terminal.
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform_env, "home", lambda: tmp_path)
    env = installer._install_env()
    assert env.get("SUDO_ASKPASS", "").endswith("askpass.sh")
    assert os.path.isfile(env["SUDO_ASKPASS"])


def test_install_env_no_askpass_off_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert "SUDO_ASKPASS" not in installer._install_env()


def test_docker_install_announces_password_dialog(monkeypatch):
    # The user must be told a macOS password dialog is coming (it's not obvious).
    events = []
    monkeypatch.setattr(installer, "_emit",
                        lambda kind, payload: events.append((kind, payload)))
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer, "_run_argv",
                        lambda *a, **k: {"ok": True, "rc": 0, "output": []})
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "start_engine", lambda engine, **kw: {"ok": True})
    installer._install_engine_macos("docker")
    msgs = [p.get("message", "") for _, p in events]
    assert any("password dialog" in m for m in msgs)
    assert any(p.get("needs_password") for _, p in events)


# ---------------- bug 2: pull past a broken Docker credential helper ----

def test_docker_cred_helper_error_detected():
    real = ('error getting credentials - err: exec: "docker-credential-desktop": '
            "executable file not found in $PATH, out: ``")
    assert installer._docker_cred_helper_error(real) is True
    assert installer._docker_cred_helper_error("no space left on device") is False
    assert installer._docker_cred_helper_error("") is False


def test_no_creds_docker_env_strips_credstore(monkeypatch, tmp_path):
    home = tmp_path / "lanexhome"
    docker_cfg = tmp_path / "dot-docker"
    docker_cfg.mkdir()
    (docker_cfg / "config.json").write_text(json.dumps({
        "credsStore": "desktop",
        "credHelpers": {"ghcr.io": "desktop"},
        "proxies": {"default": {"httpProxy": "http://x"}},
    }))
    monkeypatch.setattr(platform_env, "home", lambda: home)
    monkeypatch.setattr(os.path, "expanduser",
                        lambda p: str(docker_cfg / "config.json")
                        if p == "~/.docker/config.json" else p)
    env = installer._no_creds_docker_env()
    cfg_path = Path(env["DOCKER_CONFIG"]) / "config.json"
    data = json.loads(cfg_path.read_text())
    assert "credsStore" not in data and "credHelpers" not in data
    # Unrelated settings survive so a proxied setup still works.
    assert data.get("proxies", {}).get("default", {}).get("httpProxy") == "http://x"


def test_pull_retries_without_credential_helper(monkeypatch):
    calls = []

    def fake_run_argv(argv, *, label="", key="", timeout_s=None, env_extra=None, **_kw):
        calls.append({"argv": list(argv), "env_extra": env_extra})
        if len(calls) == 1:
            return {"ok": False, "rc": 1, "output": [
                'error getting credentials - err: exec: '
                '"docker-credential-desktop": executable file not found in $PATH']}
        return {"ok": True, "rc": 0, "output": ["Status: Downloaded"]}

    class _SyncThread:
        def __init__(self, target=None, **kw):
            self._t = target

        def start(self):
            if self._t:
                self._t()

    monkeypatch.setattr(installer.shutil, "which",
                        lambda n: "/x/docker" if n == "docker" else None)
    monkeypatch.setattr(tools_mod, "resolve_engine",
                        lambda: {"ready": True, "engine": "docker"})
    monkeypatch.setattr(installer, "_run_argv", fake_run_argv)
    monkeypatch.setattr(installer, "_begin_job", lambda key: True)
    monkeypatch.setattr(installer, "_end_job", lambda key: None)
    monkeypatch.setattr(installer, "_no_creds_docker_env",
                        lambda: {"DOCKER_CONFIG": "/tmp/nocreds"})
    monkeypatch.setattr(installer, "record_image_digest",
                        lambda *a, **k: "sha256:deadbeef")
    monkeypatch.setattr(installer.threading, "Thread", _SyncThread)

    res = installer.pull_image()
    assert res["ok"] is True
    assert len(calls) == 2               # first pull failed, retried
    assert calls[0]["env_extra"] is None
    assert calls[1]["env_extra"] == {"DOCKER_CONFIG": "/tmp/nocreds"}


# ============================ round 63: engine lifecycle =====================
# The user's live failures: (1) docker INSTALLED but the daemon dead
# (`cannot connect to unix:///Users/…/.docker/run/docker.sock`) with only
# Linux remedies offered; (2) "Remove docker" → "No uninstall method
# succeeded"; (3) podman "no bottle available" was a dead end; (4) the
# credential-less pull retry could lose the CLI context store.


# ------------------------------------------------ arch-specific asset URLs --

def test_without_brew_macos_engines_go_to_the_vendor_page(monkeypatch):
    # Audit G24: LanEx no longer downloads Docker.dmg or the podman .pkg and
    # installs it unchecked, and never runs Docker's installer with
    # --accept-license. Without Homebrew the person gets the vendor's page.
    ran = []
    monkeypatch.setattr(installer, "_macos_version", lambda: (14, 5))
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: ran.append(list(argv)) or {"ok": True, "rc": 0})
    monkeypatch.setattr(installer, "_emit", lambda *a, **k: None)
    d = installer._install_docker_dmg_darwin("docker")
    p = installer._install_podman_pkg_darwin("podman")
    assert ran == []                       # nothing downloaded or installed
    assert d["ok"] is False and d["manual"] is True
    assert d["url"].startswith("https://docs.docker.com/")
    assert d["terms_url"].startswith("https://www.docker.com/legal/")
    assert "accept" in d["guidance"] and "yourself" not in d["url"]
    assert p["ok"] is False and p["manual"] is True and p["url"].startswith("https://podman.io/")
    assert installer._docker_dmg_url() == d["url"] and installer._podman_pkg_url() == p["url"]
    src = Path(installer.__file__).read_text(encoding="utf-8")
    assert '"--accept-license"' not in src
    assert "curl -fsSL https://get.docker.com" not in src


# ------------------------------------------- sudo -A escalation on macOS ----

def test_escalate_argv_uses_askpass_dialog_on_macos(monkeypatch, tmp_path):
    # App-window launch: no terminal, no pkexec on macOS — but the askpass
    # helper exists, so a root step becomes `sudo -A …` (native dialog).
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform_env, "has_controlling_tty", lambda: False)
    monkeypatch.setattr(platform_env, "home", lambda: tmp_path)
    res = installer._escalate_argv(["sudo", "installer", "-pkg", "/x.pkg", "-target", "/"])
    assert res is not None
    argv, inherit_tty = res
    assert argv[:2] == ["sudo", "-A"]
    assert argv[2:] == ["installer", "-pkg", "/x.pkg", "-target", "/"]
    assert inherit_tty is False


# --------------------------------------------- start_engine (the real fix) --

def test_start_engine_darwin_opens_docker_app_and_waits(monkeypatch):
    popens = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_docker_app_path", lambda: "/Applications/Docker.app")
    monkeypatch.setattr(installer.shutil, "which",
                        lambda n: "/x/docker" if n == "docker" else None)
    # dead at first probe, alive once the app was opened
    seq = iter([False, True])
    monkeypatch.setattr(installer, "_fresh_engine_usable",
                        lambda engine: next(seq, True))
    monkeypatch.setattr(installer, "_wait_engine_ready",
                        lambda engine, key, **kw: True)
    monkeypatch.setattr(installer.subprocess, "Popen",
                        lambda argv, **kw: popens.append(list(argv)))
    res = installer.start_engine("docker")
    assert res["ok"] is True
    assert popens == [["open", "/Applications/Docker.app"]]


def test_start_engine_darwin_podman_boots_machine(monkeypatch):
    machine = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.shutil, "which",
                        lambda n: "/x/podman" if n == "podman" else None)
    monkeypatch.setattr(installer, "_fresh_engine_usable", lambda engine: False)
    monkeypatch.setattr(installer, "_setup_podman_machine",
                        lambda key: machine.append(key))
    monkeypatch.setattr(installer, "_wait_engine_ready",
                        lambda engine, key, **kw: True)
    res = installer.start_engine("podman")
    assert res["ok"] is True and machine


def test_start_engine_noop_when_already_usable(monkeypatch):
    monkeypatch.setattr(installer.shutil, "which", lambda n: "/x/docker")
    monkeypatch.setattr(installer, "_fresh_engine_usable", lambda engine: True)
    res = installer.start_engine("docker")
    assert res["ok"] is True and res.get("already") is True


def test_start_engine_rejects_unknown_and_missing(monkeypatch):
    assert installer.start_engine("qemu")["ok"] is False
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.shutil, "which", lambda n: None)
    monkeypatch.setattr(installer, "_podman_path", lambda: None)
    monkeypatch.setattr(installer, "_docker_app_path", lambda: None)
    res = installer.start_engine("docker")
    assert res["ok"] is False and "Install" in res["reason"]


def test_start_engine_linux_uses_systemctl(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(installer.shutil, "which", lambda n: "/x/docker")
    monkeypatch.setattr(installer, "_fresh_engine_usable", lambda engine: False)
    monkeypatch.setattr(installer, "_check_cmd", lambda name: name == "systemctl")
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: calls.append(list(argv)) or {"ok": True, "rc": 0})
    monkeypatch.setattr(installer, "_wait_engine_ready",
                        lambda engine, key, **kw: True)
    res = installer.start_engine("docker")
    assert res["ok"] is True
    assert calls == [["sudo", "systemctl", "enable", "--now", "docker"]]


# ------------------------------------------ pull auto-starts a dead engine --

def test_pull_image_starts_dead_engine_on_darwin_then_pulls(monkeypatch):
    calls = []
    started = []

    class _SyncThread:
        def __init__(self, target=None, **kw):
            self._t = target

        def start(self):
            if self._t:
                self._t()

    resolutions = iter([
        {"ready": False, "engine": None, "sg_wrap": False},   # preflight: dead
        {"ready": True, "engine": "docker", "sg_wrap": False},  # after start
    ])
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.shutil, "which",
                        lambda n: "/x/docker" if n == "docker" else None)
    monkeypatch.setattr(tools_mod, "resolve_engine", lambda: next(resolutions))
    monkeypatch.setattr(installer, "start_engine",
                        lambda engine, **kw: started.append(engine) or {"ok": True})
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: calls.append(list(argv))
                        or {"ok": True, "rc": 0, "output": []})
    monkeypatch.setattr(installer, "_begin_job", lambda key: True)
    monkeypatch.setattr(installer, "_end_job", lambda key: None)
    monkeypatch.setattr(installer, "_is_cancelled", lambda key: False)
    monkeypatch.setattr(installer, "record_image_digest", lambda *a, **k: None)
    monkeypatch.setattr(installer.threading, "Thread", _SyncThread)
    res = installer.pull_image()
    assert res["ok"] is True
    assert started == ["docker"]
    assert calls and calls[0][:2] == ["docker", "pull"]


def test_pull_image_fails_fast_with_platform_remedy_on_linux(monkeypatch):
    # Off macOS a start needs sudo — pull must NOT silently escalate; it fails
    # fast pointing at the runtime card's one-click fixes.
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(installer.shutil, "which",
                        lambda n: "/x/docker" if n == "docker" else None)
    monkeypatch.setattr(tools_mod, "resolve_engine",
                        lambda: {"ready": False, "engine": None})
    res = installer.pull_image()
    assert res["ok"] is False
    assert "Start the Docker daemon" in res["guidance"]


# --------------------------------------------- engine removal on macOS ------

def test_uninstall_docker_macos_brew_cask(monkeypatch):
    argvs = []

    class _Probe:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    # brew list --cask docker-desktop → managed by brew; osascript quit is fine.
    monkeypatch.setattr(installer.subprocess, "run",
                        lambda argv, **kw: _Probe(0))
    monkeypatch.setattr(installer.time, "sleep", lambda s: None)
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: argvs.append(list(argv)) or {"ok": True, "rc": 0})
    res = installer.uninstall_tool("docker")
    assert res["ok"] is True and "cask" in res["method"]
    assert ["/usr/local/bin/brew", "uninstall", "--cask", "docker-desktop"] in argvs


def test_uninstall_docker_macos_bundled_uninstaller(monkeypatch, tmp_path):
    # Not brew-managed → Docker.app's own uninstall CLI.
    app = tmp_path / "Docker.app"
    unins = app / "Contents" / "MacOS" / "uninstall"
    unins.parent.mkdir(parents=True)
    unins.write_text("#!/bin/sh\n")
    unins.chmod(0o755)
    argvs = []

    class _Probe:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer.subprocess, "run",
                        lambda argv, **kw: _Probe(1))   # cask NOT managed by brew
    monkeypatch.setattr(installer.time, "sleep", lambda s: None)
    monkeypatch.setattr(installer, "_docker_app_path", lambda: str(app))
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: argvs.append(list(argv)) or {"ok": True, "rc": 0})
    res = installer._uninstall_engine_macos("docker")
    assert res["ok"] is True and "bundled" in res["method"]
    assert [str(unins)] in argvs


def test_uninstall_podman_macos_removes_machine_first(monkeypatch):
    argvs = []

    class _Probe:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    monkeypatch.setattr(installer, "_podman_path", lambda: "/opt/homebrew/bin/podman")
    monkeypatch.setattr(installer.subprocess, "run",
                        lambda argv, **kw: _Probe(0))   # brew list podman → managed
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: argvs.append(list(argv)) or {"ok": True, "rc": 0})
    res = installer._uninstall_engine_macos("podman")
    assert res["ok"] is True
    # VM torn down BEFORE the binary goes (after that nothing can).
    assert argvs[0][-3:] == ["machine", "rm", "-f"]
    assert ["/usr/local/bin/brew", "uninstall", "podman"] in argvs


# ------------------------------ no-creds retry keeps the CLI context store --

def test_no_creds_docker_env_preserves_contexts(monkeypatch, tmp_path):
    # Docker Desktop's config says `currentContext: desktop-linux`; the context
    # METADATA lives in ~/.docker/contexts. An isolated DOCKER_CONFIG without
    # that store would die "context 'desktop-linux' does not exist".
    home = tmp_path / "lanexhome"
    dot_docker = tmp_path / "dot-docker"
    meta = dot_docker / "contexts" / "meta" / "abc123"
    meta.mkdir(parents=True)
    (meta / "meta.json").write_text('{"Name":"desktop-linux"}')
    (dot_docker / "config.json").write_text(json.dumps(
        {"credsStore": "desktop", "currentContext": "desktop-linux"}))
    monkeypatch.setattr(platform_env, "home", lambda: home)
    real_expand = os.path.expanduser

    def fake_expand(p):
        if p == "~/.docker/config.json":
            return str(dot_docker / "config.json")
        if p == "~/.docker/contexts":
            return str(dot_docker / "contexts")
        return real_expand(p)

    monkeypatch.setattr(os.path, "expanduser", fake_expand)
    env = installer._no_creds_docker_env()
    cfg_dir = Path(env["DOCKER_CONFIG"])
    data = json.loads((cfg_dir / "config.json").read_text())
    assert "credsStore" not in data
    assert data.get("currentContext") == "desktop-linux"
    assert (cfg_dir / "contexts" / "meta" / "abc123" / "meta.json").is_file()


# ----------------------------------------- status payload names the world ---

def test_container_engine_reports_platform():
    from lanex.controller import tools as t

    info = t.container_engine()
    assert info.get("platform") in ("linux", "darwin", "win32", "wsl")
    assert "app_present" in info.get("docker", {})


# ----------------------- engine removal on Linux (symmetric audit fix) ------

def test_uninstall_docker_linux_tries_docker_ce_then_docker_io(monkeypatch):
    # Our own Linux install path (get.docker.com) installs docker-ce, distro
    # repos install docker.io — removal must try both or it always "fails".
    argvs = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(installer, "detect_environment",
                        lambda: {"apt": True, "pip": False, "pip3": False,
                                 "brew": False, "conda": False})
    monkeypatch.setattr(installer, "_check_cmd", lambda name: False)
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: argvs.append(list(argv))
                        or {"ok": len(argvs) > 1, "rc": 0 if len(argvs) > 1 else 1})
    res = installer.uninstall_tool("docker")
    assert res["ok"] is True
    assert "docker-ce" in argvs[0]
    assert "docker.io" in argvs[1]


def test_uninstall_docker_fedora_uses_dnf(monkeypatch):
    argvs = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(installer, "detect_environment",
                        lambda: {"apt": False, "pip": False, "pip3": False,
                                 "brew": False, "conda": False})
    monkeypatch.setattr(installer, "_check_cmd", lambda name: name == "dnf")
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: argvs.append(list(argv)) or {"ok": True, "rc": 0})
    res = installer.uninstall_tool("docker")
    assert res["ok"] is True
    assert argvs[0][:4] == ["sudo", "dnf", "remove", "-y"]


# ==================== round 64: arch truth + macOS version floor =============


class _Sysctl:
    def __init__(self, stdout, rc=0):
        self.stdout = stdout
        self.returncode = rc


def test_mac_arch_trusts_the_chip_over_a_rosetta_python(monkeypatch):
    # x86_64 Python on an M-series Mac (Intel Homebrew migrated over): machine()
    # says x86_64 but the CHIP is arm64 — an amd64 Docker Desktop can't run there.
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(installer.subprocess, "run",
                        lambda argv, **kw: _Sysctl("1\n"))
    assert installer._mac_arch() == "arm64"


def test_mac_arch_intel_falls_back_to_machine(monkeypatch):
    # On Intel the sysctl key doesn't exist (non-zero exit) → machine() decides.
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(installer.subprocess, "run",
                        lambda argv, **kw: _Sysctl("", rc=1))
    assert installer._mac_arch() == "amd64"


def test_macos_version_parses_major_minor(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(installer.platform, "mac_ver",
                        lambda: ("12.7.4", ("", "", ""), "x86_64"))
    assert installer._macos_version() == (12, 7)


def test_macos_version_unknown_off_darwin():
    assert installer._macos_version() == ()


def test_engine_install_blocked_on_old_macos_before_any_download(monkeypatch):
    # macOS 12: latest Docker Desktop / podman 5 can't launch — the guard must
    # fire BEFORE brew/curl (no doomed multi-GB download) with the real options.
    ran = []
    monkeypatch.setattr(installer, "_macos_version", lambda: (12, 7))
    monkeypatch.setattr(installer, "_run_argv",
                        lambda argv, **kw: ran.append(list(argv)) or {"ok": True, "rc": 0})
    monkeypatch.setattr(installer, "_brew_path", lambda: "/usr/local/bin/brew")
    for key in ("docker", "podman"):
        res = installer._install_engine_macos(key)
        assert res["ok"] is False
        assert "macOS 13" in res["guidance"]
        assert "release-notes" in res["guidance"] or "podman.io" in res["guidance"]
    assert ran == []   # nothing downloaded, nothing installed
    # The direct fallbacks refuse too (they're reachable on their own).
    assert installer._install_docker_dmg_darwin("docker")["ok"] is False
    assert installer._install_podman_pkg_darwin("podman")["ok"] is False
    assert ran == []


def test_engine_install_fails_open_when_version_unknown(monkeypatch):
    # A version-probe hiccup must NOT block a healthy system.
    called = []
    monkeypatch.setattr(installer, "_macos_version", lambda: ())
    monkeypatch.setattr(installer, "_brew_path", lambda: None)
    monkeypatch.setattr(installer, "_install_docker_dmg_darwin",
                        lambda key: called.append(key) or {"ok": True})
    assert installer._install_engine_macos("docker")["ok"] is True
    assert called == ["docker"]


def test_gtkwave_launch_explains_the_broken_old_app(monkeypatch, tmp_path):
    from lanex.controller import desktop, gtkwave_mac

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(gtkwave_mac, "resolve", lambda: None)
    monkeypatch.setattr(gtkwave_mac, "status", lambda: {
        "ready": False, "path": None, "legacy": "/usr/local/bin/gtkwave",
        "message": gtkwave_mac.BROKEN_MESSAGE})
    dump = tmp_path / "sim.vcd"
    dump.write_text("$end\n", encoding="utf-8")
    res = desktop.open_in_tool("gtkwave", dump, use_tech=False)
    assert res["ok"] is False and res["error"] == gtkwave_mac.BROKEN_MESSAGE
