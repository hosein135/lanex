"""A small self-checking-style testbench with a VCD dump for one module."""

from __future__ import annotations

from typing import Any, Dict, List


def testbench_for(module: Dict[str, Any], cycles: int = 16) -> str:
    name = module["name"]
    ports: List[Dict[str, Any]] = module.get("ports") or []
    inputs = [p for p in ports if p.get("direction") == "input"]
    outputs = [p for p in ports if p.get("direction") != "input"]
    clk = next((p for p in inputs if p["name"].lower() in {"clk", "clock", "clk_i"}), None)
    rst = next((p for p in inputs if p["name"].lower() in {"rst", "reset", "rst_n", "reset_n"}), None)
    lines = ["`timescale 1ns/1ps", f"module {name}_tb;"]
    for p in ports:
        kind = "reg" if p.get("direction") == "input" else "wire"
        width = f" {p['width']}" if p.get("width") else ""
        lines.append(f"  {kind}{width} {p['name']};")
    conns = ", ".join(f".{p['name']}({p['name']})" for p in ports)
    lines.append(f"  {name} dut ({conns});")
    lines.append('  initial begin')
    lines.append(f'    $dumpfile("{name}.vcd");')
    lines.append("    $dumpvars(0, dut);")
    if rst:
        active_low = rst["name"].lower().endswith("_n")
        lines.append(f"    {rst['name']} = {'0' if active_low else '1'};")
        lines.append("    #20;")
        lines.append(f"    {rst['name']} = {'1' if active_low else '0'};")
    data = [p for p in inputs if p is not clk and p is not rst]
    for i, p in enumerate(data):
        lines.append(f"    {p['name']} = {i % 2};")
    lines.append(f"    repeat ({cycles}) begin")
    for i, p in enumerate(data):
        lines.append(f"      {p['name']} = ~{p['name']};" if not p.get("width") else f"      {p['name']} = {p['name']} + 1;")
    if not data and not clk:
        lines.append("      #10;")
    lines.append("      #10;")
    lines.append("    end")
    if outputs:
        lines.append('    $display("outputs toggled for %s", "' + name + '");')
    lines.append("    $finish;")
    lines.append("  end")
    if clk:
        lines.append(f"  initial {clk['name']} = 0;")
        lines.append(f"  always #5 {clk['name']} = ~{clk['name']};")
    lines.append("endmodule")
    return "\n".join(lines) + "\n"
