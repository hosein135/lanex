"""Level machine for the guided RTL→GDS journey.

Levels:
  1 PDK, 2 MCP provider, 3 chat/Verilog, 4 sim gate,
  5 design views, 6 LibreLane flow, 7 layout, 8 harness.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

LEVELS = (1, 2, 3, 4, 5, 6, 7, 8)
NAMES = {
    1: "PDK",
    2: "AI provider",
    3: "Verilog",
    4: "Simulation",
    5: "Design",
    6: "LibreLane flow",
    7: "Layout",
    8: "Harness",
}

_EMPTY: Dict[str, Any] = {
    "version": 1,
    "unlocked": 1,
    "pdk": "",
    "scl": "",
    "provider": "",
    "model": "",
    "speed": "default",
    "context": 32000,
    "mcp": {
        "connected": False,
        "protocol": "",
        "version_label": "",
        "capabilities": [],
        "skills": [],
        "has_key": False,
    },
    "modules": [],
    "symbols": [],
    "sim": {"ok": False, "viewed": False, "results": []},
    "design_ready": False,
    "flow": {"ok": False, "gds": ""},
    "harness": {"target": "", "ok": False, "dir": ""},
}


def blank() -> Dict[str, Any]:
    return json.loads(json.dumps(_EMPTY))


def state_path(design_dir: Optional[str]) -> Path:
    if design_dir:
        return Path(design_dir) / ".gui-journey.json"
    return Path.home() / ".lanex" / "journey.json"


def load(design_dir: Optional[str]) -> Dict[str, Any]:
    path = state_path(design_dir)
    data = blank()
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update(raw)
                data["mcp"] = {**blank()["mcp"], **(raw.get("mcp") or {})}
                data["sim"] = {**blank()["sim"], **(raw.get("sim") or {})}
                data["flow"] = {**blank()["flow"], **(raw.get("flow") or {})}
                data["harness"] = {**blank()["harness"], **(raw.get("harness") or {})}
        except (OSError, json.JSONDecodeError):
            pass
    data["unlocked"] = _clamp(data.get("unlocked") or 1)
    return data


def save(design_dir: Optional[str], state: Dict[str, Any]) -> Dict[str, Any]:
    path = state_path(design_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def _clamp(n: Any) -> int:
    try:
        i = int(n)
    except (TypeError, ValueError):
        i = 1
    return min(8, max(1, i))


def unlock(state: Dict[str, Any], level: int) -> None:
    state["unlocked"] = max(_clamp(state.get("unlocked")), _clamp(level))


def public_view(state: Dict[str, Any]) -> Dict[str, Any]:
    """State safe to send to the browser (no secrets)."""
    view = json.loads(json.dumps(state))
    mcp = view.get("mcp") or {}
    mcp.pop("api_key", None)
    view["mcp"] = mcp
    view["levels"] = [{"id": i, "name": NAMES[i], "open": i <= view["unlocked"]} for i in LEVELS]
    return view
