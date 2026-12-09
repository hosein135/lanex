"""Schematic sheets derived from Verilog modules (VLSI Studio composer grammar, simplified)."""

from __future__ import annotations

from typing import Any, Dict, List


def sheet_from_module(module: Dict[str, Any]) -> Dict[str, Any]:
    parts: List[Dict[str, Any]] = []
    wires: List[Dict[str, Any]] = []
    y = 40
    for port in module.get("ports") or []:
        direction = port.get("direction") or "input"
        kind = "port_out" if direction == "output" else "port_in" if direction == "input" else "port_inout"
        x = 40 if direction != "output" else 420
        parts.append({
            "id": f"p_{port['name']}",
            "kind": kind,
            "name": port["name"],
            "x": x,
            "y": y,
            "width": port.get("width") or "",
        })
        y += 48
    x = 220
    y = 48
    for inst in module.get("instances") or []:
        parts.append({
            "id": f"u_{inst['name']}",
            "kind": "subcell",
            "name": inst["name"],
            "ref": inst["kind"],
            "x": x,
            "y": y,
        })
        y += 72
    if not any(p["kind"] == "subcell" for p in parts):
        parts.append({
            "id": "u_logic",
            "kind": "logic",
            "name": module["name"],
            "x": 220,
            "y": 80,
            "shape": "block",
        })
    return {"module": module["name"], "parts": parts, "wires": wires, "grid": 20}


def blank_canvas() -> Dict[str, Any]:
    return {"module": "sheet", "parts": [], "wires": [], "grid": 20}
