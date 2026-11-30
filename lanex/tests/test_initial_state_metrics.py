# Copyright 2026 LanEx Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
"""A metrics-only state never goes through ``-i``, so lint metrics survive.

LibreLane 3.0.4 starts a flow with ``with_initial_state or State()``, and a
State with no design files (the one the lint steps leave) counts as empty, so
``-i`` with it lost design__lint_*__count and design__inferred_latch__count
from every step-by-step run. The Differential gate (native vs toolwise) caught
it on 1 Dec 2026.
"""
from __future__ import annotations

import json
from pathlib import Path

from lanex.controller.container_run import build_dockerized_argv, state_has_design_files

_LINT_METRICS = {"design__lint_error__count": 0, "design__lint_warning__count": 0}


def _state(path: Path, views: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**views, "metrics": _LINT_METRICS}), encoding="utf-8")
    return path


def _argv(design: Path, initial_state: str) -> list:
    (design / "config.yaml").write_text("DESIGN_NAME: spm\n", encoding="utf-8")
    return build_dockerized_argv(
        config_file=str(design / "config.yaml"), design_dir=design, flow="Classic",
        pdk="sky130A", scl="sky130_fd_sc_hd", pdk_root=str(design / ".pdk"), tag="t",
        frm="Checker.LintErrors", to="Checker.LintErrors", initial_state=initial_state)


def test_metrics_only_state_is_recognised(tmp_path: Path) -> None:
    lint = _state(tmp_path / "01-verilator-lint" / "state_out.json", {"nl": None, "def": None})
    synth = _state(tmp_path / "06-yosys-synthesis" / "state_out.json", {"nl": "/x/spm.nl.v"})
    assert state_has_design_files(str(lint)) is False
    assert state_has_design_files(str(synth)) is True
    assert state_has_design_files(str(tmp_path / "missing.json")) is None


def test_metrics_only_state_is_not_passed_with_dash_i(tmp_path: Path) -> None:
    lint = _state(tmp_path / "runs" / "t" / "01-verilator-lint" / "state_out.json", {})
    argv = _argv(tmp_path, str(lint))
    assert "-i" not in argv, argv


def test_state_with_design_files_is_passed_with_dash_i(tmp_path: Path) -> None:
    synth = _state(tmp_path / "runs" / "t" / "06-yosys-synthesis" / "state_out.json",
                   {"nl": str(tmp_path / "spm.nl.v")})
    argv = _argv(tmp_path, str(synth))
    i = argv.index("-i")
    assert argv[i + 1].replace("\\", "/") == "runs/t/06-yosys-synthesis/state_out.json"


def test_unreadable_state_keeps_dash_i_so_librelane_reports_it(tmp_path: Path) -> None:
    argv = _argv(tmp_path, str(tmp_path / "runs" / "t" / "nope" / "state_out.json"))
    assert "-i" in argv


def test_copy_command_follows_the_same_rule(tmp_path: Path) -> None:
    """The Run menu's copy-paste command equals what LanEx launches."""
    from lanex.controller import manualcmd

    (tmp_path / "config.yaml").write_text("DESIGN_NAME: spm\n", encoding="utf-8")
    _state(tmp_path / "runs" / "t" / "01-verilator-lint" / "state_out.json", {})
    _state(tmp_path / "runs" / "t" / "06-yosys-synthesis" / "state_out.json", {"nl": "/x/spm.nl.v"})
    lint = manualcmd.cli_command_for(design_dir=str(tmp_path), config_file=str(tmp_path / "config.yaml"),
                                     tag="t", initial_state="runs/t/01-verilator-lint/state_out.json")
    synth = manualcmd.cli_command_for(design_dir=str(tmp_path), config_file=str(tmp_path / "config.yaml"),
                                      tag="t", initial_state="runs/t/06-yosys-synthesis/state_out.json")
    assert " -i " not in lint["container"]
    assert "-i runs/t/06-yosys-synthesis/state_out.json" in synth["container"]
