"""Simulate one module plus its testbench with Icarus Verilog on PATH.

The Nix shell provides `iverilog` and `vvp`. A missing binary is a failed sim,
never a pretend pass.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List


def run_pair(sources: List[str], testbench: str, module: str, timeout: int = 8) -> Dict[str, Any]:
    iv = shutil.which("iverilog")
    vvp = shutil.which("vvp")
    if not iv or not vvp:
        return {
            "module": module,
            "ok": False,
            "tool": "iverilog",
            "log": "Icarus Verilog is not on PATH. Open LanEx from scripts/run-lanex-nix.sh, or install iverilog.",
            "vcd": "",
        }
    with tempfile.TemporaryDirectory(prefix="lanex-sim-") as tmp:
        work = Path(tmp)
        tb = work / f"{module}_tb.v"
        tb.write_text(testbench, encoding="utf-8")
        out = work / "sim.vvp"
        cmd = [iv, "-g2012", "-o", str(out), str(tb), *sources]
        comp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        log = (comp.stdout or "") + (comp.stderr or "")
        if comp.returncode != 0:
            return {"module": module, "ok": False, "tool": "iverilog", "log": log.strip(), "vcd": ""}
        sim = subprocess.run([vvp, str(out)], cwd=work, capture_output=True, text=True, timeout=timeout, check=False)
        log += (sim.stdout or "") + (sim.stderr or "")
        vcd_file = work / f"{module}.vcd"
        vcd_text = vcd_file.read_text(encoding="utf-8", errors="replace") if vcd_file.is_file() else ""
        return {
            "module": module,
            "ok": sim.returncode == 0 and bool(vcd_text),
            "tool": "iverilog",
            "log": log.strip(),
            "vcd": vcd_text,
        }
