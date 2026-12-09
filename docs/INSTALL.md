# Installing LanEx

LanEx installs on Linux and macOS with one command. This page is the long version of the [README](../README.md#install).

- [Linux and macOS](#linux-and-macos)
  - [Easiest — one command](#easiest--one-command-that-just-works-start-here-if-unsure)
  - [Manual install per distro](#manual-install--pick-the-row-that-matches-your-machine)
  - [After installing — the Tools tab](#after-installing--the-tools-tab-finishes-the-job)
- [Updating](#updating-lanex)
- [Uninstalling](#uninstalling-lanex)
- [Troubleshooting](#troubleshooting)
- [Environment variables](#environment-variables)

---

## Linux and macOS

> **Recommended toolchain: pull the container image.** LibreLane publishes an
> official image with **every EDA tool baked in at the exact versions the flow
> was tested against** (OpenROAD · Yosys · Magic · KLayout · Netgen · Verilator).
> One download — `lanex --pull-image`, or **Tools → Pull image** in the app — and
> you need **no native EDA installs at all**, on every supported platform. Native
> tool installs are the advanced path; version-mismatch bugs (a system Yosys or
> Magic too old/new for your LibreLane) simply can't happen with the image.

**Supported platforms** (the same set LibreLane supports): Linux and macOS
(**13 Ventura or newer**, Intel and Apple Silicon alike — current Docker
Desktop and podman's VM both need 13+).

> **Prerequisites:** Python ≥ 3.10. Docker or Podman is recommended but
> **optional** — LanEx can install an engine for you (you confirm the password
> prompt in your terminal if the system package needs `sudo`).

### Easiest — one command that just works (start here if unsure)

New here, or you just want it running? This single line works on **any major
Linux distro (Debian/Ubuntu, Fedora, Arch, openSUSE, …) and on macOS**. It
detects your system, installs the packages a fresh machine is missing, installs
LanEx with the tested Python package versions in `lanex/data/constraints.txt`,
and puts the `lanex` command on your PATH. Safe to re-run; **a re-run also
upgrades LanEx in place**.

```bash
curl -fsSL https://raw.githubusercontent.com/lanex-eda/lanex/main/scripts/install.sh | bash
```

In a terminal it opens an interactive installer with these
choices: **Recommended** (Docker, the version-matched LibreLane image pinned by
digest, Verilator, Icarus Verilog, GTKWave, Graphviz, GDS3D and sky130A),
**Custom** (pick the engine, each tool, each PDK and extra libraries),
**Minimal** (the app only) or **Complete** (every tool and PDK). It shows the
download and disk size first, asks for your sudo password once, then installs
with a progress view and a log file. Arrow keys, Space, Enter and Esc drive it;
`q` quits before anything is installed.

Unattended (CI, scripts, no terminal), name the profile up front:

```bash
curl -fsSL https://raw.githubusercontent.com/lanex-eda/lanex/main/scripts/install.sh | bash -s -- --profile recommended
```

`--profile complete` and `--profile minimal` work the same way, and
`--choices <file>` takes a Custom selection saved by an earlier run
(`~/.lanex/setup-choices.json`). Without a terminal and without a profile it
installs only the app, with plain line-by-line output, and pre-pulls the
LibreLane image if Docker or Podman is already there.

<details>
<summary>Installer knobs (environment variables)</summary>

| Variable | Effect |
|---|---|
| `LANEX_REF=<branch, tag or SHA>` | install that version of LanEx (default: the release the installer belongs to; `LANEX_REF=main` for the newest unreleased code) |
| `LANEX_REPO=<owner/name>` | install from a fork |
| `LANEX_UNPINNED=1` | newest compatible Python packages instead of the tested pins (librelane and ciel stay exact) |
| `LANEX_NO_UI=1` | plain output even in a terminal |
| `LANEX_ASCII=1` / `NO_COLOR=1` | no Unicode glyphs / no colour in the interactive installer |
| `LANEX_SKIP_PULL=1`, `LANEX_SKIP_GDS3D=1` | skip the image pre-pull / GDS3D in the plain (no profile) path |
| `LANEX_NO_PIPX=1` | install into `~/.lanex/venv` instead of pipx |

The tested package versions are `lanex/data/constraints.txt` at the same
ref as the source. On Python 3.10 (Ubuntu 22.04) one of them needs 3.11, so the
installer says so and falls back to the newest versions that fit.
</details>

No `curl` on a fresh box? `wget` works the same:

```bash
wget -qO- https://raw.githubusercontent.com/lanex-eda/lanex/main/scripts/install.sh | bash
```

Every step in it has a fallback (no `pipx` package on your distro → pip → a
plain built-in virtualenv; a dependency needs compiling → it installs the
compilers and retries; …), so it lands on any supported machine. Don't prefix
it with `sudo` — it asks for sudo itself only where needed, and refuses to run
under `sudo` outright (that's how installs end up in root's home).


Then launch the cockpit:

```bash
lanex
```

The UI opens automatically in its **own app window** — a standalone window with
its own taskbar entry, no tabs and no URL bar (it uses your installed
Chrome/Edge/Chromium for the rendering; with none installed it falls back to a
normal browser tab, and `lanex --tab` forces the tab). That's it. **If anything in the manual options
below looks confusing, just use this; it's built to work out of the box on any
supported machine.** If you **already run LibreLane** in your own environment,
use row 4 below instead, so LanEx shares that environment.

### Manual install — pick the row that matches your machine

Each row is **complete on its own** — copy the whole block, top to bottom, from
a fresh terminal. They intentionally repeat shared steps so you never have to
stitch two rows together.

<table>
<tr><th align="left" width="235">Your situation</th><th align="left">Install commands (self-contained)</th></tr>

<tr><td><b>1 · Debian / Ubuntu-family Linux</b><br><sub>native <i>or</i> WSL2; nothing installed yet — the recommended path</sub></td>
<td>

```bash
# 1. system packages a fresh/minimal image is missing
sudo apt update && sudo apt install -y pipx python3-venv git xfonts-base libgl1 libgl1-mesa-dri libegl1
# 2. put pipx-installed commands on your PATH (future shells AND this one)
pipx ensurepath; export PATH="$HOME/.local/bin:$PATH"
# 3. install LanEx straight from the repo tarball (no git needed;
#    once LanEx is on PyPI this simply becomes: pipx install lanex)
pipx install https://github.com/lanex-eda/lanex/archive/refs/heads/main.tar.gz
# 4. optional: pre-pull the version-matched LibreLane image (needs Docker/Podman;
#    skip if you have neither — the in-app Tools tab installs an engine for you)
lanex --pull-image
# 5. launch
lanex
```

(The [one-line installer](#easiest--one-command-that-just-works-start-here-if-unsure)
runs these steps for you — plus fallbacks for machines where one of them
fails — and upgrades on re-run. It also installs the exact Python package
versions this release was tested with; to get those in any manual row, put
`PIP_CONSTRAINT=https://raw.githubusercontent.com/lanex-eda/lanex/main/lanex/data/constraints.txt`
in front of the `pipx install` command. Python 3.11+ only: Ubuntu 22.04's 3.10
can't take one of the pins.)

Why `pipx` and not `pip`: Ubuntu 23.04+ (including every current WSL Ubuntu)
refuses `pip install` outside a virtualenv (PEP 668 — see
[Troubleshooting](#troubleshooting)). `pipx` gives LanEx its own isolated venv
and puts `lanex` on your PATH. The apt line pre-installs the X11 fonts and Mesa
GL drivers that minimal images ship without — missing them is why desktop
viewers open blank windows or crash.</td></tr>

<tr><td><b>2 · Fedora / Arch / other Linux</b><br><sub>no LibreLane yet, Python ≥ 3.10</sub></td>
<td>

```bash
# 1. pipx + the Mesa GL drivers/fonts desktop viewers need (pick your distro)
sudo dnf install -y pipx git mesa-dri-drivers xorg-x11-fonts-misc      # Fedora
# sudo pacman -S --needed python-pipx git mesa xorg-fonts-misc base-devel  # Arch
# 2. PATH, then install LanEx from the repo tarball (PyPI once published)
pipx ensurepath; export PATH="$HOME/.local/bin:$PATH"
pipx install https://github.com/lanex-eda/lanex/archive/refs/heads/main.tar.gz
# 3. launch (add `lanex --pull-image` first if you have Docker/Podman)
lanex
```

No `pipx` package? `python3 -m pip install --user pipx` first. Arch note: its
Python is very new, so pip may compile one dependency from source — that's why
the `base-devel` group is in the pacman line. (LanEx also offers the missing GL
drivers as a one-click fix from the Tools tab when a viewer needs them.)</td></tr>

<tr><td><b>3 · macOS</b><br><sub>Python ≥ 3.10, no LibreLane yet</sub></td>
<td>

```bash
# 1. pipx via Homebrew (macOS's bundled Python is 3.9 — too old — so use brew's)
brew install pipx
pipx ensurepath; export PATH="$HOME/.local/bin:$PATH"
# 2. install LanEx from the repo tarball (PyPI once published)
pipx install https://github.com/lanex-eda/lanex/archive/refs/heads/main.tar.gz
# 3. launch (Container engine recommended — install one of:)
#    brew install --cask docker-desktop   # then open Docker.app once
#    brew install podman && podman machine init && podman machine start
lanex
```

No Homebrew? Install it first: https://brew.sh (one command). LibreLane's heavy
tools run in the container image, so Docker/Podman is the smooth path on macOS;
the Tools tab can install one for you (it handles the Docker.app first-run and
the podman VM setup). Desktop layout viewers launched <i>from the container</i>
(KLayout/Magic/OpenROAD) additionally need XQuartz. The installer sets it up
when you pick a container engine, and LanEx starts it when a viewer opens; see
the troubleshooting entry below if a viewer still says "no display".</td></tr>

<tr><td><b>4 · You already run LibreLane</b><br><sub>in a venv / conda env</sub></td>
<td>

```bash
# activate your existing librelane env FIRST, then, from a clone of this repo:
git clone https://github.com/lanex-eda/lanex && cd lanex
pip install .               # plain pip is correct INSIDE an activated env
lanex
```

PEP 668 only guards the <i>system</i> interpreter — plain <code>pip</code> is
correct (and pipx would be <i>wrong</i>) inside your env: LanEx must share the
environment to see your <code>librelane</code> and native toolchain. Use the
<b>Local tools</b> engine for your native tools, or <b>Container</b> for
<code>librelane --dockerized</code>. Nothing extra to install.</td></tr>
</table>

**Do not** use `pip install --break-system-packages` (it can corrupt your
distro's Python), and do not use `pipx install -e .` (an editable install breaks
silently if you later move or delete the clone).

### After installing — the Tools tab finishes the job

<table>
<tr><th align="left" width="220">You need</th><th align="left">One click away</th></tr>

<tr><td><b>The EDA toolchain</b></td>
<td>Tools tab → <b>Install the toolchain (recommended)</b>. One click pulls the version-matched LibreLane container image; keep the <b>Container</b> engine selected and you're done — zero native tool installs.<br><br><b>No Docker or Podman?</b> The same card installs one for you first, then pulls the image, all in one go. It uses your system's own signed packages (<code>apt install podman</code> or <code>docker.io</code>; <code>dnf install podman</code> or <code>moby-engine</code> on Fedora) and never pipes a script to root; on macOS it installs Docker Desktop or podman through Homebrew, which checks every download (podman <i>including</i> its one-time <code>podman machine</code> VM setup). Without Homebrew it shows the vendor's own download page and the steps instead of installing an unchecked download, and Docker Desktop's subscription agreement is yours to read and accept in Docker's own window; LanEx never accepts it for you; you confirm the password prompt in your terminal (on macOS, a native password dialog). After installing, LanEx <b>starts</b> the engine and waits for it — an installed-but-not-running engine gets a one-click <b>Start</b> on the runtime card.</td></tr>

<tr><td><b>Recommended extras</b><br><sub>optional niceties</sub></td>
<td>The Tools tab's <b>Recommended extra tools</b> group one-click-installs <b>Icarus Verilog</b> (RTL simulation in the IDE), <b>Graphviz</b> (synthesis schematics), <b>GTKWave</b> (the RTL IDE's "Open in GTKWave" desktop waveform viewer — launched with the simulation's signals already on screen), and <b>GDS3D</b> (3D layout viewer — built from source on Linux with all its X11/GL dependencies handled; on macOS the prebuilt app from the GDS3D repo is installed, which on Apple Silicon runs under Rosetta 2: <code>softwareupdate --install-rosetta</code>). The one-line installer sets up GTKWave and GDS3D for you automatically (skip with <code>LANEX_SKIP_GDS3D=1</code>); a failed extra never blocks the install — retry any time from the Tools tab, or headlessly with <code>lanex --install-tool gds3d</code> / <code>lanex --install-tool gtkwave</code>. System packages that need <code>sudo</code> prompt for your password in the launch terminal — LanEx never asks for your password in the browser.</td></tr>
</table>

### Updating LanEx

New releases are published as versioned packages, so an update is deliberate —
you stay on your current version until you choose to move up. Update the way you
installed:

<table>
<tr><th align="left" width="235">How you installed</th><th align="left">Update command</th></tr>

<tr><td><b>One-line installer</b></td>
<td>Re-run the same line — it upgrades in place:<br>

```bash
curl -fsSL https://raw.githubusercontent.com/lanex-eda/lanex/main/scripts/install.sh | bash
```

</td></tr>

<tr><td><b>pipx (from the repo tarball)</b></td>
<td>

```bash
pipx install --force https://github.com/lanex-eda/lanex/archive/refs/heads/main.tar.gz
```

(`--force` is what makes it an upgrade — a plain `pipx upgrade` sees the same
version number in the tarball and does nothing.)</td></tr>

<tr><td><b>pipx (from PyPI)</b></td>
<td>

```bash
pipx upgrade lanex
```
</td></tr>

<tr><td><b>pipx (from a git clone)</b></td>
<td>

```bash
cd lanex && git pull && pipx install . --force
```
</td></tr>

<tr><td><b>pip inside your own env</b></td>
<td>

```bash
cd lanex && git pull && pip install . --force    # from a clone, in the activated env
```
</td></tr>

<tr><td><b>Want the newest, unreleased code?</b><br><sub>testers / bleeding edge</sub></td>
<td>

```bash
pipx install "git+https://github.com/lanex-eda/lanex@main" --force
```

Tracks the tip of `main` — newer than any release, but not yet version-blessed.</td></tr>
</table>

After updating, if the LibreLane engine version moved, re-pull the matched image
from the **Tools** tab (or `lanex --pull-image`) so the container stays in lockstep.
Check your installed version any time with `pipx list` (or `pip show lanex`).

### Uninstalling LanEx

**macOS and Linux: one command.**

```bash
curl -fsSL https://raw.githubusercontent.com/lanex-eda/lanex/main/scripts/install.sh | bash -s -- --uninstall
```

It lists everything with its size, then removes LanEx's settings, logs, app-window
profile, download cache and shortcut, the program itself, the `lanex` command and
the PATH line the installer added. It **keeps your projects** (it says where) and
**asks** about the PDKs and the LibreLane container image, because another
LibreLane on the same computer may use them.

| Option | Effect |
|---|---|
| `--dry-run` | list what would be removed, remove nothing |
| `--yes` | do not ask (removes only the defaults, plus what the options below name) |
| `--remove-pdks`, `--remove-image`, `--all` | also remove the PDKs / the container image / both |
| `--remove-projects` | also delete the projects folder |

`lanex --uninstall` (same options) removes only LanEx's data and keeps the program.
Docker, Homebrew/apt tools and other programs LanEx helped you install are never
touched; layer 3 below shows how to remove those.

**By hand**, if you prefer — three layers: the app, its data, and the heavy things
it *helped* you install (the container image, PDKs, EDA tools). Do as many as you
want; each is independent.

**1 · Remove the app** — match how you installed:

<table>
<tr><th align="left" width="235">How you installed</th><th align="left">Remove command</th></tr>

<tr><td><b>pipx</b> (one-line installer, tarball, PyPI, or git)</td>
<td>

```bash
pipx uninstall lanex
```
</td></tr>

<tr><td><b>pip inside your own env</b></td>
<td>

```bash
pip uninstall lanex
```
</td></tr>

<tr><td><b>venv fallback</b> (installer used this when pipx was unavailable)</td>
<td>

```bash
rm -rf ~/.lanex/venv
sudo rm -f /usr/local/bin/lanex     # only if the installer made this symlink
```
</td></tr>
</table>

If the installer added a `PATH` line for `~/.local/bin` to your `~/.bashrc` /
`~/.zshrc`, delete that line too (harmless if left).

**2 · Remove LanEx's data** (settings, saved cells/macros overlays, the built
GDS3D copy, the image digest lock, the app-window profile):

```bash
rm -rf ~/.lanex ~/.cache/lanex
rm -rf ~/Applications/LanEx.app                       # macOS shortcut, if made
rm -f ~/.local/share/applications/lanex.desktop        # Linux shortcut, if made
```

`~/.lanex` holds settings, logs, the app-window profile and tools LanEx built;
`~/.cache/lanex` holds PDK downloads that did not finish installing. Your designs
are in `~/lanex-projects` unless you chose another folder; delete it only if you
no longer want them.

**3 · Remove the heavy things LanEx installed for you** (all optional — skip any
you still use elsewhere):

```bash
# The LibreLane container image (~10 GB) — the tag matches your LibreLane version
docker rmi $(docker images -q ghcr.io/librelane/librelane)     # or: podman rmi …

# EDA tools installed from the Tools tab (only the ones you added)
brew uninstall --cask docker-desktop klayout      # macOS
brew uninstall podman yosys verilator icarus-verilog graphviz gtkwave
sudo apt remove yosys iverilog verilator graphviz gtkwave klayout   # Debian/Ubuntu

# PDKs (downloaded by ciel — SHARED with a native LibreLane install; only
# remove if you don't use LibreLane outside LanEx)
rm -rf ~/.ciel ~/.volare
```

On macOS, `podman machine rm` deletes podman's Linux VM before
`brew uninstall podman` if you want the disk back. Docker Desktop can also be
removed from **Applications** or via its own **Troubleshoot → Uninstall**.

### Troubleshooting

<details>
<summary><b><code>error: externally-managed-environment</code> when running <code>pip install</code></b></summary>

That is Ubuntu 23.04+/Debian 12+ enforcing [PEP 668](https://peps.python.org/pep-0668/):
the system Python refuses package installs that could break distro tooling.

```
error: externally-managed-environment

× This environment is externally managed
╰─> To install Python packages system-wide, try apt install python3-xyz ...
```

Fix: install with **pipx** (install row 1) or inside a **venv/conda env**
(install row 3). Never use `--break-system-packages`.
</details>

<details>
<summary><b><code>Could not get lock /var/lib/dpkg/lock-frontend</code> during install (Ubuntu/WSL)</b></summary>

A freshly booted Ubuntu/WSL runs `unattended-upgrades` in the background for a
few minutes, holding the apt lock. The one-line installer waits for it
automatically (up to 5 minutes). If you're running apt by hand, just wait a
minute and retry — never delete the lock file.
</details>

<details>
<summary><b><code>No matching distribution found for lanex</code> / pip says it needs Python &gt;= 3.10</b></summary>

Your `python3` is older than 3.10 (Ubuntu 20.04 ships 3.8, RHEL/CentOS 9 ships
3.9, macOS's bundled one is 3.9). Fixes: use a current distro release
(Ubuntu 22.04+/Debian 12+ — on WSL: `wsl --install -d Ubuntu-24.04`);
RHEL-family: `sudo dnf install python3.11`, then
`pipx install --python python3.11 …`; macOS: `brew install python`.
</details>

<details>
<summary><b>Install fails while "building wheels" for a dependency (often on Arch / very new Python)</b></summary>

A dependency (e.g. LibreLane's `lln-libparse`) has no prebuilt wheel for a very
new Python version, so pip compiles it — which needs a C/C++ toolchain. The
one-line installer detects this, installs the compilers, and retries by itself.
Doing it by hand: `sudo pacman -S --needed base-devel` (Arch) /
`sudo apt install build-essential python3-dev` (Debian/Ubuntu) /
`sudo dnf install gcc gcc-c++ make python3-devel` (Fedora), then re-run the
install command.
</details>

<details>
<summary><b>A desktop tool (GDS3D / KLayout / OpenROAD GUI / GTKWave) opens a blank window, hangs, or the title says <code>[WARN: COPY MODE]</code> (WSL)</b></summary>

Four known causes, all handled or handleable:

1. **Missing Mesa GL drivers** — fresh minimal WSL/Ubuntu images ship without
   `libgl1-mesa-dri`, leaving GL apps with **no renderer at all** (even software
   rendering needs it). LanEx detects this before a launch and offers a
   one-click install; manually it's
   `sudo apt-get install -y libgl1 libgl1-mesa-dri libegl1`
   (Fedora: `sudo dnf install mesa-dri-drivers`; Arch: `sudo pacman -S mesa`).
2. **Non-interactive launch** — WSLg only brings up its GUI bridge for
   interactive shells. Start LanEx with `bash -ic`, not `bash -c`.
   Don't set `LANEX_HW_GL`/`LIBRELANE_GUI_WSL_HW_GL` in a WSL
   launcher unless your WSLg GPU bridge is known-healthy — it opts out of the
   safe software-GL default below and is what makes hardware GL deadlock on a
   poisoned bridge.
3. **Stale WSLg vGPU** after the Windows host sleeps or its graphics driver
   resets. LanEx defaults GL tools to CPU (software) rendering on WSL so this
   rarely matters; the cold-boot fix is `wsl --update` then `wsl --shutdown`
   from a Windows terminal.
4. **GTK's Wayland backend** — GTK3 apps (GTKWave) pick WSLg's Wayland path
   first, and that path is the one that degrades to a blank taskbar-only
   window titled `[WARN: COPY MODE]`. LanEx pins GTK (and Qt) launches to the
   X11/XWayland transport on WSL — the same route every other tool uses — so
   this is automatic; `LANEX_WAYLAND=1` opts back into Wayland if you want it.

GL rendering overrides (set in your environment before launching):
`LANEX_HW_GL=1` forces hardware GL everywhere (skips the WSL software-GL
default, native *and* container launches); `LANEX_SOFTWARE_GL=1` forces
software GL even outside WSL (broken native GPU stacks, remote X, VNC).

**Tiny viewer windows on a HiDPI screen (4K laptop, 150-200 % scaling).**
WSLg draws Linux X11 apps 1:1 in physical pixels at 96 DPI, so without help
they open at about half the size of the Windows UI. LanEx reads the Windows
display scale (from WSLg's own log, falling back to the registry) at every
launch and sets each toolkit's scale: `QT_SCALE_FACTOR` for KLayout and the
OpenROAD GUI, `GDK_SCALE` + `GDK_DPI_SCALE` for GTKWave, a startup script that
enlarges the fonts for Magic and Netgen (Tk has no variable), and
`XCURSOR_SIZE`. Apps re-render at the larger size, so text stays sharp, and
nothing global changes (no `.wslgconfig`, no `wsl --shutdown`). Native Linux
desktops keep their own scale settings, which container launches now inherit.
GDS3D draws with fixed X11 bitmap fonts and a fixed 1024x768 window, so it is
not scaled; maximize it. Override with `LANEX_VIEWER_SCALE=1.5` (or `150`),
or turn scaling off with `LANEX_VIEWER_SCALE=1`. Your own `GDK_SCALE` /
`QT_SCALE_FACTOR` always win.
</details>

<details>
<summary><b>Container viewers (KLayout / Magic / OpenROAD GUI) say "no display" on macOS</b></summary>

Tools running *inside* the container are Linux X11 apps; on macOS they draw
into **XQuartz**, reached over TCP. LanEx handles it:

- **Install:** `install.sh` installs XQuartz (`brew install --cask xquartz`,
  which asks for your password) whenever you choose Docker or Podman, and
  turns on "Allow connections from network clients". If that step failed, the
  viewer button offers **Install XQuartz** (macOS shows its own password
  dialog), or run the command yourself.
- **Start:** when you open a viewer, LanEx starts XQuartz if it is not
  running, waits for it, runs `xhost +localhost`, then opens the viewer.
- **Already running without network clients:** XQuartz reads that setting
  only when it starts, so the viewer button offers **Restart XQuartz and
  open**. That closes any XQuartz windows you have open, which is why LanEx
  asks first.

Doing it by hand, if you prefer:

```bash
brew install --cask xquartz
defaults write org.xquartz.X11 nolisten_tcp -bool false
open -a XQuartz            # quit and reopen it if it was already running
xhost +localhost           # in an XQuartz terminal
```

The built-in Layout tab and all flow runs work without XQuartz; this only
affects the interactive desktop viewers launched from the container.
</details>

<details>
<summary><b>Docker/Podman install fails or the engine stays "not usable" (macOS)</b></summary>

* **Engine installed but "not usable" / `cannot connect to … docker.sock`** —
  on macOS the docker daemon only runs **while the Docker Desktop app is
  running** (same for podman's machine VM). Click **Start Docker Desktop** (or
  **Start podman machine**) on the Tools runtime card — LanEx opens the app,
  waits for the daemon, and continues; **Pull image** does the same start
  automatically. On Docker Desktop's very first launch, approve its own
  prompts in the Docker window (that first boot can take a minute or two).
* **`sudo: a terminal is required to read the password`** during
  `brew install --cask docker-desktop` — the cask needs admin rights to link
  Docker's CLI tools into `/usr/local`, and there's no terminal when LanEx runs
  from the app window/pipx. LanEx now points Homebrew at a graphical password
  prompt (a macOS dialog appears — enter your login password). If it still fails,
  install Docker Desktop from
  [docker.com](https://docs.docker.com/desktop/setup/install/mac-install/), open
  it once, then click **Pull image**.
* **`error getting credentials … "docker-credential-desktop": executable file
  not found in $PATH`** when pulling — Docker stores credentials via a helper
  that lives inside `Docker.app` and isn't always on `PATH`. LanEx adds Docker's
  bundled bin dir to `PATH` and, if the helper still can't be found, retries the
  pull without it (the LibreLane image is public, so no login is needed). Manual
  fix: run Docker Desktop once (it symlinks the helper into `/usr/local/bin`), or
  pull with a `DOCKER_CONFIG` pointed at a config that has no `"credsStore"` line.
* **`Error: It seems there is already a Binary at '/usr/local/bin/docker-credential-…'`** —
  leftovers from a previous Docker install. LanEx retries with `--force`
  automatically; manually: `brew install --cask docker-desktop --force`.
* **`Error: podman: no bottle available!`** — your Homebrew configuration is
  "Tier 3" (an OS/CPU combo brew stopped prebuilding for, e.g. an Intel Mac on
  a recent macOS). LanEx now falls back automatically to podman's **official
  installer package** (prebuilt for both Intel and Apple Silicon, installs to
  `/opt/podman`) — no Go toolchain, no source build. Manual equivalent:
  download the `.pkg` from [podman.io](https://podman.io/docs/installation).
* **No Homebrew at all** — not a blocker: the Docker card falls back to the
  official **Docker Desktop DMG** (silent install via Docker's bundled
  installer CLI) and the podman card to the official `.pkg`.
* **podman installed but "not usable"** — podman on macOS runs containers in a
  VM that must exist and be running: `podman machine init && podman machine
  start` (LanEx's one-click podman install does this for you, and the runtime
  card's **Start podman machine** re-boots it later).
* **Remove docker / Remove podman** on the runtime card works on macOS too:
  Docker via the brew cask or Docker.app's own bundled uninstaller (quit the
  app first if it's running); podman removes its machine VM first, then the
  brew formula or the `/opt/podman` package.
* **macOS 12 or older** — current Docker Desktop and podman 5's VM both need
  macOS 13 (Ventura)+. LanEx detects this up front and refuses the doomed
  multi-GB download, pointing at the real options: an older Docker Desktop
  release that still lists your macOS
  ([release-notes archive](https://docs.docker.com/desktop/release-notes/) —
  install it, open Docker.app once, click **Pull image**; the rest of LanEx
  works normally), or podman 4.x with QEMU.
* **Intel vs Apple Silicon** — handled automatically, including the trap of
  running under an x86_64 (Rosetta) Python on an M-series Mac: LanEx asks the
  chip itself (`sysctl hw.optional.arm64`) before picking the arm64/amd64
  Docker or podman download.
</details>

<details>
<summary><b>GDS3D on macOS: install fails with <code>make: *** No targets specified</code>, or it won't launch on Apple Silicon</b></summary>

The GDS3D repo's `mac/` directory has no Makefile — older LanEx versions tried
`make` there and failed exactly like that; current LanEx installs the prebuilt
`GDS3D.app` the repo ships instead (update LanEx if you still see the make
error). That binary is Intel-only: on Apple Silicon install Rosetta 2 once —
`softwareupdate --install-rosetta --agree-to-license` — or the launch fails
with `Bad CPU type in executable`.
</details>

<details>
<summary><b>"Open in GTKWave" says GTKWave isn't installed, or nothing opens</b></summary>

The RTL IDE's **GTKWave** button launches the desktop GTKWave on the last
simulation's dump, with the signals preloaded (LanEx writes a `.gtkw` save file
next to the dump — a bare `gtkwave dump.vcd` would open an empty wave pane).
Per platform:

* **Linux**: every major distro packages it — `sudo apt install gtkwave`
  (or `dnf` / `pacman -S` / `zypper install gtkwave`), or one click in the
  Tools tab. The one-line installer already sets it up.
* **macOS**: `brew install gtkwave` — this is the Homebrew **formula** added in
  2024. If brew says "No available formula", run `brew update` first. The old
  GTKWave **cask** (`gtkwave.app`) is broken on modern macOS and LanEx
  deliberately ignores it — remove it and install the formula.
* **WSL**: the window opens through WSLg, like the other desktop viewers.
  A Windows-side `gtkwave.exe` on the interop PATH is ignored on purpose
  (it can't be launched reliably from the Linux side) — install the Linux one.
* **Headless / SSH**: desktop viewers need a graphical session; LanEx says so
  instead of pretending to launch. The built-in canvas waveform viewer works
  everywhere.
</details>

<details>
<summary><b>PDK or image downloads time out on WSL2 (<code>ciel fetch failed … timed out</code>)</b></summary>

WSL2 sometimes generates a broken `/etc/resolv.conf`, so downloads can't resolve
`github.com`. LanEx detects this and shows the exact fix; manually:

```bash
sudo rm -f /etc/resolv.conf
sudo bash -c 'echo "nameserver 8.8.8.8" > /etc/resolv.conf'
```

To make it permanent add to `/etc/wsl.conf`: `[network]` / `generateResolvConf = false`.
</details>

<details>
<summary><b>A PDK install was interrupted and now keeps failing with <code>[Errno 13] Permission denied</code> on <code>~/.ciel/…</code></b></summary>

A `ciel fetch` cut off mid-download (a slow or flaky link on a multi-GB PDK)
leaves a half-extracted version directory the next attempt can't overwrite.
**LanEx now clears that partial automatically before each retry**, so a fresh
install recovers on its own — just start it again.

If an **older** interrupted download already wedged your store, clear only the
affected PDK family (this keeps every other installed PDK) and reinstall from the
Tools tab:

```bash
# replace gf180mcu with the family that failed (sky130, gf180mcu, ihp-sg13g2, …)
chmod -R u+w ~/.ciel && rm -rf ~/.ciel/ciel/gf180mcu/versions
```

**If it keeps failing with `Permission denied` no matter what**, an earlier
command run with `sudo` left part of `~/.ciel` owned by `root` — which the
automatic (owner-scoped) recovery above cannot fix. LanEx now **detects this and
offers a one-click "Fix permissions"** button when you start the install; it
restores ownership to you (scoped to `~/.ciel`, no `rm`). To do it by hand:

```bash
sudo chown -R "$USER" ~/.ciel
```

Prefer `chown` over `sudo rm` here — it keeps the already-downloaded PDK data
instead of forcing a fresh multi-GB download. You do **not** need to delete
`~/.ciel`.
</details>

<details>
<summary><b>The GDS3D card still says "installed" after Remove, and clicking Remove again says the binary isn't found</b></summary>

Fixed in current LanEx. Older versions removed GDS3D from `~/.local/bin` and
`/usr/local/bin` but the "installed" probe **also** accepted the build output
`make` leaves in the source tree, so the card never went back to **Build &
install** and the second Remove reported `GDS3D binary not found in
~/.local/bin or /usr/local/bin (already removed?)` about a binary the same
page was calling installed. On an affected install, delete the leftover
yourself and click **Recheck**:

```bash
rm -f ~/.local/bin/gds3d ~/.lanex/tools/GDS3D/linux/GDS3D
```

The source tree itself can stay — a re-install re-links it instead of cloning
again.
</details>

<details>
<summary><b>Desktop layout viewers says KLayout / Magic "not found" even though they open fine</b></summary>

Both ship **inside the pulled LibreLane image**, which is where the Layout tab
launches them from — so nothing is wrong; older versions only probed for a
*host-installed* copy and reported "not found". Current LanEx shows **in
container image** instead. A host install is optional (`klayout.de`, or conda
/Nix for Magic) and only changes which copy the Layout tab prefers.
</details>

<details>
<summary><b>GDS3D (3D view) reports "no process/tech file found" for a non-sky130 PDK</b></summary>

GDS3D renders the layer stack from a per-PDK **process/tech file** (`-p`). It
ships example files for a few PDKs (sky130, sg13g2) but **not gf180mcu** and not
every PDK. KLayout and Magic (2D) still work — they read the layer properties
straight from the PDK. For 3D on an unsupported PDK, drop a matching GDS3D tech
file named after the PDK into:

```
~/.lanex/tools/GDS3D/techfiles/<pdk>.txt
```

then reopen the GDS in GDS3D. (2D KLayout/Magic layer colours are resolved from
the PDK automatically — no extra file needed.)
</details>

<details>
<summary><b>No browser opens when I run <code>lanex</code> (WSL)</b></summary>

Fresh WSL distros have no Linux browser. LanEx detects WSL and hands the URL to
Windows automatically (the app window uses Windows Edge/Chrome; the tab
fallback goes via `wslview`/`explorer.exe`), opening a native Windows window.
If nothing opens, the URL is printed in the terminal — open
`http://localhost:8765` yourself.
</details>

<details>
<summary><b>The app window is blank / can't connect, or I'd rather have a plain tab</b></summary>

`lanex` opens a standalone app window by rendering through your installed
Chromium-family browser (Chrome, Edge, Chromium, Brave, Vivaldi — on WSL the
*Windows* Edge/Chrome, so the window is native Windows). Every failure falls
back to a normal browser tab on its own; these are the corner cases:

- **Blank window on WSL** — Windows→WSL localhost forwarding is wedged (rare;
  usually after hibernate). Run `wsl --shutdown` from Windows once and relaunch,
  or use `lanex --tab`.
- **No Chromium-family browser installed** (e.g. Firefox-only) — you get a
  normal tab plus a printed hint. Install Chromium/Chrome/Edge for the app
  window, or use your browser's own menu → **Install LanEx** (the PWA gives the
  same standalone window and a permanent launcher icon).
- **Snap/Flatpak browsers** (stock Ubuntu Chromium) work too; they just share
  the browser's default profile (their sandbox can't write `~/.lanex`) — purely
  cosmetic.
- **Force a specific browser** with `LANEX_BROWSER=/path/to/browser`; opt out
  entirely with `lanex --tab` or `LANEX_NO_APP_WINDOW=1`.
- **Need to reload?** The window has no browser toolbar, but the topbar has a
  reload button, and `F5` / `Ctrl+R` still work. The UI also refreshes its own
  data after installs, so this is rarely needed.
</details>

<details>
<summary><b>Ctrl+Shift+V doesn't paste in the WSL/Ubuntu console window</b></summary>

A Windows console default, not a LanEx issue: right-click the console title bar
→ **Properties** → tick **Use Ctrl+Shift+C/V as Copy/Paste**. Or use
[Windows Terminal](https://aka.ms/terminal), which has it on by default.
</details>

### Environment variables

| Variable | Effect |
|---|---|
| `LANEX_HOME` | Config/state directory (default `~/.lanex`; the old `~/.librelane-gui` is honoured for existing installs) |
| `LANEX_HW_GL=1` (alias `LIBRELANE_GUI_WSL_HW_GL=1`) | Skip the software-GL forcing for desktop viewers (native + container launches) |
| `LANEX_SOFTWARE_GL=1` | Force software GL for desktop viewers even off-WSL |
| `LANEX_BROWSER` | Browser for the standalone app window (a name like `chromium` or an absolute path); default = first Chromium-family browser found |
| `LANEX_NO_APP_WINDOW=1` | Never open the standalone app window — always use a normal browser tab (same as `lanex --tab`) |
| `LIBRELANE_IMAGE_OVERRIDE` | Use a specific container image instead of the version-matched default |
| `PDK_ROOT` | PDK store location (same variable LibreLane/ciel use) |
