# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
"""Round 27 — WSL GL foolproofing (software GL).

Host GL tools (KLayout, the OpenROAD GUI) open on WSL without the user having
to run ``wsl --shutdown`` by hand. (The legacy X11 fonts half of this round
was for GDS3D, dropped on 2026-12-01.)
"""
from __future__ import annotations

from lanex.controller import platform_env


# --- Fix A: force software GL under WSL so a stale WSLg vGPU can't deadlock GL --

def test_wsl_gl_env_forces_software_gl_under_wsl(monkeypatch):
    monkeypatch.setattr(platform_env, "is_wsl", lambda: True)
    monkeypatch.delenv("LIBRELANE_GUI_WSL_HW_GL", raising=False)
    env = platform_env.wsl_gl_env({"PATH": "/usr/bin"})
    assert env["LIBGL_ALWAYS_SOFTWARE"] == "1"
    assert env["GALLIUM_DRIVER"] == "llvmpipe"
    assert env["PATH"] == "/usr/bin"          # base preserved


def test_wsl_gl_env_noop_off_wsl(monkeypatch):
    monkeypatch.setattr(platform_env, "is_wsl", lambda: False)
    env = platform_env.wsl_gl_env({"PATH": "/usr/bin"})
    assert "LIBGL_ALWAYS_SOFTWARE" not in env
    assert env == {"PATH": "/usr/bin"}


def test_wsl_gl_env_opt_out(monkeypatch):
    monkeypatch.setattr(platform_env, "is_wsl", lambda: True)
    monkeypatch.setenv("LIBRELANE_GUI_WSL_HW_GL", "1")
    assert "LIBGL_ALWAYS_SOFTWARE" not in platform_env.wsl_gl_env({})


def test_wsl_gl_env_respects_caller_override(monkeypatch):
    monkeypatch.setattr(platform_env, "is_wsl", lambda: True)
    monkeypatch.delenv("LIBRELANE_GUI_WSL_HW_GL", raising=False)
    env = platform_env.wsl_gl_env({"LIBGL_ALWAYS_SOFTWARE": "0"})
    assert env["LIBGL_ALWAYS_SOFTWARE"] == "0"   # setdefault doesn't clobber


def test_wsl_remediation_mentions_shutdown():
    txt = platform_env.wsl_gl_remediation()
    assert "wsl --shutdown" in txt and "wsl --update" in txt

