"""Pull LibreLane-oriented Verilog out of a model reply and read its modules."""

from __future__ import annotations

import re
from typing import Any, Dict, List

_FENCE = re.compile(r"```(?:verilog|systemverilog|sv)?\s*([\s\S]*?)```", re.I)
_MODULE = re.compile(
    r"\bmodule\s+([A-Za-z_][A-Za-z0-9_$]*)\b([\s\S]*?)\bendmodule\b",
    re.M,
)
_ANSI_PORT = re.compile(
    r"\b(input|output|inout)\b\s+(?:wire|reg|logic|tri)?\s*(\[[^\]]+\])?\s*([A-Za-z_][A-Za-z0-9_$]*)",
    re.I,
)
_INST = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_$]*)\s+(?:#\s*\([^;]*\)\s*)?([A-Za-z_][A-Za-z0-9_$]*)\s*\(",
    re.M,
)
_KEYWORDS = {
    "module", "endmodule", "input", "output", "inout", "wire", "reg", "logic",
    "assign", "always", "if", "else", "begin", "end", "case", "for", "generate",
    "and", "or", "nand", "nor", "xor", "xnor", "not", "buf", "parameter",
}


def extract_verilog(text: str) -> str:
    """Return Verilog only. Fenced blocks win; otherwise text from the first module."""
    raw = text or ""
    blocks = [b.strip() for b in _FENCE.findall(raw) if "module" in b]
    if blocks:
        src = "\n\n".join(blocks)
    else:
        i = raw.find("module ")
        if i < 0:
            i = raw.lower().find("\nmodule ")
            i = 0 if i < 0 and raw.lower().startswith("module ") else i
        if i < 0:
            raise ValueError("The reply has no Verilog module. Ask again for Verilog only.")
        src = raw[i:].strip()
        # Drop a trailing prose paragraph after the last endmodule.
        last = src.lower().rfind("endmodule")
        if last >= 0:
            src = src[: last + len("endmodule")].strip()
    if not _MODULE.search(src):
        raise ValueError("No complete module…endmodule block was found.")
    return src + ("\n" if not src.endswith("\n") else "")


def parse_modules(src: str) -> List[Dict[str, Any]]:
    modules: List[Dict[str, Any]] = []
    for match in _MODULE.finditer(src):
        name, body = match.group(1), match.group(2)
        header, _, rest = body.partition(";")
        ports = []
        seen = set()
        for p in _ANSI_PORT.finditer(header):
            pname = p.group(3)
            if pname in seen:
                continue
            seen.add(pname)
            ports.append({
                "name": pname,
                "direction": p.group(1).lower(),
                "width": (p.group(2) or "").strip(),
            })
        instances = []
        for inst in _INST.finditer(rest):
            kind, iname = inst.group(1), inst.group(2)
            if kind in _KEYWORDS or kind == name:
                continue
            instances.append({"kind": kind, "name": iname})
        modules.append({"name": name, "ports": ports, "instances": instances, "source": f"module {name}{body}endmodule"})
    return modules


def top_module(modules: List[Dict[str, Any]]) -> str:
    """A module that is not instantiated by another module in this set."""
    names = {m["name"] for m in modules}
    used = set()
    for m in modules:
        for inst in m.get("instances") or []:
            if inst["kind"] in names:
                used.add(inst["kind"])
    roots = [m["name"] for m in modules if m["name"] not in used]
    return roots[-1] if roots else (modules[-1]["name"] if modules else "top")


SAMPLE_RTL = """
module inv(input a, output y);
  assign y = ~a;
endmodule

module nand2(input a, input b, output y);
  assign y = ~(a & b);
endmodule

module counter(input clk, input rst_n, output reg [3:0] q);
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) q <= 4'd0;
    else q <= q + 4'd1;
  end
endmodule

module top(
  input clk,
  input rst_n,
  input a,
  input b,
  output y,
  output [3:0] q
);
  wire na;
  inv u_inv (.a(a), .y(na));
  nand2 u_nand (.a(na), .b(b), .y(y));
  counter u_cnt (.clk(clk), .rst_n(rst_n), .q(q));
endmodule
"""
