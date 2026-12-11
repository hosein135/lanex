"""Actions for the guided journey. Files stay inside the open design directory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import diagrams, fabpack, layoutedit, levels, mcp, schematic, simulate, symbols, testbench, verilog

_SPEED = {"fast": 0.1, "default": 0.4, "thorough": 0.8}


def dispatch(action: str, body: Dict[str, Any], design_dir: Optional[str]) -> Dict[str, Any]:
    state = levels.load(design_dir)
    action = (action or "state").strip("/")
    if action in {"", "state"}:
        return _view(state, design_dir)
    handler = {
        "select-pdk": _select_pdk,
        "providers": _providers,
        "connect": _connect,
        "upload": _upload,
        "chat": _chat,
        "commit-verilog": _commit,
        "use-sample": _use_sample,
        "simulate": _simulate,
        "ack-waves": _ack,
        "design": _design_get,
        "design-save": _design_save,
        "diagram": _diagram,
        "flow-status": _flow_status,
        "harness": _harness,
        "layout": _layout,
        "cell-logic": _cell_logic,
        "catalog": _catalog,
    }.get(action)
    if handler is None:
        raise ValueError(f"Unknown journey action {action}.")
    handler(state, body or {}, design_dir)
    levels.save(design_dir, state)
    return _view(state, design_dir)


def _view(state: Dict[str, Any], design_dir: Optional[str]) -> Dict[str, Any]:
    view = levels.public_view(state)
    view["design_dir"] = design_dir or ""
    view["harness_targets"] = fabpack.targets_for(state.get("pdk") or "")
    view["layers"] = list(layoutedit.LAYERS)
    if design_dir and Path(design_dir).is_dir():
        view["design_doc"] = design_document(design_dir, state)
        layout_path = Path(design_dir) / ".gui-layout-edit.json"
        if layout_path.is_file():
            try:
                view["layout_doc"] = json.loads(layout_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                view["layout_doc"] = layoutedit.blank()
        else:
            view["layout_doc"] = state.get("layout_doc") or layoutedit.blank(state.get("top") or "chip")
    view["providers"] = [
        {"id": p["id"], "label": p["label"], "models": p.get("models") or [],
         "efforts": p.get("efforts") or [], "speeds": p.get("speeds") or [],
         "context_max": int(p.get("context_max") or 200000),
         "note": p.get("note") or "", "key_optional": bool(p.get("key_optional"))}
        for p in mcp.PROVIDERS
    ]
    view["skills"] = [{"id": s["id"], "title": s["title"]} for s in mcp.list_skills()]
    view["protocol"] = {"version": mcp.PROTOCOL, "label": mcp.VERSION_LABEL, "capabilities": mcp.capabilities()}
    return view


def _need(design_dir: Optional[str]) -> Path:
    if not design_dir:
        raise ValueError("Open or create a project before this step.")
    path = Path(design_dir)
    if not path.is_dir():
        raise ValueError("The project folder is missing.")
    return path


def _select_pdk(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    pdk = str(body.get("pdk") or "").strip()
    scl = str(body.get("scl") or "").strip()
    if not pdk or not scl:
        raise ValueError("Choose an installed PDK and a standard-cell library.")
    state["pdk"] = pdk
    state["scl"] = scl
    levels.unlock(state, 2)


def _providers(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    return None


def _connect(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if state["unlocked"] < 2:
        raise ValueError("Select a PDK first.")
    info = mcp.connect(str(body.get("provider") or ""), str(body.get("api_key") or ""), str(body.get("base") or ""))
    state["provider"] = info["provider"]
    state["model"] = str(body.get("model") or (info["models"][0] if info["models"] else ""))
    spec = mcp.provider_by_id(str(body.get("provider") or ""))
    efforts = [e["id"] for e in spec.get("efforts") or []]
    speeds = [s["id"] for s in spec.get("speeds") or []]
    effort = str(body.get("effort") or (efforts[0] if efforts else ""))
    speed_tier = str(body.get("speed_tier") or (speeds[0] if speeds else ""))
    state["effort"] = effort if effort in efforts else (efforts[0] if efforts else "")
    state["speed_tier"] = speed_tier if speed_tier in speeds else (speeds[0] if speeds else "")
    speed = str(body.get("speed") or state.get("speed") or "default")
    state["speed"] = speed if speed in _SPEED else "default"
    cap = int(spec.get("context_max") or 200000)
    try:
        context = int(body.get("context") or state.get("context") or min(256000, cap))
    except (TypeError, ValueError):
        context = min(256000, cap)
    state["context"] = min(cap, max(2000, context))
    known = {s["id"] for s in mcp.list_skills()}
    chosen = body.get("skills")
    skills = [str(s) for s in chosen if str(s) in known] if isinstance(chosen, list) else list(info["skills"])
    state["mcp"] = {
        "connected": True,
        "protocol": info["protocol"],
        "version_label": info["version_label"],
        "capabilities": info["capabilities"],
        "skills": skills or list(info["skills"]),
        "has_key": info["has_key"],
    }
    levels.unlock(state, 3)


def _upload(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if not state["mcp"].get("connected"):
        raise ValueError("Connect a provider before uploading files.")
    root = _need(design_dir)
    name = Path(str(body.get("filename") or "notes.txt")).name
    if not name or name.startswith("."):
        raise ValueError("The file needs a name.")
    text = str(body.get("text") or "")
    if len(text.encode("utf-8")) > 1_000_000:
        raise ValueError("Uploads through the journey are limited to 1 MB of text.")
    dest = root / ".gui-mcp-uploads"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / name).write_text(text, encoding="utf-8")
    files = sorted(p.name for p in dest.iterdir() if p.is_file())
    state["mcp"]["uploads"] = files


def _skill_text(selected: List[str]) -> str:
    chunks = []
    for skill in mcp.list_skills():
        if not selected or skill["id"] in selected:
            chunks.append(skill["body"])
    return "\n\n".join(chunks)


def _chat(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if state["unlocked"] < 3 or not state["mcp"].get("connected"):
        raise ValueError("Connect a provider first.")
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Ask a question first.")
    root = _need(design_dir)
    model = str(body.get("model") or state.get("model") or "")
    spec = mcp.provider_by_id(state["provider"])
    efforts = [e["id"] for e in spec.get("efforts") or []]
    speeds = [s["id"] for s in spec.get("speeds") or []]
    effort = str(body.get("effort") or state.get("effort") or "")
    if efforts and effort not in efforts:
        effort = efforts[0]
    speed_tier = str(body.get("speed_tier") or state.get("speed_tier") or "")
    if speeds and speed_tier not in speeds:
        speed_tier = speeds[0]
    speed = str(body.get("speed") or state.get("speed") or "default")
    if speed not in _SPEED:
        speed = "default"
    cap = int(spec.get("context_max") or 200000)
    try:
        context = int(body.get("context") or state.get("context") or min(256000, cap))
    except (TypeError, ValueError):
        context = min(256000, cap)
    context = min(cap, max(2000, context))
    skills = body.get("skills") if isinstance(body.get("skills"), list) else state["mcp"].get("skills") or []
    uploads = []
    folder = root / ".gui-mcp-uploads"
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if path.is_file():
                uploads.append(f"\n--- file {path.name} ---\n" + path.read_text(encoding="utf-8", errors="replace")[:8000])
    system = (
        "You write LibreLane-compatible hierarchical Verilog and nothing else. "
        "No markdown, no explanation. One or more module…endmodule blocks. "
        "Use synthesizable Verilog-2005 or SystemVerilog that Yosys can read. "
        "Do not emit testbenches, constraints, or Tcl.\n\n"
        + _skill_text([str(s) for s in skills])
    )
    user = (prompt + "\n" + "".join(uploads))[:context]
    text = mcp.complete(
        state["provider"], model, system[:context], user, _SPEED[speed],
        effort=effort, fast=(speed_tier == "fast"),
    )
    state["model"] = model
    state["effort"] = effort
    state["speed_tier"] = speed_tier
    state["speed"] = speed
    state["context"] = context
    state["last_reply"] = text
    try:
        state["last_verilog"] = verilog.extract_verilog(text)
        state["last_verilog_error"] = ""
    except ValueError as ex:
        state["last_verilog"] = ""
        state["last_verilog_error"] = str(ex)


def _commit(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if state["unlocked"] < 3:
        raise ValueError("Generate Verilog before saving it.")
    _save_verilog(state, str(body.get("verilog") or state.get("last_verilog") or ""), design_dir)
    levels.unlock(state, 3)


def _use_sample(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    """Load a hierarchical sample and open Simulation, without an AI provider."""
    if state["unlocked"] < 2:
        raise ValueError("Select a PDK first.")
    _save_verilog(state, verilog.SAMPLE_RTL, design_dir)
    state["last_verilog"] = verilog.extract_verilog(verilog.SAMPLE_RTL)
    state["last_verilog_error"] = ""
    levels.unlock(state, 4)


def _save_verilog(state: Dict[str, Any], src_text: str, design_dir: Optional[str]) -> None:
    src = verilog.extract_verilog(src_text)
    modules = verilog.parse_modules(src)
    if not modules:
        raise ValueError("No modules to save.")
    root = _need(design_dir)
    src_dir = root / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    verify = root / "verify"
    verify.mkdir(parents=True, exist_ok=True)
    sym_dir = root / ".gui-symbols"
    sym_dir.mkdir(parents=True, exist_ok=True)
    written = []
    symbol_docs = []
    for module in modules:
        path = src_dir / f"{module['name']}.v"
        path.write_text(module["source"] if module["source"].endswith("\n") else module["source"] + "\n", encoding="utf-8")
        tb = testbench.testbench_for(module)
        (verify / f"{module['name']}_tb.v").write_text(tb, encoding="utf-8")
        symbol = symbols.symbol_for(module)
        (sym_dir / f"{module['name']}.json").write_text(json.dumps(symbol), encoding="utf-8")
        (sym_dir / f"{module['name']}.svg").write_text(symbol["svg"], encoding="utf-8")
        symbol_docs.append({"module": module["name"], "shape": symbol["shape"], "hint": symbol["hint"], "svg": symbol["svg"]})
        written.append(module["name"])
    top = verilog.top_module(modules)
    _write_config(root, top, state.get("pdk") or "", state.get("scl") or "", written)
    sheets = {m["name"]: schematic.sheet_from_module(m) for m in modules}
    (root / ".gui-schematic.json").write_text(json.dumps({"sheets": sheets}, indent=2), encoding="utf-8")
    state["modules"] = [{"name": m["name"], "ports": m["ports"]} for m in modules]
    state["symbols"] = symbol_docs
    state["top"] = top
    state["sim"] = {"ok": False, "viewed": False, "results": []}
    state["design_ready"] = False


def _write_config(root: Path, top: str, pdk: str, scl: str, modules: List[str]) -> None:
    path = root / "config.json"
    data: Dict[str, Any] = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    data["DESIGN_NAME"] = top
    data["VERILOG_FILES"] = [f"dir::src/{name}.v" for name in modules]
    if pdk:
        data["PDK"] = pdk
    if scl:
        data["STD_CELL_LIBRARY"] = scl
    data.setdefault("CLOCK_PORT", "clk")
    data.setdefault("CLOCK_PERIOD", 10)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _simulate(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if not state.get("modules"):
        raise ValueError("Save Verilog before simulation.")
    root = _need(design_dir)
    results = []
    vcd_dir = root / "sim"
    vcd_dir.mkdir(parents=True, exist_ok=True)
    src_dir = root / "src"
    sources = sorted(str(p) for p in src_dir.glob("*.v")) if src_dir.is_dir() else []
    for module in state["modules"]:
        name = module["name"]
        tb_path = root / "verify" / f"{name}_tb.v"
        if not sources or not tb_path.is_file():
            results.append({"module": name, "ok": False, "log": "Missing source or testbench.", "vcd": ""})
            continue
        outcome = simulate.run_pair(sources, tb_path.read_text(encoding="utf-8"), name)
        if outcome.get("vcd"):
            vcd_path = vcd_dir / f"{name}.vcd"
            vcd_path.write_text(outcome["vcd"], encoding="utf-8")
            outcome["vcd_path"] = vcd_path.relative_to(root).as_posix()
            outcome["vcd"] = outcome["vcd"][:20000]
        results.append(outcome)
    state["sim"] = {"ok": all(r.get("ok") for r in results) and bool(results), "viewed": False, "results": results}
    if state["sim"]["ok"]:
        levels.unlock(state, 4)


def _ack(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if not state["sim"].get("ok"):
        raise ValueError("Every module must simulate successfully before you continue.")
    state["sim"]["viewed"] = True
    levels.unlock(state, 5)


def _design_get(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    return None


def _design_path(design_dir: str) -> Path:
    return _need(design_dir) / ".gui-design.json"


def _load_design(design_dir: str, state: Dict[str, Any]) -> Dict[str, Any]:
    path = _need(design_dir) / ".gui-design.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    sheets = {}
    sch = _need(design_dir) / ".gui-schematic.json"
    if sch.is_file():
        try:
            sheets = json.loads(sch.read_text(encoding="utf-8")).get("sheets") or {}
        except json.JSONDecodeError:
            sheets = {}
    return {
        "mode": "schematic",
        "sheets": sheets,
        "fsm": diagrams.blank_fsm(state.get("top") or "ctrl"),
        "asm": diagrams.blank_asm(state.get("top") or "ctrl"),
        "petri": diagrams.blank_petri(state.get("top") or "ctrl"),
    }


def _design_save(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if state["unlocked"] < 5:
        raise ValueError("Pass simulation before editing the design.")
    root = _need(design_dir)
    doc = _load_design(design_dir, state)
    if body.get("mode") in {"schematic", "fsm", "asm", "petri"}:
        doc["mode"] = body["mode"]
    if isinstance(body.get("sheets"), dict):
        doc["sheets"] = body["sheets"]
    for key in ("fsm", "asm", "petri"):
        if isinstance(body.get(key), dict):
            doc[key] = body[key]
    if body.get("emit"):
        kind = doc.get("mode")
        if kind in {"fsm", "asm", "petri"}:
            text = diagrams.emit(doc[kind])
            (root / "src" / f"{doc[kind].get('name') or kind}.v").write_text(text, encoding="utf-8")
            doc["emitted"] = text
    (root / ".gui-design.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    names = {m["name"] for m in state.get("modules") or []}
    covered = set((doc.get("sheets") or {}).keys())
    state["design_ready"] = (not names) or names <= covered
    state["design_mode"] = doc.get("mode")
    if state["design_ready"]:
        levels.unlock(state, 6)
    state["design_preview"] = {"mode": doc.get("mode"), "emitted": doc.get("emitted") or ""}


def _diagram(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    _design_save(state, {**body, "emit": True}, design_dir)


def _flow_status(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if state["unlocked"] < 6:
        raise ValueError("Finish the design step before the flow.")
    root = _need(design_dir)
    gds = sorted(root.glob("runs/**/final/gds/*.gds"))
    if gds:
        state["flow"] = {"ok": True, "gds": gds[-1].relative_to(root).as_posix()}
        levels.unlock(state, 7)
    else:
        state["flow"] = {"ok": False, "gds": ""}


def _harness(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    if not state["flow"].get("ok"):
        raise ValueError("The LibreLane flow has to produce a GDS before a harness runs.")
    root = _need(design_dir)
    target = str(body.get("target") or "")
    modules = state.get("modules") or []
    top = state.get("top") or (modules[-1]["name"] if modules else "top")
    ports = []
    for module in modules:
        if module["name"] == top:
            ports = module.get("ports") or []
    result = fabpack.write_harness(root, target, top, ports, state.get("pdk") or "", state["flow"].get("gds"))
    state["harness"] = {"target": target, "ok": True, "dir": result["dir"], "top": result["top"], "files": result["files"], "zip": result["zip"]}
    levels.unlock(state, 8)


def _layout(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    root = _need(design_dir)
    path = root / ".gui-layout-edit.json"
    doc = layoutedit.blank(state.get("top") or "chip")
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                doc.update(loaded)
        except json.JSONDecodeError:
            pass
    op = body.get("op") or "get"
    if op == "add":
        layoutedit.add_box(doc, str(body.get("layer") or "metal1"), int(body.get("x") or 0), int(body.get("y") or 0), int(body.get("w") or 4), int(body.get("h") or 4))
    elif op == "delete":
        layoutedit.delete_box(doc, int(body.get("id")))
    elif op == "move":
        layoutedit.move_box(doc, int(body.get("id")), int(body.get("x") or 0), int(body.get("y") or 0))
    elif op == "pcell":
        layoutedit.pcell_mosfet(doc, str(body.get("kind") or "nmos"), int(body.get("x") or 0), int(body.get("y") or 0))
    elif op == "route":
        doc["route"] = layoutedit.edge_route(
            (int(body.get("x1") or 0), int(body.get("y1") or 0)),
            (int(body.get("x2") or 0), int(body.get("y2") or 0)),
        )
    doc["drc"] = layoutedit.drc(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")
    state["layout_doc"] = doc


def _cell_logic(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    state["cell_logic"] = layoutedit.cell_logic(str(body.get("name") or ""))


def _catalog(state: Dict[str, Any], body: Dict[str, Any], design_dir: Optional[str]) -> None:
    state["catalog"] = [
        {"id": "schematic-composer", "status": "partial", "note": "Hierarchical sheets, ports, and subcell blocks from Verilog."},
        {"id": "fsm-asm-petri", "status": "ready", "note": "Editors emit Verilog."},
        {"id": "layout-draw", "status": "partial", "note": "Grid editor: boxes, MOSFET PCell, spacing DRC, Manhattan edge route."},
        {"id": "klayout-viewer", "status": "ready", "note": "Existing Layout tab: stages, layers, probe, 3D, DRC markers."},
        {"id": "in-schematic", "status": "ready", "note": "Layout selection opens the logic of a recognised cell."},
        {"id": "spice-ngspice", "status": "later", "note": "Educational ngspice workbench from VLSI Studio is not the signoff path."},
        {"id": "silicon-walk", "status": "later", "note": "VLSI Studio 3D walk is not ported yet."},
        {"id": "fab-litho-sem", "status": "later", "note": "Fab animator, lithography, and SEM views are not ported yet."},
        {"id": "edgelayout", "status": "partial", "note": "Manhattan edge routing is in the layout editor. The Streamlit app source was not identified, so the rest of that UI is still open."},
        {"id": "harness", "status": "ready", "note": "Caravel, Tiny Tapeout, wafer.space, and IHP OpenMPW wrappers plus a zip."},
    ]


def read_file(design_dir: str, rel: str) -> Path:
    root = Path(design_dir).resolve()
    path = (root / rel).resolve()
    if root not in path.parents and path != root:
        raise ValueError("That file is outside the project.")
    if not path.is_file():
        raise ValueError("File not found.")
    return path


def design_document(design_dir: Optional[str], state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not design_dir:
        return {}
    return _load_design(design_dir, state or levels.load(design_dir))
