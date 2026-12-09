"""Module symbols: a shape that hints at the job, pins on fixed sides."""

from __future__ import annotations

from typing import Any, Dict, List

_SHAPES = (
    ("fifo", "stack", "Stacked registers"),
    ("ram", "stack", "Memory array"),
    ("rom", "stack", "Memory array"),
    ("alu", "chevron", "Arithmetic"),
    ("add", "chevron", "Arithmetic"),
    ("mul", "chevron", "Arithmetic"),
    ("count", "steps", "Counter"),
    ("timer", "steps", "Counter"),
    ("mux", "funnel", "Select"),
    ("arb", "funnel", "Arbitration"),
    ("dec", "funnel", "Decode"),
    ("enc", "funnel", "Encode"),
    ("fsm", "state", "State machine"),
    ("ctrl", "state", "Control"),
    ("spi", "bus", "Serial bus"),
    ("i2c", "bus", "Serial bus"),
    ("uart", "bus", "Serial bus"),
    ("clk", "clock", "Clock"),
    ("pll", "clock", "Clock"),
)


def shape_for(name: str) -> Dict[str, str]:
    low = (name or "").lower()
    for key, shape, hint in _SHAPES:
        if key in low:
            return {"shape": shape, "hint": hint}
    return {"shape": "block", "hint": "Logic block"}


def symbol_for(module: Dict[str, Any]) -> Dict[str, Any]:
    ports = module.get("ports") or []
    left, right, bottom = [], [], []
    for p in ports:
        name = p["name"]
        low = name.lower()
        direction = p.get("direction") or "input"
        if low in {"clk", "clock", "clk_i"} or low.endswith("_clk"):
            bottom.append(p)
        elif direction == "output":
            right.append(p)
        else:
            left.append(p)
    meta = shape_for(module["name"])
    return {
        "module": module["name"],
        "shape": meta["shape"],
        "hint": meta["hint"],
        "left": left,
        "right": right,
        "bottom": bottom,
        "svg": render_svg(module["name"], meta["shape"], left, right, bottom),
    }


def render_svg(name: str, shape: str, left: List[Dict[str, Any]], right: List[Dict[str, Any]], bottom: List[Dict[str, Any]]) -> str:
    h = max(72, 28 + 22 * max(len(left), len(right), 1))
    w = 180
    body = _body(shape, w, h)
    pins = []
    for i, p in enumerate(left):
        y = 28 + i * 22
        pins.append(f'<line x1="0" y1="{y}" x2="18" y2="{y}" stroke="#38bdf8"/>'
                    f'<text x="22" y="{y + 4}" font-size="10" fill="#cbd5e1">{_esc(p["name"])}</text>')
    for i, p in enumerate(right):
        y = 28 + i * 22
        pins.append(f'<line x1="{w - 18}" y1="{y}" x2="{w}" y2="{y}" stroke="#c084fc"/>'
                    f'<text x="{w - 22}" y="{y + 4}" font-size="10" fill="#cbd5e1" text-anchor="end">{_esc(p["name"])}</text>')
    for i, p in enumerate(bottom):
        x = 40 + i * 36
        pins.append(f'<line x1="{x}" y1="{h - 16}" x2="{x}" y2="{h}" stroke="#fbbf24"/>'
                    f'<text x="{x}" y="{h - 4}" font-size="10" fill="#fbbf24" text-anchor="middle">{_esc(p["name"])}</text>')
    title = f'<text x="{w / 2}" y="16" text-anchor="middle" font-size="12" fill="#e2e8f0">{_esc(name)}</text>'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<rect width="{w}" height="{h}" fill="#0b1220"/>'
        f"{body}{title}{''.join(pins)}</svg>"
    )


def _body(shape: str, w: int, h: int) -> str:
    if shape == "chevron":
        return f'<polygon points="24,24 {w-40},24 {w-24},{h/2} {w-40},{h-20} 24,{h-20}" fill="#111827" stroke="#34d399" stroke-width="2"/>'
    if shape == "funnel":
        return f'<polygon points="24,24 {w-24},24 {w-50},{h-20} 50,{h-20}" fill="#111827" stroke="#38bdf8" stroke-width="2"/>'
    if shape == "stack":
        return (
            f'<rect x="28" y="22" width="{w-56}" height="16" fill="#1e293b" stroke="#a78bfa"/>'
            f'<rect x="28" y="42" width="{w-56}" height="16" fill="#1e293b" stroke="#a78bfa"/>'
            f'<rect x="28" y="{h-40}" width="{w-56}" height="16" fill="#1e293b" stroke="#a78bfa"/>'
        )
    if shape == "steps":
        return f'<polyline points="24,{h-20} 24,24 70,24 70,{h/2} {w-24},{h/2} {w-24},{h-20}" fill="none" stroke="#fbbf24" stroke-width="3"/>'
    if shape == "clock":
        return f'<circle cx="{w/2}" cy="{h/2}" r="22" fill="none" stroke="#fbbf24" stroke-width="2"/>'
    if shape == "state":
        return f'<ellipse cx="{w/2}" cy="{h/2+4}" rx="50" ry="22" fill="#111827" stroke="#fb7185" stroke-width="2"/>'
    if shape == "bus":
        return f'<rect x="24" y="30" width="{w-48}" height="{h-52}" rx="10" fill="#111827" stroke="#22d3ee" stroke-width="2"/>'
    return f'<rect x="24" y="24" width="{w-48}" height="{h-44}" rx="4" fill="#111827" stroke="#94a3b8" stroke-width="2"/>'


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
