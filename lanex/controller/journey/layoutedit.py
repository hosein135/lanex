"""In-browser layout document: draw, PCells, spacing DRC, and cell-logic lookup.

Educational geometry. LibreLane / Magic / KLayout reports stay the signoff path.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

LAYERS = (
    {"id": "nwell", "color": "#6b8e23", "name": "N-well"},
    {"id": "ndiff", "color": "#22c55e", "name": "N diffusion"},
    {"id": "pdiff", "color": "#d97706", "name": "P diffusion"},
    {"id": "poly", "color": "#ef4444", "name": "Poly"},
    {"id": "contact", "color": "#f8fafc", "name": "Contact"},
    {"id": "metal1", "color": "#3b82f6", "name": "Metal 1"},
    {"id": "via1", "color": "#e879f9", "name": "Via 1"},
    {"id": "metal2", "color": "#a855f7", "name": "Metal 2"},
)

_LOGIC = (
    (re.compile(r"(?:^|_)(?:inv|not)(?:_|$)|inverter", re.I), "inverter", "Y = !A"),
    (re.compile(r"nand2|nand", re.I), "nand", "Y = !(A & B)"),
    (re.compile(r"nor2|nor", re.I), "nor", "Y = !(A | B)"),
    (re.compile(r"xor|xnor", re.I), "xor", "Y = A ^ B"),
    (re.compile(r"mux|mx2", re.I), "mux", "Y = S ? B : A"),
    (re.compile(r"dff|dfxtp|edfxtp|latch", re.I), "dff", "Q <= D on clock"),
    (re.compile(r"and2|(?:^|_)and(?:_|$)", re.I), "and", "Y = A & B"),
    (re.compile(r"or2|(?:^|_)or(?:_|$)", re.I), "or", "Y = A | B"),
    (re.compile(r"buf(?:_|$)|clkbuf", re.I), "buffer", "Y = A"),
    (re.compile(r"fill|decap|tap|endcap|diode|welltap|conb", re.I), "", ""),
)


def cell_logic(name: str) -> Optional[Dict[str, str]]:
    for rx, kind, formula in _LOGIC:
        if rx.search(name or ""):
            if not kind:
                return None
            return {"cell": name, "kind": kind, "formula": formula}
    return None


def blank(name: str = "chip") -> Dict[str, Any]:
    return {"name": name, "boxes": [], "seq": 1, "drc": []}


def add_box(doc: Dict[str, Any], layer: str, x: int, y: int, w: int, h: int) -> Dict[str, Any]:
    if layer not in {item["id"] for item in LAYERS}:
        raise ValueError(f"Unknown layer {layer}.")
    if w <= 0 or h <= 0:
        raise ValueError("Width and height must be positive.")
    doc["seq"] = int(doc.get("seq") or 1)
    box = {"id": doc["seq"], "layer": layer, "x": int(x), "y": int(y), "w": int(w), "h": int(h)}
    doc["seq"] += 1
    doc.setdefault("boxes", []).append(box)
    doc["drc"] = drc(doc)
    return box


def delete_box(doc: Dict[str, Any], box_id: int) -> None:
    doc["boxes"] = [b for b in doc.get("boxes") or [] if b["id"] != box_id]
    doc["drc"] = drc(doc)


def move_box(doc: Dict[str, Any], box_id: int, x: int, y: int) -> None:
    for box in doc.get("boxes") or []:
        if box["id"] == box_id:
            box["x"] = int(x)
            box["y"] = int(y)
            break
    else:
        raise ValueError("No shape with that id.")
    doc["drc"] = drc(doc)


def pcell_mosfet(doc: Dict[str, Any], kind: str = "nmos", x: int = 0, y: int = 0, width: int = 8, length: int = 2) -> List[Dict[str, Any]]:
    """A contacted MOSFET: diffusion, poly gate, source/drain contacts."""
    diff = "ndiff" if kind != "pmos" else "pdiff"
    made = []
    if kind == "pmos":
        made.append(add_box(doc, "nwell", x - 4, y - 4, width + length + 14, 16))
    made.append(add_box(doc, diff, x, y, width + length + 6, 8))
    made.append(add_box(doc, "poly", x + 3, y - 2, length, 12))
    made.append(add_box(doc, "contact", x + 1, y + 3, 2, 2))
    made.append(add_box(doc, "contact", x + width + length + 2, y + 3, 2, 2))
    made.append(add_box(doc, "metal1", x, y + 2, 4, 4))
    made.append(add_box(doc, "metal1", x + width + length + 1, y + 2, 4, 4))
    return made


def drc(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Minimum width 2 and same-layer spacing 2, in the document's integer grid."""
    issues = []
    boxes = doc.get("boxes") or []
    for box in boxes:
        if box["w"] < 2 or box["h"] < 2:
            issues.append({"rule": f"WIDTH.{box['layer']}", "id": box["id"], "what": "shape is narrower than 2"})
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a["layer"] != b["layer"]:
                continue
            if _overlap(a, b):
                continue
            if _gap(a, b) < 2 and _near(a, b, 2):
                issues.append({"rule": f"SPACE.{a['layer']}", "id": a["id"], "other": b["id"], "what": "same-layer spacing under 2"})
    return issues


def _overlap(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])


def _gap(a: Dict[str, Any], b: Dict[str, Any]) -> int:
    dx = 0
    if a["x"] + a["w"] <= b["x"]:
        dx = b["x"] - (a["x"] + a["w"])
    elif b["x"] + b["w"] <= a["x"]:
        dx = a["x"] - (b["x"] + b["w"])
    dy = 0
    if a["y"] + a["h"] <= b["y"]:
        dy = b["y"] - (a["y"] + a["h"])
    elif b["y"] + b["h"] <= a["y"]:
        dy = a["y"] - (b["y"] + b["h"])
    return max(dx, dy)


def _near(a: Dict[str, Any], b: Dict[str, Any], dist: int) -> bool:
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    return ax1 + dist > bx0 and bx1 + dist > ax0 and ay1 + dist > by0 and by1 + dist > ay0


def edge_route(a: Tuple[int, int], b: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Manhattan edge between two pins (one bend)."""
    x1, y1 = a
    x2, y2 = b
    if x1 == x2 or y1 == y2:
        return [a, b]
    return [a, (x2, y1), b]
