# Copyright 2026 LanEx Contributors
# Licensed under the Apache License, Version 2.0
"""What Homebrew can install on this Mac without compiling it.

Homebrew installs a formula from a prebuilt "bottle" when one exists for the
Mac's chip and macOS version, and otherwise builds it from source. Since
Homebrew 7.0 (September 2026) an Intel Mac is a Tier 3 configuration: Homebrew
builds no new bottles for it and stops running on it in or after September 2027
(https://docs.brew.sh/Support-Tiers). Its Apple Silicon bottles are built for
macOS 15 (Sequoia) and newer. Checked on 2026-12-01 against formulae.brew.sh:
``yosys``, ``verilator``, ``icarus-verilog``, ``graphviz``, ``podman``,
``python@3.12`` and ``pipx`` have bottles only for arm64 Sequoia, Tahoe and
Golden Gate (and Linux).

Without a bottle, ``brew install X`` at Homebrew's own prefix refuses
(``X: no bottle available!``), and at any other prefix it compiles X and its
dependencies, which takes hours and often fails. So LanEx asks Homebrew only
for a formula it can pour on this Mac, and otherwise says what LanEx does
instead, in plain words:

* Icarus Verilog and Verilator (the lint) run from the LibreLane image, like
  the flow's own tools;
* Graphviz only draws Yosys's optional ``.dot`` schematics, so it is left out
  with the reason;
* podman: podman's own installer page.

KLayout's Homebrew cask was disabled on 2026-10-12 because it fails macOS's
Gatekeeper check (every Mac, not only Intel), so LanEx no longer asks for it:
on a Mac KLayout opens from the LibreLane image in an XQuartz window.

``python@3.12`` and ``pipx`` are handled by ``scripts/install.sh``, which
gives a Mac with no Python 3.10+ a pinned, hash-checked CPython instead.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Tool key -> the homebrew-core formula LanEx would install for it.
FORMULA: Dict[str, str] = {
    "yosys": "yosys",
    "verilator": "verilator",
    "iverilog": "icarus-verilog",
    "graphviz": "graphviz",
    "podman": "podman",
}

# Tools that run from the LibreLane image when the Mac itself cannot have them.
IMAGE_TOOLS = ("iverilog", "verilator", "klayout")

# The macOS version behind each codename Homebrew uses in a bottle tag
# ("arm64_sequoia", "sonoma" = Intel). A tag pours on its own macOS and newer.
_CODENAMES: Dict[str, Tuple[int, ...]] = {
    "el_capitan": (10, 11), "sierra": (10, 12), "high_sierra": (10, 13),
    "mojave": (10, 14), "catalina": (10, 15), "big_sur": (11,),
    "monterey": (12,), "ventura": (13,), "sonoma": (14,), "sequoia": (15,),
    "tahoe": (26,), "golden_gate": (27,),
}

# Homebrew's own prefixes; bottles are built for these only.
_DEFAULT_PREFIX_ARCH = {"/opt/homebrew": "arm64", "/usr/local": "x86_64"}

_LABEL = {"yosys": "Yosys", "verilator": "Verilator", "iverilog": "Icarus Verilog",
          "graphviz": "Graphviz", "podman": "podman", "klayout": "KLayout"}

_INSTEAD = {
    "iverilog": ("LanEx runs Icarus Verilog from the LibreLane image instead: simulations "
                 "work once Docker and the image are set up in the Tools tab."),
    "verilator": ("LanEx checks your code with the LibreLane image's Verilator instead. A "
                  "Verilator simulation needs Verilator on the Mac itself, so simulate with "
                  "Icarus Verilog (Auto picks it), which runs from the image."),
    "yosys": ("LanEx uses the LibreLane image's Yosys instead, and yowasp-yosys (Yosys "
              "from pip) where it is installed."),
    "graphviz": ("Graphviz only draws the .dot schematics Yosys writes when SYNTH_SHOW is "
                 "on: download the .dot from the run's files and open it in any Graphviz "
                 "viewer. Nothing else in LanEx needs it."),
    "podman": "Use podman's own installer instead, or Docker Desktop.",
}

KLAYOUT_MESSAGE = (
    "Homebrew turned off its KLayout download on 12 October 2026 because it fails "
    "macOS's Gatekeeper check. On a Mac LanEx opens KLayout from the LibreLane image, "
    "in an XQuartz window (Tools tab, Open). For KLayout as a Mac app, download it "
    "from https://www.klayout.de/build.html."
)

_lock = threading.Lock()
_query_lock = threading.Lock()
_cache:Dict[Tuple[str, Tuple[int, ...]], Optional[Dict[str, List[str]]]] = {}


# ------------------------------------------------------------ bottle tags --
def tag_pourable(tag: str, arch: str, macos: Tuple[int, ...]) -> bool:
    """Can a bottle with this tag be poured by an *arch* Homebrew on *macos*?

    ``all`` pours everywhere; ``arm64_<name>`` needs Apple Silicon, a bare
    ``<name>`` an Intel (or Rosetta) Homebrew; the bottle's macOS must not be
    newer than this one. A codename this list does not know is a macOS newer
    than every one it knows."""
    if tag == "all":
        return True
    if tag.endswith("_linux"):
        return False
    if tag.startswith("arm64_"):
        tag_arch, name = "arm64", tag[len("arm64_"):]
    else:
        tag_arch, name = "x86_64", tag
    if tag_arch != arch:
        return False
    return _CODENAMES.get(name, (99,)) <= tuple(macos)


def pourable(files: Iterable[str], arch: str, macos: Tuple[int, ...]) -> bool:
    return any(tag_pourable(t, arch, macos) for t in files)


def brew_arch(brew: Optional[str]) -> Optional[str]:
    """``arm64`` / ``x86_64`` for a Homebrew at one of its own prefixes, else
    None. Homebrew builds bottles only for /opt/homebrew (Apple Silicon) and
    /usr/local (Intel; on Apple Silicon that is Homebrew under Rosetta, which
    gets the Intel bottles). Elsewhere it compiles nearly everything."""
    if not brew:
        return None
    for prefix, arch in _DEFAULT_PREFIX_ARCH.items():
        if brew == prefix + "/bin/brew":
            return arch
    return None


# ------------------------------------------------------------ the queries --
def _brew_and_macos() -> Tuple[Optional[str], Tuple[int, ...]]:
    from . import installer

    return installer._brew_path(), installer._macos_version()


def _query_bottles(brew: str, formulae: List[str]) -> Optional[Dict[str, List[str]]]:
    """``{formula: [bottle tags]}`` from ``brew info --json=v2`` (Homebrew's own
    copy of formulae.brew.sh), or None when it cannot say. A disabled formula
    has no tags: Homebrew will not install it."""
    env = dict(os.environ)
    env.update(HOMEBREW_NO_AUTO_UPDATE="1", HOMEBREW_NO_ANALYTICS="1",
               HOMEBREW_NO_ENV_HINTS="1", HOMEBREW_COLOR="0")
    try:
        proc = subprocess.run([brew, "info", "--json=v2", *formulae], capture_output=True,
                              text=True, timeout=90, stdin=subprocess.DEVNULL, env=env)
        data = json.loads(proc.stdout or "")
    except Exception:
        return None
    out: Dict[str, List[str]] = {}
    for f in data.get("formulae") or []:
        if not isinstance(f, dict) or not f.get("name"):
            continue
        files = (((f.get("bottle") or {}).get("stable") or {}).get("files") or {})
        out[f["name"]] = [] if f.get("disabled") else sorted(files)
    return out if out else None


def _bottles(brew: str, macos: Tuple[int, ...]) -> Optional[Dict[str, List[str]]]:
    """Once per Homebrew and macOS for the whole session. The Tools tab probes
    its rows in parallel: the first asks, the others wait for that answer."""
    key = (brew, tuple(macos))
    with _query_lock:
        with _lock:
            if key in _cache:
                return _cache[key]
        found = _query_bottles(brew, sorted(set(FORMULA.values())))
        with _lock:
            _cache[key] = found
        return found


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def can_pour(key: str, *, brew: Optional[str] = None,
             macos: Optional[Tuple[int, ...]] = None) -> bool:
    """True when ``brew install`` gets *key* from a bottle on this Mac.

    False when there is no Homebrew, it is not at one of its own prefixes, or
    it has no bottle for this chip and macOS. When Homebrew cannot be asked,
    today's rule stands in: Apple Silicon on macOS 15 or newer (an unknown
    macOS version is taken as new enough, never as a reason to refuse)."""
    formula = FORMULA.get(key)
    if not formula:
        return False
    if brew is None or macos is None:
        found_brew, found_macos = _brew_and_macos()
        brew = found_brew if brew is None else brew
        macos = found_macos if macos is None else macos
    arch = brew_arch(brew)
    if arch is None:
        return False
    version = tuple(macos) if macos else (99,)
    bottles = _bottles(brew, version)
    tags = bottles.get(formula) if bottles is not None else None
    if tags is None:
        return arch == "arm64" and version >= (15,)
    return pourable(tags, arch, version)


# --------------------------------------------------------------- messages --
def _why(brew: Optional[str], macos: Tuple[int, ...]) -> str:
    arch = brew_arch(brew)
    if not brew:
        return "Homebrew is not installed"   # (why_not words this case itself)
    if arch is None:
        return ("Homebrew ships ready-made builds only for its standard folder "
                "(/opt/homebrew or /usr/local), and this one is at " + os.path.dirname(
                    os.path.dirname(brew)))
    if arch == "x86_64":
        return ("Homebrew stopped making ready-made builds for Intel Macs in September 2026 "
                "(this includes Homebrew under Rosetta at /usr/local)")
    if macos and tuple(macos) < (15,):
        return ("Homebrew makes ready-made builds for macOS 15 and newer, and this Mac "
                "has macOS " + ".".join(str(x) for x in macos))
    return "Homebrew has no ready-made build of it for this Mac"


def why_not(key: str, *, brew: Optional[str] = None,
            macos: Optional[Tuple[int, ...]] = None, instead: bool = True) -> str:
    """One plain paragraph: why LanEx does not install *key* with Homebrew on
    this Mac, and (with *instead*) what it does instead."""
    if key == "klayout":
        return KLAYOUT_MESSAGE
    if brew is None or macos is None:
        found_brew, found_macos = _brew_and_macos()
        brew = found_brew if brew is None else brew
        macos = found_macos if macos is None else macos
    label = _LABEL.get(key, key)
    if not brew:
        head = (f"LanEx installs {label} on a Mac with Homebrew (https://brew.sh), which "
                "is not installed here.")
    else:
        head = (f"LanEx does not install {label} on this Mac: {_why(brew, macos)}, and "
                "building it here would take hours.")
    tail = _INSTEAD.get(key, "") if instead else ""
    return (head + " " + tail).strip()


def _other_route() -> bool:
    """conda or Nix is set up: LanEx's installer can get the tool from
    conda-forge / litex-hub / nixpkgs instead, all prebuilt for every Mac."""
    import shutil

    return any(shutil.which(c) for c in ("conda", "mamba", "nix"))


def tool_note(key: str) -> Optional[Dict[str, Any]]:
    """For the Tools tab on a Mac, when *key* cannot be installed on the Mac
    itself: ``{container_only | unavailable, note}``. None when it can."""
    if key not in ("klayout", "iverilog", "verilator", "graphviz") or _other_route():
        return None
    if key == "klayout":
        return {"container_only": True, "note": KLAYOUT_MESSAGE}
    if can_pour(key):
        return None
    if key == "graphviz":
        return {"unavailable": True, "note": why_not(key)}
    return {"container_only": True, "note": why_not(key)}


def missing_hint(key: str) -> Optional[str]:
    """On a Mac where LanEx cannot install *key* itself, the plain reason and
    what to do instead (for a message that would otherwise say "install it
    from the Tools tab"). None anywhere else, and when it can."""
    import sys

    if sys.platform != "darwin":
        return None
    try:
        note = tool_note(key)
    except Exception:
        return None
    return note.get("note") if note else None
