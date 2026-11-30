# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License").
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0

"""Regression tests for the round-3 UX-fix batch (the six reported issues + scan).

All pure (no EDA tools / PDK / Docker needed) so they run anywhere CI does.
"""
from __future__ import annotations


# --- #4: desktop viewers launch with the PDK tech files (Magic blank-window fix)

def test_magic_argv_injects_magicrc():
    from lanex.controller import desktop
    # With a magicrc + use_tech, Magic must be launched with -rcfile so it reads
    # GDS layers (bare `magic <gds>` falls back to the 'minimum' tech → empty).
    argv = desktop._build_argv("magic", "magic", "/x.gds", {"magicrc": "/pdk/sky130A.magicrc"}, True)
    assert argv == ["magic", "-rcfile", "/pdk/sky130A.magicrc", "/x.gds"]
    # use_tech=False → the tool's default view (lets the user choose).
    assert desktop._build_argv("magic", "magic", "/x.gds", {"magicrc": "/p"}, False) == ["magic", "/x.gds"]
    # Without a magicrc at all, fall back to the bare invocation.
    assert desktop._build_argv("magic", "magic", "/x.gds", {}, True) == ["magic", "/x.gds"]


def test_klayout_argv_uses_layer_props_when_present():
    from lanex.controller import desktop
    argv = desktop._build_argv("klayout", "klayout", "/x.gds", {"klayout_lyp": "/pdk/sky130A.lyp"}, True)
    assert argv[:3] == ["klayout", "-l", "/pdk/sky130A.lyp"]
    assert desktop._build_argv("klayout", "klayout", "/x.gds", {"klayout_lyp": "/p"}, False) == ["klayout", "/x.gds"]
    assert desktop._build_argv("klayout", "klayout", "/x.gds", {}, True) == ["klayout", "/x.gds"]


def test_desktop_tools_no_longer_include_gds3d():
    from lanex.controller import desktop
    tools = {t["key"]: t for t in desktop.available_tools()}
    # GDS3D was dropped (2026-12-01): the Layout tab draws the 3D view itself.
    assert "gds3d" not in tools
    assert tools["magic"]["kind"] == "2D"
    # 'available' is just a which() probe — boolean either way, never raises.
    assert isinstance(tools["magic"]["available"], bool)
    assert desktop.open_in_tool("gds3d", __file__)["ok"] is False


def test_pdk_tech_files_never_raises_without_pdk():
    from lanex.controller import desktop
    out = desktop._pdk_tech_files(None, None)
    assert out == {"magicrc": None, "klayout_lyp": None, "root": None}


# --- GDS3D is no longer installed; an old page or script asking gets one line -

def test_retired_gds3d_install_and_remove_answer_plainly():
    from lanex.controller import installer
    for res in (installer.install_tool("gds3d"), installer.uninstall_tool("gds3d")):
        assert res["ok"] is False and res["retired"] is True
        assert "Layout tab" in res["reason"]
    # Nothing was started, so nothing is left "in progress".
    assert not installer.is_in_progress("gds3d")


# --- #3: run-vs-run compare exposes a key-config block ------------------------

def test_compare_runs_has_key_config_block():
    from lanex.controller import history
    # Even with no runs, the shape must include key_config (empty dict), so the
    # frontend can always render the section.
    out = history.compare_runs([])
    assert "key_config" in out and isinstance(out["key_config"], dict)
    assert history._KEY_CONFIG_VARS  # curated, non-empty


# --- #3: non-finite metrics are genuine (presentation only) -------------------

def test_key_config_vars_are_strings():
    from lanex.controller import history
    assert all(isinstance(v, str) for v in history._KEY_CONFIG_VARS)
