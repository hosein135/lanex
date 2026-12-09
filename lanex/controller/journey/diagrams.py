"""FSM, ASM chart, and Petri net models, each able to emit Verilog."""

from __future__ import annotations

from typing import Any, Dict, List


def blank_fsm(name: str = "ctrl") -> Dict[str, Any]:
    return {
        "kind": "fsm",
        "name": name,
        "style": "moore",
        "clock": "clk",
        "reset": "rst_n",
        "states": [
            {"id": "S0", "x": 80, "y": 80, "output": "0"},
            {"id": "S1", "x": 240, "y": 80, "output": "1"},
        ],
        "transitions": [
            {"src": "S0", "dst": "S1", "cond": "go"},
            {"src": "S1", "dst": "S0", "cond": "done"},
        ],
    }


def blank_asm(name: str = "ctrl") -> Dict[str, Any]:
    return {
        "kind": "asm",
        "name": name,
        "clock": "clk",
        "reset": "rst_n",
        "blocks": [
            {"id": "B0", "type": "state", "x": 80, "y": 40, "text": "IDLE"},
            {"id": "B1", "type": "decision", "x": 80, "y": 140, "text": "go"},
            {"id": "B2", "type": "state", "x": 80, "y": 240, "text": "RUN"},
        ],
        "links": [{"src": "B0", "dst": "B1"}, {"src": "B1", "dst": "B2", "cond": "1"}],
    }


def blank_petri(name: str = "ctrl") -> Dict[str, Any]:
    return {
        "kind": "petri",
        "name": name,
        "places": [
            {"id": "P0", "x": 60, "y": 80, "tokens": 1},
            {"id": "P1", "x": 220, "y": 80, "tokens": 0},
        ],
        "transitions": [{"id": "T0", "x": 140, "y": 80}],
        "arcs": [{"src": "P0", "dst": "T0"}, {"src": "T0", "dst": "P1"}],
    }


def fsm_verilog(doc: Dict[str, Any]) -> str:
    name = doc.get("name") or "fsm"
    clk = doc.get("clock") or "clk"
    rst = doc.get("reset") or "rst_n"
    states: List[Dict[str, Any]] = doc.get("states") or []
    if not states:
        raise ValueError("The state diagram has no states.")
    width = max(1, (len(states) - 1).bit_length())
    params = "\n".join(
        f"  localparam [{width - 1}:0] {s['id']} = {width}'d{i};" for i, s in enumerate(states)
    )
    moore = (doc.get("style") or "moore") != "mealy"
    cases = []
    for s in states:
        outs = []
        trans = [t for t in (doc.get("transitions") or []) if t.get("src") == s["id"]]
        if not trans:
            nxt = s["id"]
            body = f"      {s['id']}: next_state = {nxt};"
        else:
            lines = [f"      {s['id']}: begin"]
            first = True
            for t in trans:
                cond = t.get("cond") or "1'b1"
                dst = t.get("dst") or s["id"]
                key = "if" if first else "else if"
                lines.append(f"        {key} ({cond}) next_state = {dst};")
                first = False
            lines.append(f"        else next_state = {s['id']};")
            lines.append("      end")
            body = "\n".join(lines)
        cases.append(body)
        if moore:
            outs.append((s["id"], s.get("output") or "1'b0"))
    out_case = "\n".join(f"      {sid}: y = {val};" for sid, val in ([(s["id"], s.get("output") or "1'b0") for s in states] if moore else []))
    return f"""module {name} (
  input {clk},
  input {rst},
  input go,
  input done,
  output reg y
);
{params}
  reg [{width - 1}:0] state, next_state;
  always @(posedge {clk} or negedge {rst}) begin
    if (!{rst}) state <= {states[0]['id']};
    else state <= next_state;
  end
  always @(*) begin
    next_state = state;
    case (state)
{chr(10).join(cases)}
      default: next_state = {states[0]['id']};
    endcase
  end
  always @(*) begin
    case (state)
{out_case}
      default: y = 1'b0;
    endcase
  end
endmodule
"""


def asm_verilog(doc: Dict[str, Any]) -> str:
    """State boxes become an FSM; decision text is the condition between them."""
    states = [b for b in (doc.get("blocks") or []) if b.get("type") == "state"]
    if not states:
        raise ValueError("The ASM chart has no state boxes.")
    fsm = {
        "name": doc.get("name") or "asm",
        "style": "moore",
        "clock": doc.get("clock") or "clk",
        "reset": doc.get("reset") or "rst_n",
        "states": [{"id": _ident(s.get("text") or s["id"]), "output": "1'b0"} for s in states],
        "transitions": [],
    }
    by_id = {b["id"]: b for b in (doc.get("blocks") or [])}
    for link in doc.get("links") or []:
        src_b = by_id.get(link.get("src"))
        dst_b = by_id.get(link.get("dst"))
        if not src_b or not dst_b:
            continue
        src = src_b if src_b.get("type") == "state" else None
        dst = dst_b if dst_b.get("type") == "state" else None
        if src and dst:
            fsm["transitions"].append({
                "src": _ident(src.get("text") or src["id"]),
                "dst": _ident(dst.get("text") or dst["id"]),
                "cond": link.get("cond") or "1'b1",
            })
    if not fsm["transitions"] and len(fsm["states"]) > 1:
        fsm["transitions"].append({"src": fsm["states"][0]["id"], "dst": fsm["states"][1]["id"], "cond": "go"})
    return fsm_verilog(fsm)


def petri_verilog(doc: Dict[str, Any]) -> str:
    places = doc.get("places") or []
    if not places:
        raise ValueError("The Petri net has no places.")
    name = doc.get("name") or "petri"
    regs = []
    for p in places:
        bit = 1 if int(p.get("tokens") or 0) else 0
        regs.append(f"  reg {_ident(p['id'])} = 1'b{bit};")
    fires = []
    for t in doc.get("transitions") or []:
        ins = [a["src"] for a in (doc.get("arcs") or []) if a.get("dst") == t["id"] and str(a.get("src", "")).startswith("P")]
        outs = [a["dst"] for a in (doc.get("arcs") or []) if a.get("src") == t["id"] and str(a.get("dst", "")).startswith("P")]
        ins = [_ident(i) for i in ins]
        outs = [_ident(o) for o in outs]
        if not ins:
            continue
        cond = " && ".join(ins)
        body = " ".join(f"{i} <= 1'b0;" for i in ins) + " " + " ".join(f"{o} <= 1'b1;" for o in outs)
        fires.append(f"    if ({cond}) begin {body} end")
    joined = "\n".join(fires) or "    ;"
    decls = "\n".join(regs)
    last = _ident(places[-1]["id"])
    first = _ident(places[0]["id"])
    return f"""module {name} (
  input clk,
  input rst_n,
  output {last}_out
);
{decls}
  assign {last}_out = {last};
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      {first} <= 1'b1;
    end else begin
{joined}
    end
  end
endmodule
"""


def emit(doc: Dict[str, Any]) -> str:
    kind = doc.get("kind")
    if kind == "fsm":
        return fsm_verilog(doc)
    if kind == "asm":
        return asm_verilog(doc)
    if kind == "petri":
        return petri_verilog(doc)
    raise ValueError(f"Unknown diagram kind {kind!r}.")


def _ident(text: str) -> str:
    out = []
    for ch in str(text or "n"):
        out.append(ch if ch.isalnum() or ch == "_" else "_")
    ident = "".join(out).strip("_") or "n"
    if ident[0].isdigit():
        ident = "n_" + ident
    return ident
