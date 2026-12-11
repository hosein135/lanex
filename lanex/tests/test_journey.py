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


def test_cursor_key_connects_to_cursor_not_xai(tmp_path: Path, monkeypatch):
    """A crsr_ key is a Cursor key. Connect must call api.cursor.com, never api.x.ai."""
    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"items": [{
                "id": "grok-4.7",
                "displayName": "Grok 4.7",
                "parameters": [
                    {"id": "fast", "values": [{"value": "false"}, {"value": "true"}]},
                    {"id": "effort", "values": [{"value": "low"}, {"value": "xhigh"}]},
                ],
            }]}).encode()

    def urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        return Resp()

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    info = mcp.connect("cursor", "crsr_examplekey", "https://api.x.ai/v1")
    assert info["base"] == "https://api.cursor.com"
    assert seen["url"] == "https://api.cursor.com/v1/models"
    assert seen["auth"].startswith("Bearer ")
    saved = json.loads((tmp_path / "secrets.json").read_text(encoding="utf-8"))
    assert saved["cursor"]["base"] == "https://api.cursor.com"
    assert "x.ai" not in saved["cursor"]["base"]
    params = mcp._cursor_params(mcp._cursor_grok([{
        "id": "grok-4.7",
        "parameters": [
            {"id": "fast", "values": [{"value": "true"}, {"value": "false"}]},
            {"id": "effort", "values": [{"value": "xhigh"}, {"value": "high"}]},
        ],
    }]), "xhigh", True)
    assert {"id": "fast", "value": "true"} in params
    assert {"id": "effort", "value": "xhigh"} in params
    assert mcp._redact_key("rejected crsr_examplekey") == "rejected crsr_…"


def test_cursor_403_names_the_reason(tmp_path: Path, monkeypatch):
    import io
    from email.message import Message

    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")

    def urlopen(req, timeout=0):
        body = b'{"error":{"code":"plan_required","message":"Your account is on the free plan."}}'
        raise mcp.urllib.error.HTTPError(req.full_url, 403, "Forbidden", Message(), io.BytesIO(body))

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    with pytest.raises(mcp.CursorError) as caught:
        mcp.connect("cursor", "crsr_examplekey", "")
    text = str(caught.value)
    assert "free plan" in text
    assert "rejected this API key" not in text


def test_cursor_connects_when_model_list_is_forbidden(tmp_path: Path, monkeypatch):
    import io
    from email.message import Message

    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"apiKeyName":"lanex"}'

    def urlopen(req, timeout=0):
        if req.full_url.endswith("/v1/me"):
            return Resp()
        body = b'{"error":{"code":"permission_required","message":"Missing models permission."}}'
        raise mcp.urllib.error.HTTPError(req.full_url, 403, "Forbidden", Message(), io.BytesIO(body))

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    info = mcp.connect("cursor", "crsr_examplekey", "")
    assert info["connected"] is True
    assert info["base"] == "https://api.cursor.com"
    assert "grok-4.7" in info["models"]


def test_gemini_connects_with_an_ai_studio_key(tmp_path: Path, monkeypatch):
    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"models": [{
                "name": "models/gemini-2.5-flash",
                "supportedGenerationMethods": ["generateContent"],
            }]}).encode()

    def urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["key"] = req.get_header("X-goog-api-key")
        seen["auth"] = req.get_header("Authorization")
        return Resp()

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    info = mcp.connect("gemini", "AIzaexamplekey", "")
    assert info["connected"] is True
    assert info["base"] == "https://generativelanguage.googleapis.com/v1beta"
    assert seen["url"].startswith("https://generativelanguage.googleapis.com/v1beta/models")
    assert "key=AIzaexamplekey" in seen["url"]
    assert seen["key"] == "AIzaexamplekey"
    assert not seen["auth"]
    assert "gemini-3.1-pro-preview" in info["models"]
    assert mcp._gemini_thinking("gemini-3.1-pro-preview", "high") == {"thinkingLevel": "HIGH"}
    assert mcp._gemini_thinking("gemini-2.5-flash", "low") == {"thinkingBudget": 1024}
    reply = {
        "candidates": [{"content": {"parts": [
            {"thought": True, "text": "hidden"},
            {"text": "module inv(input a, output y); assign y = ~a; endmodule"},
        ]}}],
    }
    assert "module inv" in mcp._gemini_text(reply)
    assert "hidden" not in mcp._gemini_text(reply)


def test_sample_skips_ai_and_opens_simulation(tmp_path: Path, monkeypatch):
    design = tmp_path / "chip"
    design.mkdir()
    with pytest.raises(ValueError):
        service.dispatch("use-sample", {}, str(design))
    service.dispatch("select-pdk", {"pdk": "sky130A", "scl": "sky130_fd_sc_hd"}, str(design))
    seen = {}

    def run_pair(sources, tb, module, timeout=8):
        seen["sources"] = list(sources)
        return {"module": module, "ok": True, "log": "ok", "vcd": "$enddefinitions $end\n"}

    monkeypatch.setattr(simmod, "run_pair", run_pair)
    view = service.dispatch("use-sample", {}, str(design))
    assert view["unlocked"] == 4
    assert view["mcp"]["connected"] is False
    assert view["top"] == "top"
    assert {m["name"] for m in view["modules"]} == {"inv", "nand2", "counter", "top"}
    assert (design / "src" / "top.v").is_file()
    assert (design / "verify" / "counter_tb.v").is_file()
    service.dispatch("simulate", {}, str(design))
    assert len(seen["sources"]) == 4


def test_gemini_auth_key_stays_out_of_the_url(tmp_path: Path, monkeypatch):
    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"data": [{"id": "gemini-2.5-flash"}]}).encode()

    def urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["goog"] = req.get_header("X-goog-api-key")
        return Resp()

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    info = mcp.connect("gemini", "AQ.examplekey", "")
    assert info["connected"] is True
    assert seen["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/models"
    assert "AQ.examplekey" not in seen["url"]
    assert seen["auth"] == "Bearer AQ.examplekey"
    assert not seen["goog"]


def test_gemini_html_403_is_not_shown_as_a_web_page(tmp_path: Path, monkeypatch):
    import io
    from email.message import Message

    from lanex.controller.journey import mcp

    monkeypatch.setattr(mcp, "secrets_path", lambda: tmp_path / "secrets.json")

    def urlopen(req, timeout=0):
        body = b"<!DOCTYPE html><html><title>Error 403 (Forbidden)!!1</title></html>"
        raise mcp.urllib.error.HTTPError(req.full_url, 403, "Forbidden", Message(), io.BytesIO(body))

    monkeypatch.setattr(mcp.urllib.request, "urlopen", urlopen)
    with pytest.raises(ValueError) as caught:
        mcp.connect("gemini", "AIzaexamplekey", "")
    text = str(caught.value)
    assert "block page" in text
    assert "<html" not in text
    assert "AIzaexamplekey" not in text
