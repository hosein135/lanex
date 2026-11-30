# Copyright 2026 LanEx Contributors
# Licensed under the Apache License, Version 2.0
"""Which GTKWave is usable, and how LanEx provides one on macOS.

Homebrew offers no GTKWave a Mac can use any more:

* homebrew-core has no ``gtkwave`` formula (its ``tap_migrations.json`` still
  points the name at homebrew/cask) and the cask itself was deleted, so
  ``brew install gtkwave`` and ``brew install --cask gtkwave`` both fail;
* building upstream GTKWave needs Homebrew's GTK 3/4, and since September 2026
  Homebrew builds no bottles for Intel Macs, nor for Apple Silicon on macOS 14
  and older. There ``brew install gtk4`` compiles GTK and its stack from
  source: hours, and often a failure.

So on a Mac GTKWave runs the way LanEx already runs KLayout, Magic and the
OpenROAD GUI there: in a container, drawing into XQuartz. The image is small
(Debian + GTKWave, built on the Mac from this file's recipe) and pinned twice:
the base image by digest and every package by one dated Debian snapshot. It
works the same on Intel and Apple Silicon and on every macOS Docker Desktop
runs on. A launcher at ``$LANEX_HOME/tools/gtkwave/bin/gtkwave`` runs it, so the
rest of LanEx (the RTL IDE's "Open in GTKWave", the Tools tab, the doctor)
treats it as an ordinary GTKWave.

The old Homebrew cask also left a ``gtkwave`` launcher on PATH: a Perl script
that needs ``Switch.pm``, which modern macOS no longer ships, so it dies with a
Perl ``@INC`` error. A PATH lookup finds it and calls GTKWave installed. Here
only a working GTKWave counts, in this order:

* LanEx's container GTKWave, once it is set up;
* a Homebrew ``opt/gtkwave`` binary, for a Mac that has one from a tap;
* otherwise the PATH hit, unless it is the legacy Perl launcher.

Off macOS this is the ordinary user-bin lookup (the distribution's package).
"""

from __future__ import annotations

import hashlib
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------- the image --
# The base, by its multi-arch index digest (linux/amd64 and linux/arm64), so
# Intel and Apple Silicon Macs get the same Debian.
BASE_IMAGE = ("docker.io/library/debian:trixie-slim"
              "@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0")
# Every package from one dated snapshot of the Debian archive (it covers every
# architecture). apt checks each file against the archive's signed index. If
# the snapshot service cannot be reached the build falls back to the live
# archive and says so, as Windows Setup does with its Ubuntu snapshot.
DEBIAN_SNAPSHOT = "20261201T000000Z"

DOCKERFILE = f"""\
# LanEx: GTKWave for macOS, run in a container that draws into XQuartz.
FROM {BASE_IMAGE}
RUN set -eu; \\
    rm -f /etc/apt/sources.list.d/debian.sources; \\
    echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/{DEBIAN_SNAPSHOT} trixie main" \\
        > /etc/apt/sources.list; \\
    if ! apt-get -o Acquire::Retries=5 update; then \\
        echo "LanEx: snapshot.debian.org did not answer; using the live Debian archive" \\
             "(package versions may differ from the tested set {DEBIAN_SNAPSHOT})."; \\
        echo "deb http://deb.debian.org/debian trixie main" > /etc/apt/sources.list; \\
        apt-get -o Acquire::Retries=5 update; \\
    fi; \\
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=5 install -y \\
        --no-install-recommends gtkwave fonts-dejavu-core; \\
    apt-get clean; rm -rf /var/lib/apt/lists/*; \\
    if ldd /usr/bin/gtkwave | grep 'not found'; then exit 1; fi
"""

IMAGE_REPO = "lanex-gtkwave"
# The tag follows the recipe: a LanEx with a new recipe builds a new image.
IMAGE_TAG = f"{IMAGE_REPO}:{hashlib.sha256(DOCKERFILE.encode()).hexdigest()[:12]}"

# ---------------------------------------------------------------- messages --
INSTALL_HINT = ("On a Mac it runs in a small container (Docker and XQuartz), like "
                "LanEx's other viewers: click Install on GTKWave in the Tools tab "
                "(a minute or two; about 100 MB to download).")

# What the installer runs in the new image before it counts: GTKWave's package
# version, and every library the binary needs resolves. (`gtkwave --version`
# proves nothing here: GTKWave starts GTK first, so with no display it prints
# its usage and exits 0.)
IMAGE_CHECK = ("dpkg-query -W -f='${Version}' gtkwave"
               " && ! ldd /usr/bin/gtkwave | grep -q 'not found'")

BROKEN_MESSAGE = (
    "The GTKWave on this Mac is the old GTKWave app, which no longer runs on "
    "this version of macOS (it needs a Perl module macOS removed), and Homebrew "
    "no longer offers GTKWave. " + INSTALL_HINT + " Your old app is not touched."
)

NOT_INSTALLED_MESSAGE = "GTKWave is not installed. "

_BREW_PREFIXES = ("/opt/homebrew", "/usr/local")


# ----------------------------------------------------------------- places --
def install_dir() -> Path:
    """LanEx's GTKWave folder: the launcher, the build recipe, the marker."""
    from . import platform_env

    return platform_env.home() / "tools" / "gtkwave"


def launcher() -> Path:
    return install_dir() / "bin" / "gtkwave"


def _marker() -> Path:
    """Holds the image tag and GTKWave's version line once the image works."""
    return install_dir() / "image.txt"


def _read_marker() -> Dict[str, str]:
    try:
        lines = _marker().read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    return {"tag": lines[0].strip() if lines else "",
            "version": lines[1].strip() if len(lines) > 1 else ""}


def launcher_text(python: Optional[str] = None) -> str:
    py = python or sys.executable or "python3"
    return ("#!/bin/sh\n"
            "# Made by LanEx: runs GTKWave in its container (Docker + XQuartz).\n"
            f"exec {shlex.quote(py)} -m lanex.controller.gtkwave_mac --run \"$@\"\n")


def write_launcher() -> Path:
    """(Re)write the launcher for this LanEx's Python. Idempotent."""
    path = launcher()
    text = launcher_text()
    try:
        if path.read_text(encoding="utf-8") == text:
            return path
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o755)
    tmp.replace(path)
    return path


def container_ready() -> bool:
    """The image for this recipe was built and checked (no engine call: the
    answer must not depend on Docker Desktop running right now)."""
    return _read_marker().get("tag") == IMAGE_TAG


# ------------------------------------------------------------ native ones --
def _formula_candidates() -> List[str]:
    return [f"{p}/opt/gtkwave/bin/gtkwave" for p in _BREW_PREFIXES]


def _executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def is_legacy_launcher(path: Optional[str]) -> bool:
    """True for the legacy cask's Perl launcher (or anything inside gtkwave.app
    that resolves to it)."""
    if not path:
        return False
    try:
        real = os.path.realpath(path)
    except Exception:
        real = path
    in_app = "gtkwave.app/" in real.replace("\\", "/").lower()
    try:
        with open(real, "rb") as f:
            head = f.read(256)
    except Exception:
        # Unreadable: only the cask's bundle is presumed to be the old launcher.
        return in_app
    return head.startswith(b"#!") and b"perl" in head.split(b"\n", 1)[0]


def _path_hit() -> Optional[str]:
    from . import platform_env

    return platform_env.resolve_user_bin("gtkwave")


def resolve() -> Optional[str]:
    """Path of a usable gtkwave command, or None."""
    if sys.platform != "darwin":
        return _path_hit()
    if container_ready():
        try:
            return str(write_launcher())
        except OSError:
            pass
    for cand in _formula_candidates():
        if _executable(cand) and not is_legacy_launcher(cand):
            return cand
    hit = _path_hit()
    if hit and not is_legacy_launcher(hit) and Path(hit) != launcher():
        return hit
    return None


def status() -> Dict[str, Any]:
    """``{ready, path, legacy, message, container, version}``; *legacy* is the
    broken launcher's path when one is shadowing PATH."""
    path = resolve()
    legacy = None
    if sys.platform == "darwin":
        hit = _path_hit()
        if hit and is_legacy_launcher(hit):
            legacy = hit
    container = bool(path) and sys.platform == "darwin" and Path(path) == launcher()
    msg = ""
    if not path:
        if legacy:
            msg = BROKEN_MESSAGE
        elif sys.platform == "darwin":
            msg = NOT_INSTALLED_MESSAGE + INSTALL_HINT
        else:
            msg = NOT_INSTALLED_MESSAGE + "Install it from the Tools tab."
    return {"ready": bool(path), "path": path, "legacy": legacy, "message": msg,
            "container": container,
            "version": _read_marker().get("version", "") if container else ""}


# ------------------------------------------------------------- the engine --
def _engine() -> Dict[str, Any]:
    """``{ready, engine, env, sg_wrap}`` from the Tools tab's engine check."""
    from . import tools as tools_mod

    try:
        return tools_mod.resolve_engine() or {}
    except Exception:
        return {}


def _engine_argv(res: Dict[str, Any], argv: List[str]) -> List[str]:
    if res.get("sg_wrap"):
        from . import tools as tools_mod

        return tools_mod.sg_wrap_argv(argv)
    return argv


ENGINE_NEEDED = ("GTKWave runs in a container on a Mac, and Docker is not running. "
                 "Start Docker Desktop (LanEx's Tools tab can start it), then try again.")


def build_argv(engine: str, build_dir: Path) -> List[str]:
    return [engine, "build", "--pull=false", "-t", IMAGE_TAG, str(build_dir)]


def write_recipe() -> Path:
    """The Dockerfile in its own folder (the build context is only that file)."""
    d = install_dir() / "image"
    d.mkdir(parents=True, exist_ok=True)
    (d / "Dockerfile").write_text(DOCKERFILE, encoding="utf-8")
    return d


def save_marker(version: str) -> None:
    _marker().parent.mkdir(parents=True, exist_ok=True)
    _marker().write_text(f"{IMAGE_TAG}\n{version.strip()}\n", encoding="utf-8")


def _mounts(args: List[str], cwd: str) -> List[str]:
    """``-v d:d`` for the working folder and the folder of every file named on
    the command line, at the same path, so the paths in the arguments (the
    dump, the .gtkw save file) mean the same inside. Nested folders are covered
    by their parent; nothing else of the Mac is visible to the container."""
    dirs: List[Path] = []
    for raw in [cwd, *[a for a in args if a and not a.startswith("-")]]:
        try:
            p = Path(raw).expanduser().resolve()
        except Exception:
            continue
        if p.is_file():
            p = p.parent
        if p.is_dir() and str(p) != "/":
            dirs.append(p)
    keep: List[Path] = []
    for d in sorted(set(dirs), key=lambda x: len(x.parts)):
        if not any(d == k or k in d.parents for k in keep):
            keep.append(d)
    out: List[str] = []
    for d in keep:
        out += ["-v", f"{d}:{d}"]
    return out


def run_argv(engine: str, args: List[str], cwd: str) -> List[str]:
    """``<engine> run … lanex-gtkwave:<tag> gtkwave <args>`` with the display,
    the person's user and the folders the arguments name."""
    from . import container_tools as ct

    argv = [engine, "run", "--rm", "--init"]
    argv += ct.user_flags(engine)
    argv += ct._x11_flags(engine)
    # GTK in a container has no accessibility bus; without this it warns once.
    argv += ["-e", "HOME=/tmp", "-e", "NO_AT_BRIDGE=1"]
    argv += _mounts(args, cwd)
    try:
        if Path(cwd).is_dir():
            argv += ["-w", str(Path(cwd).resolve())]
    except Exception:
        pass
    return argv + [IMAGE_TAG, "gtkwave", *args]


def _only_version(args: List[str]) -> bool:
    return bool(args) and all(a in ("--version", "-V", "--help", "-h") for a in args)


def precheck(*, need_display: bool = True) -> Dict[str, Any]:
    """What a launch needs: a running engine, the image, a display. Returns
    ``{ok, engine, env, sg_wrap}`` or ``{ok: False, need, error, action?}`` in
    the shape the UI already handles (Install / Restart XQuartz offers)."""
    res = _engine()
    if not res.get("ready"):
        return {"ok": False, "need": "engine", "error": ENGINE_NEEDED}
    engine = res.get("engine") or "docker"
    from . import container_tools as ct

    if not ct._image_present(engine, IMAGE_TAG, sg_wrap=bool(res.get("sg_wrap"))):
        return {"ok": False, "need": "gtkwave",
                "error": "GTKWave's container is not set up on this Mac. " + INSTALL_HINT}
    if need_display:
        if sys.platform == "darwin":
            ready = ct.ensure_xquartz()
            if not ready.get("ok"):
                return ready
        else:
            disp = ct.display_available()
            if not disp.get("ok"):
                return {"ok": False, "need": "display", "error": disp.get("reason", "no display")}
    return {"ok": True, "engine": engine, "env": res.get("env") or {},
            "sg_wrap": bool(res.get("sg_wrap"))}


def run(args: List[str]) -> int:
    """The launcher's body: check, then run GTKWave in its container. Errors go
    to stderr in plain words (the viewer log the page shows)."""
    pre = precheck(need_display=not _only_version(args))
    if not pre.get("ok"):
        sys.stderr.write((pre.get("error") or "GTKWave could not start.") + "\n")
        return 1
    import subprocess

    env = os.environ.copy()
    env.update(pre.get("env") or {})
    if sys.platform == "darwin":
        from . import container_tools as ct

        ct._darwin_allow_x11_clients(env)
    argv = _engine_argv(pre, run_argv(pre["engine"], args, os.getcwd()))
    try:
        return subprocess.call(argv, env=env)
    except OSError as ex:
        sys.stderr.write(f"Could not run {argv[0]}: {ex}\n")
        return 1


def remove_build() -> List[str]:
    """Delete LanEx's own GTKWave folder (and the source tree a development
    build of LanEx may have left). Never the user's old app. Returns the paths
    removed."""
    import shutil

    removed = []
    for d in (install_dir(), install_dir().parent / "gtkwave-src",
              install_dir().parent / "gtkwave.new"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
            removed.append(str(d))
    return removed


def _main(argv: List[str]) -> int:
    if argv[:1] == ["--run"]:
        return run(argv[1:])
    sys.stderr.write("usage: python -m lanex.controller.gtkwave_mac --run [gtkwave args]\n")
    return 2


if __name__ == "__main__":  # the launcher
    raise SystemExit(_main(sys.argv[1:]))
