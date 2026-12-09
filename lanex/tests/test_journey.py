"""Guided-journey units: Verilog extraction, diagrams, harness, layout DRC, level gates."""

import json
from pathlib import Path

import pytest

from lanex.controller.journey import diagrams, fabpack, layoutedit, service, symbols, testbench, verilog
from lanex.controller.journey import simulate as simmod


RTL = """
Here is the design you asked for.

module inv(input a, output y);
  assign y = ~a;
endmodule

module top(input clk, input rst_n, input a, output y);
  inv u0 (.a(a), .y(y));
endmodule
"""


def test_extract_and_top():
    src = verilog.extract_verilog(RTL)
    assert "Here is" not in src
    mods = verilog.parse_modules(src)
    assert [m["name"] for m in mods] == ["inv", "top"]
    assert verilog.top_module(mods) == "top"
    assert any(p["name"] == "clk" for p in mods[1]["ports"])


def test_extract_rejects_prose():
    with pytest.raises(ValueError):
        verilog.extract_verilog("no hardware here")


def test_symbol_puts_clock_on_the_bottom():
    mods = verilog.parse_modules(verilog.extract_verilog(RTL))
    top = next(m for m in mods if m["name"] == "top")
    symbol = symbols.symbol_for(top)
    assert symbol["bottom"][0]["name"] == "clk"
    assert any(p["name"] == "y" for p in symbol["right"])
    assert "<svg" in symbol["svg"]


def test_testbench_dumps_vcd():
    mods = verilog.parse_modules(verilog.extract_verilog(RTL))
    tb = testbench.testbench_for(mods[0])
    assert "$dumpfile" in tb
    assert "inv_tb" in tb


def test_fsm_asm_petri_emit_modules():
    for doc in (diagrams.blank_fsm(), diagrams.blank_asm(), diagrams.blank_petri()):
        text = diagrams.emit(doc)
        assert text.strip().startswith("module ")
        assert "endmodule" in text


def test_harness_wrapper_and_zip(tmp_path: Path):
    ports = [
        {"name": "clk", "direction": "input"},
        {"name": "rst_n", "direction": "input"},
        {"name": "a", "direction": "input"},
        {"name": "y", "direction": "output"},
    ]
    assert any(t["id"] == "tinytapeout" for t in fabpack.targets_for("sky130A"))
    pack = fabpack.wrapper("tinytapeout", "counter", ports, "sky130A")
    assert pack["top"].startswith("tt_um_")
    assert "counter user" in pack["verilog"]
    written = fabpack.write_harness(tmp_path, "tinytapeout", "counter", ports, "sky130A", "runs/x/final/gds/a.gds")
    assert (tmp_path / written["zip"]).is_file()
    assert (tmp_path / "fabrication" / "tinytapeout" / "PINOUT.md").is_file()


def test_layout_pcell_and_logic():
    doc = layoutedit.blank()
    layoutedit.pcell_mosfet(doc, "nmos", 0, 0)
    assert any(b["layer"] == "poly" for b in doc["boxes"])
    assert layoutedit.cell_logic("sky130_fd_sc_hd__inv_1")["kind"] == "inverter"
    assert layoutedit.cell_logic("sky130_fd_sc_hd__fill_1") is None
    route = layoutedit.edge_route((0, 0), (4, 6))
    assert route[0] == (0, 0) and route[-1] == (4, 6) and len(route) == 3


def test_level_gate_requires_pdk_and_sim(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(simmod, "run_pair", lambda *a, **k: {"module": "inv", "ok": True, "log": "ok", "vcd": "$enddefinitions $end\n#0\n"})
    design = tmp_path / "chip"
    design.mkdir()
    with pytest.raises(ValueError):
        service.dispatch("connect", {"provider": "ollama"}, str(design))
    view = service.dispatch("select-pdk", {"pdk": "sky130A", "scl": "sky130_fd_sc_hd"}, str(design))
    assert view["unlocked"] == 2
    view = service.dispatch("connect", {"provider": "ollama"}, str(design))
    assert view["mcp"]["connected"] is True
    view = service.dispatch("commit-verilog", {"verilog": RTL}, str(design))
    assert (design / "src" / "top.v").is_file()
    assert (design / "verify" / "inv_tb.v").is_file()
    view = service.dispatch("simulate", {}, str(design))
    assert view["sim"]["ok"] is True
    assert view["unlocked"] == 4


def test_commit_refuses_without_a_project():
    with pytest.raises(ValueError):
        service.dispatch("commit-verilog", {"verilog": RTL}, None)


def test_missing_icarus(monkeypatch):
    monkeypatch.setattr(simmod.shutil, "which", lambda _name: None)
    out = simmod.run_pair(["a.v"], "module tb; endmodule\n", "a")
    assert out["ok"] is False
    assert "Icarus" in out["log"]


def test_config_written(tmp_path: Path):
    design = tmp_path / "d"
    design.mkdir()
    service.dispatch("select-pdk", {"pdk": "sky130A", "scl": "sky130_fd_sc_hd"}, str(design))
    service.dispatch("connect", {"provider": "ollama"}, str(design))
    service.dispatch("commit-verilog", {"verilog": "module only(input a, output y); assign y = a; endmodule\n"}, str(design))
    cfg = json.loads((design / "config.json").read_text(encoding="utf-8"))
    assert cfg["DESIGN_NAME"] == "only"
    assert cfg["PDK"] == "sky130A"
