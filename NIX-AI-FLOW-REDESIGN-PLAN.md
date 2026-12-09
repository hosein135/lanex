# LanEx → Nix + Guided AI RTL→GDS Flow Redesign Plan

**Status:** Implementation started from this plan (Nix shell, Guide levels, MCP session, harness wrappers, layout In Schematic). VLSI Studio studios that are still educational-only are listed in the in-app catalog as later.  
**Date:** 2026-12-08  
**Scope:** Convert LanEx from Docker-first to a Nix-first project (following `../librelane`), then rebuild the first-run / design journey as an 8-level guided pipeline ending in a fabrication-ready GDS, while absorbing missing abilities from VLSI Studio, Silinx, and EdgeLayout.

This document is the single source of truth for what will be done once implementation is approved. Nothing below has been executed yet.

---

## 0. Intent, Constraints, and Non-Goals

### 0.1 What the user asked for

1. Learn from `../librelane` and convert this project to a **Nix-based** project instead of Docker, with a **fixed Nix package manager version** and a **fixed NixOS / nixpkgs version** for packages.
2. Rebuild the UX as a strict **Level 1 → Level 8** progression:
   - **L1** PDK download manager + installed-PDK selector  
   - **L2** MCP server / AI provider picker (Cursor etc.) + API key; MCP **v2** with **file upload** and **skills**  
   - **L3** Chatbox (model / speed / context window) → AI emits **only LibreLane-compatible hierarchical Verilog**  
   - Then AI also creates **module symbols** (shape related to function, pins placed correctly) and **per-module testbenches**; simulate each module with a **WASM** toolchain like `../verilog_schematic`; show waveforms; gate progression on success  
   - **L4** Gate after successful simulation  
   - **L5** Schematics from PDK elements (Cells tab + VLSI Studio look); also FSM / ASM / Petri-net modes (learn from Silinx); then start LibreLane flow with full settings (**L6**)  
   - **L7** Layouts with VLSI Studio-style viewer + current LanEx layout abilities + layout→Cells + layout→Schematic logic button  
   - **L8** Harness selection like `../librelane` fabpack → final fab GDS in layout viewer → all files downloadable  
3. Fully analyze [vlsi-studio](https://github.com/baykalsarioglu/eeenhub-open-labs/tree/main/labs/vlsi-studio) and [edgelayout.streamlit.app](https://edgelayout.streamlit.app/) and add every feature they have that LanEx lacks.
4. Repos may be cloned for research (already done under a temp research folder for `eeenhub-open-labs` and `Silinx`).

### 0.2 Hard constraints carried forward from current LanEx / AGENTS.md

- Never disable hash / pin verification to “make the wizard finish.”
- Never delete / unregister WSL distros LanEx did not create; never delete VHDX to recover from repair failure.
- Do not develop/test destructive installer changes on the development PC’s own `lanex` distro — use VMs.
- Push / merge / publish / upload mirrors / enable GitHub workflows / delete user data require explicit user OK. Local commits only when asked.
- Preserve existing project data, runs, caches on upgrade/repair/uninstall semantics.
- LanEx must remain a cockpit over LibreLane: silicon numbers, metrics, and signoff still come from real tool outputs — AI-generated RTL is an *input*, not a fake signoff path.

### 0.3 Explicit non-goals for the first implementation pass (document only; may be revisited)

- Replacing LibreLane itself.
- Shipping a foundry-certified sign-off path for analog SPICE (VLSI Studio’s educational SPICE is absorbed as *capability*, with clear educational / non-signoff labeling where appropriate).
- Replacing the Windows Inno/Go launcher in the same change set as the Nix conversion (launcher must later launch the Nix shell instead of Docker pulls; that is a follow-on packaging task called out below).
- Full Silinx FPGA/board/processor lab surface (only FSM / ASM / Petri / schematic / HDL generation patterns are in scope for Level 5).

### 0.4 Research sources already inspected (for this plan)

| Source | Path / URL | What was learned |
| --- | --- | --- |
| LanEx (this repo) | `C:\Users\Administrator\Desktop\code\lanex` | Docker/Podman default engine, Ciel PDK manager, 10-tab SPA, KLayout-backed layout viewer (view-only), Cells tab, Flow/Runs/Verify/Analytics, RTL IDE + host/container sim |
| LibreLane Web | `C:\Users\Administrator\Desktop\code\librelane` | Nix **2.28.5** pin, nixpkgs `nixos-25.05` + `nix-eda`, tack pins, `run.sh` cache, fabpack harnesses (Caravel / TinyTapeout / wafer.space / IHP OpenMPW) |
| verilog_schematic | `C:\Users\Administrator\Desktop\code\verilog_schematic` | Icarus 14.0 WASM (`ivlpp`/`ivl`/`vvp`), VCD SVG waves, pure-JS elaborator, symbols, `Design.tbTemplate` |
| VLSI Studio | temp clone `…\eeenhub-open-labs\labs\vlsi-studio` (v1.8.0) | Exhaustive inventory completed (see §9.3 + Appendix D): React 18 / Vite / Tailwind v4 / ngspice-46 WASM; full schematic composer + layout editor; 10-mode SPICE/RF; DRC/LVS/signoff; fab/litho/SEM/JEDEC; 10 test suites |
| Silinx | temp clone `…\Silinx` | FSM / ASM / Petri editors, HDL emit, sim, property checks, schematic/symbol editors |
| EdgeLayout | `https://edgelayout.streamlit.app/` | Live app referenced by user; public GitHub source was **not** clearly identified in search (303 on fetch). Plan includes a dedicated discovery/parity pass before implementation. |

---

## 1. Target Product Shape

### 1.1 One sentence

LanEx becomes a **Nix-hermetic LibreLane cockpit** whose default journey is: **pick PDK → connect AI (MCP v2) → generate hierarchical Verilog → symbolize + WASM-simulate → design (schematic/FSM/ASM/Petri) → harden with LibreLane → inspect/edit layout → wrap in a shuttle harness → download fab GDS**.

### 1.2 Guided level machine (UX contract)

```
L1 PDK Manager ──select──► L2 AI Provider / MCP ──api key──► L3 AI Chat → Verilog
                                                                   │
                                                                   ▼
                                                          Symbols + TBs + WASM sim
                                                                   │
                                                          waveforms (pass/fail)
                                                                   │
                                                                   ▼
                                                              L4 Unlock gate
                                                                   │
                                                                   ▼
                              L5 Design modes (Schematic / FSM / ASM / Petri)
                                                                   │
                                                                   ▼
                              L6 LibreLane Flow (full settings) ──success──► L7 Layout
                                                                   │
                                                                   ▼
                              L8 Harness + fabpack ──final GDS──► Download all
```

Rules:

- Levels are a **wizard shell** wrapping (not deleting) the existing tabs (Setup / IDE / Cells / Flow / Layout / …). Advanced users can still open tabs after unlock, but the default first-run path is the level rail.
- A level may only advance when its **exit criteria** (below) pass.
- Back-navigation is allowed; regenerating Verilog invalidates L4+ artifacts with an explicit “invalidate downstream?” confirm.
- Every generated artifact is written into the project tree and listed in a Downloads panel from L4 onward.

### 1.3 Exit criteria per level

| Level | Exit criteria |
| --- | --- |
| L1 | ≥1 PDK family installed & hash-verified; active PDK+SCL selected; `pdk-ready` true for Nix/local mode |
| L2 | Provider chosen; API key validated (or local/no-key provider); MCP session reachable; skills + file-upload capability advertised |
| L3 | AI returned **Verilog-only** hierarchical sources written to `src/`; symbols + TBs exist per module; WASM sim of every module+TB succeeds; user has viewed waveforms |
| L4 | Explicit user confirm after green sim gate (unlocks L5) |
| L5 | At least one design view exists per top-level module (schematic required; FSM/ASM/Petri optional); design netlists consistent with Verilog |
| L6 | LibreLane Classic (or chosen flow) completes with stream-out GDS; signoff cards shown |
| L7 | User can inspect final/stage layouts; selection menu offers **In Cells ›** and **In Schematic ›**; VLSI-Studio-class viewer/editor abilities available |
| L8 | Harness target selected & fabpack job succeeds; foundry GDS opened in layout viewer; ZIP + individual artifacts downloadable |

---

## 2. Foundation: Docker → Nix Conversion

Learn from `../librelane` (`devops/`, `run.sh`, `web-shell.nix`, tack pins). LanEx today defaults to `run_mode=container` with digest-pinned `ghcr.io/librelane/librelane:3.0.4` (`lanex/controller/container_run.py`, `tools.py`). Nix becomes the **primary** hermetic path; Docker/Podman remain optional fallback until Windows packaging is migrated.

### 2.1 Exact pins to adopt (from LibreLane Web research)

| Pin | Value | Rationale |
| --- | --- | --- |
| Nix package manager | **2.28.5** exact (`https://releases.nixos.org/nix/nix-2.28.5/install`) | Matches `../librelane` `run.sh` / README; avoids flake.lock behavior drift of newer Nix |
| nixpkgs (OS / host helpers) | `github:NixOS/nixpkgs/nixos-25.05` @ `ac62194c3917d5f474c1a844b6fd6da2db95077d` | Same as LibreLane Web |
| nixpkgs for EDA (`nixpkgs_eda`) | `b3aad468604d3e488d627c0b43984eb60e75e782` (nixos-25.11 line used by nix-eda) | Keep FOSSi binary cache hits |
| nix-eda | `github:fossi-foundation/nix-eda` @ `8f990fb77529c09e540e453cd836af9930ec58db` (6.11.0 line) | Provides LibreLane + EDA tools |
| librelane flake input | Align with LanEx’s Python pin strategy: either keep `librelane==3.0.4` from PyPI *inside* the nix-eda package set, or pin `github:librelane/librelane` to the revision that produces 3.0.4 / the Web app’s `1e4f4d5…` — **decision gate before coding** (see §11) |
| ciel | Follow nix-eda / librelane lock (Web uses `afcb23d…`) | PDK hashes must match LibreLane’s `pdk_hashes.yaml` |
| Binary caches | `cache.nixos.org` + `https://nix-cache.fossi-foundation.org` with published public keys | No Cachix required |
| Tack-style freeze | Prefer `devops/.tack/pins.toml` + `pins.lock.json` with `frozen = "<rev>"` so `nix flake update` cannot drift | Same as staged LibreLane Web design |

### 2.2 New repo layout (planned)

```
lanex/
  flake.nix                 # or devops/flake.nix (mirror LibreLane Web)
  flake.lock / .tack/       # frozen pins
  nix/
    lanex-shell.nix         # Python env + librelane.includedTools + node optional
    windows-notes.md        # WSL + Nix 2.28.5 single-user notes
  scripts/
    run-lanex.sh            # replace/augment: install Nix 2.28.5 if needed, devenv cache, exec lanex
    host-prep.sh            # disk budgets, PATH sanitization (from librelane)
  …
```

### 2.3 Shell contents (planned)

- `pkgs.python3.withPackages` including `librelane` (with yosys plugins: sby, eqy, slang — drop ghdl unless needed), plus current LanEx deps (`psutil`, etc.).
- `librelane.includedTools` on `PATH` (OpenROAD, Yosys, Magic, Netgen, KLayout, Verilator, …).
- Extra: `git`, `gtkwave`, `graphviz`, `iverilog`, `coreutils`, and whatever the WASM packaging build needs on the host (not inside browser).
- Enforce Nix-store Python (`PYTHONNOUSERSITE=1`, optional `LANEX_NIX=1` marker) similar to LibreLane Web’s `manage.py` guard — **warn** rather than hard-abort on Windows native until WSL path is default.
- Dev-env cache key from hashes of flake + shell + pins → `~/.cache/lanex-nix/<key>/{profile,devenv.sh}` for fast subsequent launches.

### 2.4 Runtime mode changes

| Today | Planned |
| --- | --- |
| Default `run_mode=container` | Default `run_mode=nix` (in-process LibreLane inside Nix shell) |
| Container image pull | Optional `run_mode=container` retained for users who still have Docker |
| `installer.py` Nix priority 70 | Nix becomes primary provisioner; apt/brew remain helpers for non-EDA extras |
| Windows setup pulls Docker image | Windows appliance installs Nix 2.28.5 inside private WSL `lanex` distro (daemon vs no-daemon rules from LibreLane `run.sh`: WSL always `--no-daemon`) |

### 2.5 What must be rewritten / adapted

- `lanex/controller/runner.py` — add `_run_nix()` path (largely same as today’s local in-process path, but requires Nix shell env).
- `lanex/controller/tools.py` / `installer.py` — probe Nix store tools; stop treating OpenROAD/Magic/Netgen as `container_only` when Nix provides them.
- `lanex/controller/container_run.py` — demote to fallback; keep for parity tests.
- `scripts/install.sh`, `scripts/run-lanex.sh` — provision Nix 2.28.5 + flake profile instead of (or before) Docker Engine image pull.
- Docs: `README.md`, `PRODUCT.md`, `docs/nix.md` — document Nix pins and that Docker is optional.
- CI: add a Nix job using the frozen pins + FOSSi cache; keep existing container differential jobs until cutover.

### 2.6 Data preservation during conversion

- Existing `~/.ciel` / `~/.volare` PDKs remain valid; Nix mode uses the same Ciel readiness checks as today’s local mode (`pdk.check_pdk_ready(..., run_mode="local"|"nix")`).
- Existing projects / runs untouched; only the execution engine changes.
- Image lock files become optional; new `~/.lanex/nix.lock` records flake/pin hashes used for a run (provenance).

---

## 3. Level 1 — PDK Download Manager + Installed PDK Selector

### 3.1 UX

- First screen after launch (if no active PDK): full-page **PDK Manager**.
- Sections:
  1. **Download / Install** — catalog cards for `sky130` (`sky130A/B`), `gf180mcu` (`gf180mcuD`), `ihp-sg13g2` with size, commit pin, library presets (`recommended` / `complete` / `custom` / `minimal`) from existing `pdk_catalog.py` + `pdk-assets.json`.
  2. **Installed** — list of verified installs (filter incomplete `.lanex-incomplete`); radio/select for active PDK + SCL.
  3. **Advanced** — custom `PDK_ROOT`, uninstall, fix-permissions, mirror status.
- Progress: resumable SHA-256 verified downloads via existing `pdkfeed.py` (keep; never disable checks).
- Exit: user selects one installed PDK+SCL → Continue.

### 3.2 Backend reuse

- Keep `ciel` as the PDK manager (LibreLane Web same).
- Extend Tools-tab PDK UI into a first-class Level-1 page (`modules/levels/pdk.js` or elevate `tools.js` PDK section).
- API: existing `/api/pdks`, `/api/scls`, `/api/pdk-ready`, `/api/tools/install/pdk:*`, `/api/settings/pdk-root`.

### 3.3 Detailed work items

1. Design Level rail chrome (shared across L1–L8).
2. Extract PDK manager into dedicated page component with install queue + installed list.
3. Persist `active_pdk` / `active_scl` into project + global prefs.
4. Gate Continue on `pdk-ready` for Nix mode.
5. Evidence folder later: `installer-workspace/evidence/level1-pdk-<date>/` (when installer work touches this).

---

## 4. Level 2 — MCP v2 AI Provider, File Upload, Skills, API Key

### 4.1 UX

- Provider list (pluggable): Cursor / Anthropic / OpenAI / OpenRouter / local (Ollama / LM Studio) / “Custom MCP endpoint”.
- On select → API key field (stored in OS user secret store / `~/.lanex/secrets/` mode `0600`, never in project git).
- Capability badges must show: **MCP protocol v2**, **file upload / resources**, **skills**.
- Connection test button; show negotiated protocol version + skill catalog.

### 4.2 MCP v2 requirements (planned implementation contract)

Because MCP evolves quickly, pin a concrete protocol revision at implementation time after reading the current MCP schema. Required LanEx-facing capabilities:

| Capability | Planned behavior |
| --- | --- |
| Protocol | Speak MCP revision marketed as **v2** / current 2025–2026 schema; refuse providers that cannot negotiate required features |
| Tools | `generate_verilog`, `generate_symbol`, `generate_testbench`, `generate_schematic_hint`, `explain_cell_logic` (server-side tools LanEx exposes *to* the model) |
| Resources / file upload | Client can attach project files, PDK cell Verilog/Liberty snippets, prior RTL, datasheets; server accepts binary/text uploads into a sandboxed session FS |
| Skills | Load skill packs (markdown + scripts) such as “LibreLane hierarchical Verilog”, “sky130 stdcell-aware RTL”, “testbench self-checking”, “symbol pin hygiene”; user-selectable skill set |
| Sampling / models | List models with metadata: speed tier, context window, cost (if known) |
| Auth | Bearer / API key per provider; never log secrets |

### 4.3 Architecture

```
Browser (L2/L3 UI)
    │  HTTPS loopback
LanEx Python server
    │  MCP client session
Provider MCP server (Cursor bridge / vendor / local)
```

- New package area: `lanex/controller/mcp/` (`client.py`, `providers.py`, `skills/`, `session.py`, `uploads.py`).
- New routes: `/api/mcp/providers`, `/api/mcp/connect`, `/api/mcp/skills`, `/api/mcp/upload`, `/api/mcp/chat`, `/api/mcp/disconnect`.
- Skills live in `lanex/data/mcp-skills/*.md` (+ optional JSON manifests).
- File uploads reuse `/api/upload` patterns but scoped to MCP session IDs.

### 4.4 Sibling note

`../mcp_doc` exists and may contain MCP capability notes (Persian docs + HW material). During implementation, skim for any local MCP v2 / skills guidance before locking the protocol pin.

### 4.5 Exit criteria

Provider connected; key accepted; skills loaded; file-upload probe succeeds → Continue to L3.

---

## 5. Level 3 — Chat → Hierarchical Verilog Only → Symbols → Testbenches → WASM Sim → Waveforms

### 5.1 Chat UI

- Chatbox with:
  - Model selector (from provider)
  - Speed preset (e.g. fast / default / thorough) mapped to model or temperature/effort
  - Context window size control (clamp to model max; show token estimate)
  - Attach files (from L2 upload)
  - Skill toggles
- System instruction (non-negotiable): **respond with Verilog source only** for the design artifact path (no markdown prose in the committed RTL files). Chat may show a short status line in the UI, but files written under `src/` are pure Verilog/SystemVerilog accepted by LibreLane (`USE_SLANG` optional).

### 5.2 Verilog generation pipeline

1. User prompt → MCP sampling with skills.
2. Server strips fences / prose defensively; if non-Verilog remains, reject and re-ask model.
3. Write hierarchical modules to `src/**/*.v` (or `.sv`); update `config` `VERILOG_FILES` / top module via existing `configedit` / `autoconfig`.
4. Parse hierarchy (reuse / port `verilog_schematic`’s `Schematic.compile` or LanEx `fastscan.py`).

### 5.3 Module symbols (AI + deterministic fallback)

For each module:

- AI proposes a **symbol shape metaphor** tied to function (e.g. FIFO → stacked buffers, ALU → chevron block, counter → stepped block, arbiter → funnel) plus pin side assignment (inputs left / outputs right / clocks bottom / resets bottom-left — IEEE-ish hygiene).
- Persist as project sidecar e.g. `.gui-symbols/<module>.json` + SVG.
- Deterministic fallback: port-list box symbol if AI fails.
- Learn layout/routing ideas from `../verilog_schematic` (`design.js` parts/pins, `schematic.js` mod cells) and Silinx `symbol-editor.js` / `symbol-standard.js`.

### 5.4 Testbenches

- Per-module TB under `verify/<module>_tb.v`.
- Prefer AI TB that is self-checking + `$dumpfile`/`$dumpvars`; validate with fallback generator patterned on `Design.tbTemplate` from verilog_schematic (clock/reset detection, exhaustive small-space vectors).

### 5.5 WASM simulation (from `../verilog_schematic`)

- Vendor / adapt Icarus 14.0 WASM: `ivlpp` → `ivl` → `vvp` (`vendor/{ivlpp,ivl,vvp}.{js,wasm}` + offline `engine.js` pattern).
- **Important improvements over stock `sim.js`:**
  - Run inside a **Web Worker** (binaries already support worker env) so the UI does not freeze; add timeout + cancel.
  - Stage multi-file `MEMFS` for hierarchy / `$readmem*`.
  - Keep VCD-only limitation documented (no zlib → no FST); reuse / extend LanEx’s existing `WaveView` (`waves.js`, `vcdworker.js`) **or** adopt `Sim.renderWave` SVG viewer — prefer one unified waveform component.
- Simulate **each** module with its TB (leaf-first). Aggregate pass/fail.
- GPL note: Icarus WASM is GPL-2.0+; keep NOTICE / offer source for shipped WASM blobs (already a concern in verilog_schematic).

### 5.6 Waveform UX

- After each sim (and a summary view): show waveform; user must open/acknowledge waves before Continue.
- Export VCD + SVG/PNG from existing LanEx wave tools.

### 5.7 Exit → Level 4

All modules green → enable **Continue to Design** (Level 4 confirm).

---

## 6. Level 4 — Simulation Gate

- Dedicated confirmation step: checklist of modules, TB paths, sim logs, wave links.
- Button: **Unlock design & flow stages**.
- Records `gui-run.json` / project meta `sim_gate: { ok, at, tool: "icarus-wasm", … }`.
- Regenerating RTL from L3 prompts to invalidate L5–L8 artifacts.

---

## 7. Level 5 — Schematics (+ FSM / ASM / Petri) using PDK Cells + VLSI Studio / Silinx Patterns

### 7.1 Schematic mode (required)

**Look & feel target:** VLSI Studio schematic design area (`SchematicTab.tsx`, `SchematicEditorModal.tsx`, `HierarchicalSchematicView.tsx`, `schematicHierarchy.ts`, `schematicAutoLayout.ts`, palette / smart pin assist).

**Content source:** LanEx Cells tab + PDK (`celllib.py` Liberty/LEF/Verilog comments) so gate/leaf symbols map to real stdcells when the netlist is structural; for RTL-level schematics use logic-gate / hierarchical module symbols from L3.

Planned abilities (absorb from VLSI Studio + verilog_schematic + Silinx sch-*):

- Palette of PDK-aware primitives / stdcell categories / hierarchical module symbols
- Orthogonal wiring, junctions, bus taps, magnetic pin assist / snap
- Hierarchical enter/exit (push into instance)
- Property inspector, undo/redo, grid, zoom/pan
- Sync schematic ↔ Verilog (round-trip where possible; otherwise one-way generate-from-RTL with lock)
- Export SVG/PNG; netlist extract for LVS-style compare against RTL elaborator
- Visual styling inspired by VLSI Studio themes (without forcing React — prefer vanilla ES modules consistent with LanEx, or isolate a Vite island if necessary; **decision gate §11**)

### 7.2 Additional design modes (from Silinx)

| Mode | Learn from (Silinx) | Planned LanEx behavior |
| --- | --- | --- |
| **FSM** (Mealy/Moore) | `web/js` fsm editors + `core` FSM HDL emit; docs under `docs/user/en/` | Graphical state diagram → Verilog; simulate; verify properties (reachability) |
| **ASM** | `asm-editor.js`, `core/asm-*.js` (`asm-gen`, `asm-emit`, `asm-sim`, …) | ASM chart editor → Verilog; sim panel |
| **Petri net** | `*.pn.json` flow, petri editor/sim | Places/transitions → Verilog or formal toy sim; deadlock/liveness warnings |

Shared patterns to copy:

- File extensions / doc IDs (`fsm:`, `asm:`, `pn:`)
- Template wizards (`chart-wizards.js`, `core/chart-templates.js`)
- Try-it / Simulate side panels
- Esc-to-select tool behavior, property sidebars (`asm-side`, `asm-toolbar` UI grammar)
- HDL generation + optional reverse-from-HDL (`asm-from-hdl.js` etc.)

### 7.3 Level 5 → Level 6 bridge

- User may edit design views, then press **Start LibreLane process** which jumps into Flow configuration (Level 6) with current project sources.
- Preflight must pass (existing `/api/preflight`).

---

## 8. Level 6 — LibreLane Flow with Full Settings

Reuse and elevate existing Flow / Setup capabilities:

- All **400+** LibreLane variables (`/api/variables`), presets, one-off `-c` overrides, scoped PDK/SCL config.
- Stage strip + step list + logs + Fix Sheet + DSE sweeps (keep).
- Engine: **Nix default**; container optional.
- Step-by-step / full auto / from–to resume (keep).
- Exit: successful run with GDS stream-out → unlock Level 7 focusing that run.

---

## 9. Level 7 — Layout Viewer/Editor (LanEx + VLSI Studio) + Selection Menu Extensions

### 9.1 Keep LanEx layout abilities

From current `layoutview.py` / `layout.js` / `layoutcanvas.js` / `layout3d.js`:

- KLayout-backed stage GDS/DEF viewing, backdrop + sharp tiles, layers, cells census, find, rulers, DRC/XOR markers, WebGL 3D mesh, desktop tool handoff (KLayout/OpenROAD/Magic/GDS3D), PNG export, probe inspector with **In Cells ›**.

### 9.2 UI restyle toward VLSI Studio layout viewer

Adopt VLSI Studio’s visual grammar (`LayoutCanvas.tsx` and related chrome):

- Toolbar / layer paint beads / Zen-like focus mode options
- Clearer layer panel patterns/dithers, solo layer (`S`), status coordinates
- Selection/probe aesthetics (monolithic net highlight concepts where applicable)
- Theme tokens aligned with LanEx dark/light (do not blindly copy purple/cream AI-default aesthetics; follow VLSI Studio’s industrial themes selectively)

### 9.3 Add VLSI Studio abilities LanEx lacks (parity backlog)

Source: exhaustive exploration of VLSI Studio v1.8.0 ([Perform an exhaustive exploration…](0d06d25c-16f5-4027-aef3-1de00d8e7bfe)). Full inventory in **Appendix D**. Implement in priority tiers so LibreLane signoff stays authoritative.

**P7a — Viewer UI restyle + selection (must for Level 7 exit)**

- [ ] Restyle layout chrome toward VLSI Studio (`LayoutCanvas.tsx` / App toolbar / layer beads / status bar) while keeping LanEx KLayout tile pipeline
- [ ] Keep **In Cells ›**; add **In Schematic ›** (gate/Boolean or hierarchical block)
- [ ] Solo layer (`S`), Alt+click eye, richer hatch/dither layer swatches, coordinate HUD
- [ ] Monolithic whole-net probe highlight aesthetic
- [ ] SVG + 3× HiDPI PNG export for layout viewport

**P7b — In-browser layout editing (largest LanEx gap vs view-only today)**

- [ ] Tools: Draw, Wire, Select, Erase, Probe, Label, Ruler, Cut (map onto / beside existing LanEx viewer)
- [ ] Move / 8-handle resize / marquee / undo-redo (deep stack)
- [ ] Exact D₄ rotate/flip; align (6) / distribute (2); array duplicate; passive-safe merge
- [ ] Smart Wire Continue (exact width), Auto-Via stepping, multi-via array
- [ ] Magnetic smart pin assist + whole-net metal surface snap + Quick-Stitch (`smartPinAssist.ts`)
- [ ] Hierarchy: SREF/AREF, Edit-in-Place, Make Unique / Flatten, Full vs BBox
- [ ] 8 PCells + live post-placement editor (`this` vs `all`): MOSFET, diff-pair, current mirror, guard ring, substrate tap, MIM, MOM, poly res (`pcellGenerator.ts`)

**P7c — Tech / I/O**

- [ ] GDSII hierarchical import + lossless export (`gdsExporter.ts`, `GdsImportModal.tsx`)
- [ ] Magic `.mag` import/export; project JSON sidecar if useful
- [ ] Universal tech import: `.lyp`/`.lyt`, LEF/TLEF, layermap, `.tf`, Magic `.tech`, BSIM decks (`defaultTech.ts`, `pdkStackResolver.ts`)
- [ ] 3-tier + auxiliary layer search (400+ imported layers)

**P7d — Educational verification & SPICE (label as non-LibreLane-signoff)**

- [ ] Client DRC rules + auto-fix (`drcAutoFix.ts`) — complementary to Magic/KLayout DRC reports already in Verify tab
- [ ] Graph LVS + ratsnest / split-net / shorted-label (`lvsEngine.ts`)
- [ ] Latch-up / floating island / untied tap ERC; CMP density + dummy fill; antenna ratio (`signoffEngine.ts`)
- [ ] Bilingual `(?)` guides optional (EN first)
- [ ] Extraction → SPICE; ngspice-46 WASM worker (TRAN/DC/AC/OP/S/Z/NOISE/PVT/MC); gm/Id lab; replay-on-silicon
- [ ] Internet `.cir`/`.sp`/`.subckt` importer; fullscreen scope + stimulus bench
- [ ] Schematic Composer look for L5 + extracted schematic from layout (gate/arch/transistor levels via `gateRecognizer.ts`)
- [ ] Bidirectional Layout ↔ Schematic ECO patterns where they do not fight LibreLane netlists

**P7e — Studios / modes (optional polish, after P7a–d)**

- [ ] 2D cross-section cut drawer
- [ ] Enhanced 3D (DNW, HV-ox, MIM, salblock, passiv) + Silicon Walk FPV
- [ ] Fab time-machine, 193nm litho/OPC, microscope/FIB-SEM, JEDEC package + FR-4 PCB views
- [ ] Modes: Zen, Shannon 1937, Neon Grid, Storm & Leaves, Da Vinci Codex, Arcade FX
- [ ] RTL/Boolean → educational GDS synthesizer (do not confuse with LibreLane Classic)
- [ ] Lab report / share URL patterns (optional)

**Note:** VLSI Studio is an educational first-principles + open-PDK simulator. In LanEx, those features must be clearly labeled vs LibreLane/OpenROAD/Magic/Netgen/KLayout **signoff** outputs; never override `final/metrics.json` or Verify verdicts.

### 9.4 Selection menu additions (explicit user ask)

When user selects a part/instance in layout:

Existing:

- Highlight all / Zoom / **In Cells ›**

Add:

- **In Schematic ›** — opens schematic view focused on the logic that instance implements (stdcell → gate diagram / Boolean from Cells `parseFunction`; macro/hierarchy → hierarchical schematic block). If the cell has no meaningful logic (fill/decap/tap), disable with tooltip.

### 9.5 Exit

User can proceed to Level 8 when a successful hardened GDS exists for the design.

---

## 10. Level 8 — Harness Selection + Fab GDS + Downloads

Learn from `../librelane` `backend/flow/services/fabpack/` + `fabrication.py` + `ExportFabrication.tsx`.

### 10.1 Harness targets to port

| Target ID | Vendor | PDKs | Strategy |
| --- | --- | --- | --- |
| `chipfoundry-caravel` | ChipFoundry Caravel | sky130A | Macro-first into `user_project_wrapper` |
| `tinytapeout` | Tiny Tapeout | sky130A, gf180mcuD, ihp-sg13g2 | Re-harden in `tt_um_*` wrapper / tile DEF |
| `wafer-space` | wafer.space | gf180mcuD | Harden `chip_core` |
| `ihp-openmpw` | IHP OpenMPW | ihp-sg13g2 | Rename top cell `FMD_QNC_*` + PR tree |

Port supporting pieces: golden DEFs, pin order cfgs, Verilog wrapper generators, pin auto-mapping (`verilog_ports.py`), LEF ensure/fallback, Classic config base with deferred-error handling, ZIP packers, detached job runner.

### 10.2 UX

- Harness picker (filtered by active PDK).
- Options: top slug, clock period, tile size (TT), pin map review (`PINOUT.md` preview).
- Progress log (reuse SSE).
- On success: open foundry GDS in Level-7 layout viewer; show download list.

### 10.3 Downloads (all files downloadable)

- Foundry GDS, LEF, netlists, SDC, SPEF/LIB if present, RTL wrappers, `config.json`, reports, `PINOUT.md`, `SIGNOFF.txt`, `MANIFEST.json`, full shuttle ZIP (per pack_*).
- Reuse `/api/run-bundle` / `/api/run-export` patterns; add `/api/fab/...` routes.

---

## 11. Open Decision Gates (resolve before coding)

1. **LibreLane revision:** Stay on PyPI `librelane==3.0.4` inside nix-eda, or move to git rev used by LibreLane Web (`1e4f4d5…`)? Prefer one pin story for Nix + Python + CI.
2. **UI technology for schematic/layout editor:** stay vanilla ES modules (LanEx style) vs embed React/Vite islands from VLSI Studio. Recommendation: vanilla ports of algorithms + LanEx styling; avoid dual framework unless schedule forces islands.
3. **Waveform component:** unify on LanEx `WaveView` or verilog_schematic SVG `Sim.renderWave`.
4. **MCP exact protocol revision + provider adapters** after reading current MCP spec + any notes in `../mcp_doc`.
5. **EdgeLayout source discovery:** identify repo/author behind `edgelayout.streamlit.app`, clone, and produce a feature-diff appendix before claiming parity.
6. **Windows cutover:** Nix-in-WSL only first, or also native Windows Nix? Recommendation: WSL appliance path first (matches LibreLane Web WSL notes).
7. **GPL redistribution** of Icarus WASM inside LanEx Apache-2.0 tree — legal packaging approach (separate NOTICE, source offer, or subprocess host iverilog under Nix without shipping WASM). Preference: Nix `iverilog` for server-side sim **and** optional in-browser WASM with clear license file.

---

## 12. Feature Parity Matrices

### 12.1 VLSI Studio → LanEx gaps (to add)

Primary backlog: **§9.3 (P7a–P7e)** and **Appendix D**.

LanEx already ahead on: real LibreLane orchestration, Fix Sheet, DSE, provenance metrics, Windows appliance, run history/compare, container/Nix dual engines, Ciel verified PDK feed, KLayout-backed DEF/GDS stage viewing with desktop tool handoff.

### 12.2 Silinx → LanEx (Level 5 slice only)

Bring: FSM, ASM, Petri editors; HDL emit/sim; property checks; symbol editor patterns; chart templates; try-it panels.  
Do **not** bring in first pass: full FPGA toolchains, board emulators, Arduino/Pico/ESP32/Zynq flows, Vivado/ISE/Quartus integrations, grading/teaching LMS, collab — unless later requested.

### 12.3 EdgeLayout (`edgelayout.streamlit.app`)

**Blocked on source discovery.** Planned procedure when implementation starts:

1. Use browser automation / Streamlit UI inventory to list every widget, page, and export.
2. Search GitHub/PyPI for matching project; clone if found.
3. Build `EDGE LAYOUT-PARITY.md` appendix listing features LanEx lacks.
4. Implement gaps after VLSI Studio parity pass (EdgeLayout likely overlaps layout editing / edge-based routing concepts).

Until then, treat EdgeLayout as **mandatory research gate** before declaring Level 7 complete.

### 12.4 verilog_schematic → LanEx

Bring: WASM Icarus pipeline (workerized), TB template heuristics, symbol/schematic elaborator, CircuiTikZ optional export later.  
LanEx already has stronger multi-run IDE + GTKWave handoff.

### 12.5 LibreLane Web → LanEx

Bring: Nix pinning/bootstrap/cache model; fabpack harness system; strict store Python discipline.  
LanEx already has deeper cockpit (analytics, fix loop, cells browser, layout probe).

---

## 13. Proposed Implementation Phases (still plan-only)

| Phase | Name | Deliverables | Depends |
| --- | --- | --- | --- |
| **P0** | Decisions & inventory | Resolve §11; EdgeLayout clone/inventory; freeze pins file draft | — |
| **P1** | Nix foundation | `flake`/`tack`, `run-lanex.sh`, default `run_mode=nix`, CI Nix job, docs | P0 |
| **P2** | Level shell + L1 | Level rail UX; PDK manager first-run | P1 |
| **P3** | L2 MCP | Providers, secrets, skills, uploads, session API | P2 |
| **P4** | L3–L4 AI+WASM | Chat, Verilog-only writer, symbols, TBs, workerized WASM sim, wave gate | P3 |
| **P5** | L5 design modes | Schematic editor (VLSI look) + FSM/ASM/Petri (Silinx) | P4 |
| **P6** | L6 glue | Ensure Flow/settings work under Nix; level unlock | P1, P5 |
| **P7** | L7 layout parity | VLSI Studio UI + editor abilities; In Schematic button | P6 |
| **P8** | L8 fabpack | Port harnesses; downloads; final GDS viewer | P6 |
| **P9** | Parity polish | Remaining VLSI Studio + EdgeLayout gaps; Windows Nix appliance | P7–P8 |
| **P10** | Hardening | Tests, goldens, license NOTICE, evidence packs | all |

No phase starts until the user explicitly asks to implement.

---

## 14. Testing Strategy (planned)

- Unit: MCP session mock; Verilog stripper; symbol schema; TB generator; level state machine.
- WASM sim golden small modules (AND, counter, FIFO) in headless worker (Node).
- Nix: `nix develop` smoke + `librelane --version` + one SPM dry run.
- Flow: existing pytest suite must stay green; add `run_mode=nix` markers.
- Layout editor: port/adapt VLSI Studio verify suites where feasible (`verify:hierarchy`, `verify:pcells`, chaos fuzzer ideas).
- Fabpack: golden wrapper generation tests from LibreLane Web fixtures (DEFs, pin maps).
- Manual VM evidence for Windows Nix installer path.

---

## 15. Risks

| Risk | Mitigation |
| --- | --- |
| Nix 2.28.5 strict pin painful on rolling hosts | Exact installer + profile override like LibreLane Web; document refusal of other versions |
| MCP “v2” ambiguity | Pin concrete schema date; capability negotiation tests |
| AI emits non-LibreLane RTL | Skills + server-side lint (Verilator) + reject/retry loop |
| WASM GPL vs Apache-2.0 | NOTICE + source offer or Nix-host iverilog fallback |
| VLSI Studio React vs LanEx vanilla | Prefer algorithm port; islands only if needed |
| In-browser layout editor scope explosion | Phase P7 in vertical slices: view restyle → probe buttons → edit tools → PCells → SPICE |
| EdgeLayout unknown codebase | Hard gate in P0 |
| Windows Docker→Nix migration breaks appliances | Feature-flag; keep container fallback one release |

---

## 16. File / Module Touch Map (planned, not yet modified)

**New**

- `NIX-AI-FLOW-REDESIGN-PLAN.md` (this file)
- `flake.nix` / `devops/` / `nix/lanex-shell.nix` / `.tack/*`
- `lanex/controller/mcp/**`
- `lanex/controller/fabpack/**` (port from LibreLane Web)
- `lanex/controller/levels.py` (progress state)
- `lanex/server/static/modules/levels/**`
- `lanex/server/static/modules/schematic/**`
- `lanex/server/static/modules/fsm/**`, `asm/**`, `petri/**`
- `lanex/server/static/vendor/icarus-wasm/**` (or Nix-only sim)
- `lanex/data/mcp-skills/**`
- `docs/nix.md`, parity appendices

**Heavily adapted**

- `lanex/controller/runner.py`, `tools.py`, `installer.py`, `pdk.py`
- `lanex/server/routes.py`, `static/index.html`, `app.js`, `tabs.js`
- `lanex/server/static/modules/layout.js` (+ canvas/3d)
- `scripts/run-lanex.sh`, `scripts/install.sh`
- `pyproject.toml`, `README.md`, `PRODUCT.md`

---

## 17. Immediate Next Step (when user says go)

1. Confirm §11 decisions (especially LibreLane pin + EdgeLayout discovery).  
2. Draft frozen `pins.toml` matching LibreLane Web.  
3. Implement **P1 Nix foundation** only, behind a flag, without deleting Docker path.  
4. Then build Level rail + L1.

Until then: **apply nothing** beyond storing this plan.

---

## Appendix A — Current LanEx baseline (short)

- Apache-2.0 Python stdlib HTTP/SSE server + vanilla ES module UI.
- Default Docker/Podman LibreLane 3.0.4 image; optional local tools.
- Ciel PDK manager with verified `pdkfeed`.
- Tabs: Setup, RTL IDE, Cells, Flow, Runs, Layout (view), Analytics, Verify, Tools, Settings.
- Layout probe already has **In Cells ›**; no **In Schematic ›**; no in-browser layout editor.
- No MCP/AI chat level; no WASM Icarus; no fabpack harness UI; no FSM/ASM/Petri.

## Appendix B — LibreLane Web Nix one-liner reference

- Nix **2.28.5**; nixpkgs 25.05 `ac62194…`; nix-eda `8f990fb…`; caches: nixos + fossi-foundation; `run.sh` devenv cache; WSL `--no-daemon`; fabpack targets listed in §10.1.

## Appendix C — Research clone locations (ephemeral)

- `C:\Users\ADMINI~1\AppData\Local\Temp\2\lanex_research_repos\eeenhub-open-labs`
- `C:\Users\ADMINI~1\AppData\Local\Temp\2\lanex_research_repos\Silinx`

Re-clone if temp is cleared before implementation.

## Appendix D — VLSI Studio v1.8.0 exhaustive inventory (research)

Captured from [Perform an exhaustive exploration…](0d06d25c-16f5-4027-aef3-1de00d8e7bfe). Paths relative to `labs/vlsi-studio/`.

### D.1 Stack

- React 18.3 + TS ~5.6 + Vite 5.4 + Tailwind v4 + lucide-react
- `@o.z/ngspice-wasm` (ngspice-46 + KLU, BSIM4.8.2) in ES Web Worker
- Zero Three.js: Canvas2D + WebGL2 + SVG only
- `verify:all` → 10 suites / 10,031+ checks
- Standalone lab inside `eeenhub-open-labs` (also `em-studio`, `fem-studio`); theme key `eeenhub-suite-theme-v1`

### D.2 Schematic (L5 look target)

**Composer** (`SchematicEditorModal.tsx` + `schematicAutoLayout.ts` + `schematicHierarchy.ts`):

- 3-pane fullscreen: palette / infinite SVG grid / inspector
- Kinds: `pmos`, `nmos`, `res`, `cap`, `vdc`, `vpulse`, `vdd`, `gnd`, `port_in`, `port_out`, `net_label`, `subcell` (styles: `ic_block`, `inv`, `buf`, `nand`, `nor`, `opamp`)
- Orthogonal wires, Kirchhoff solder dots (degree≥3), stretch/detach, segment slide, pin lasers, 60-step undo
- Hierarchy: descend/ascend, fork master, flatten, Save Sheet / Extract Sel
- Live ERC; dual hierarchical/flat `.cir`; Layout↔Schematic ECO; From Layout sync; SVG/3×PNG
- Templates: inverter, NAND, NOR, mirror, 5T OTA, 6T SRAM, Miller op-amp, hierarchical ring/OTA

**Extracted Sch tab** (`SchematicTab.tsx`, `HierarchicalSchematicView.tsx`, `gateRecognizer.ts`): architectural / gate / transistor levels + cross-probe + live voltage color.

### D.3 Layout editor/viewer (L7 look + edit target)

**Chrome** (`App.tsx`, `LayoutCanvas.tsx`): example switcher; tools Draw/Wire/Select/Erase/Probe/Label/Ruler/Cut; Generate (PCells, RTL→GDS, SPICE→Layout, subcells); 3D / Fab menus; Modes; File I/O; EN/TR.

**Layers:** 26 built-in 3-tier + aux; 8 hatch patterns; Solo `S`; 12 themes + black/paper canvas; λ/µm HUD.

**Edit:** 100-step hierarchical undo; D₄ transforms; align/distribute; array paste; Merge `M`; hierarchy Edit-in-Place `X`; Wire Continue; Auto-Via; Multi-Via `O`; magnetic pin assist; unplaced label stamp; 8 PCells + live editor.

**Views:** cross-section cut; 3D stack (DNW/HV/MIM/salblock); Silicon Walk FPV (`⇧F`); probe/DRC halo/latch-up/density heatmaps; ratsnest flylines; `.OP` back-annotation overlay.

### D.4 Verification / SPICE / fabs (P7d–e)

- Extraction Union-Find; 20+ DRC + auto-fix; LVS graph; latch-up; CMP fill; antenna; ERC guides
- 10 sim modes: TRAN, DC, AC, S-param+Smith, Z-param, NOISE, PVT, MC, OP+truth table, gm/Id lab
- Replay SPICE on silicon; `.cir/.sp/.subckt` import; SDL place/route from SPICE
- Fab time-machine; FFT litho/OPC; microscope/FIB-SEM; JEDEC (QFN/SOIC/DIP/TQFP) + FR-4 PCB
- RTL/Boolean educational synthesizer; GDS/Magic/JSON I/O; lab certificate + `#vlsi=` share
- Modes: Zen, Shannon, Replay, Da Vinci, Neon Grid, Storm & Leaves, Arcade FX
- 8-chapter bilingual textbook; 7 educational PDKs (Sky130, GF180, IHP, FreePDK45, SCMOS variants)

### D.5 Key engine/component files to port algorithms from

| Area | Files |
| --- | --- |
| Types | `src/types/vlsi.ts` |
| Tech/PDK | `src/data/defaultTech.ts`, `pdkDeviceCatalog.ts`, `pdkStackResolver.ts` |
| Edit/PCell | `layoutEditUtils.ts`, `hierarchyEngine.ts`, `pcellGenerator.ts`, `smartPinAssist.ts` |
| Sch | `schematicAutoLayout.ts`, `schematicHierarchy.ts`, `SchematicEditorModal.tsx` |
| Extract/DRC/LVS | `extractor.ts`, `drcAutoFix.ts`, `lvsEngine.ts`, `signoffEngine.ts`, `gateRecognizer.ts` |
| SPICE | `ngspice.worker.ts`, `ngspiceClient.ts`, `spiceSimulator.ts`, `rfNoiseEngine.ts`, `bsim4Models.ts` |
| GDS/export | `gdsExporter.ts`, `spiceExporter.ts`, `svgPublicationExport.ts` |
| Canvas/3D | `LayoutCanvas.tsx`, `Layout3DModal.tsx`, `SiliconWalkFpvOverlay.tsx`, `CrossSectionDrawer.tsx` |
