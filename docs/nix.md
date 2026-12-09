# Nix

LanEx runs LibreLane in a pinned Nix shell. Docker remains available as the Container engine in the run menu.

| Pin | Value |
| --- | --- |
| Nix | 2.28.5 (`https://releases.nixos.org/nix/nix-2.28.5/install`) |
| nixpkgs | `github:NixOS/nixpkgs/nixos-25.05` at `ac62194c3917d5f474c1a844b6fd6da2db95077d` |
| nixpkgs for EDA | `b3aad468604d3e488d627c0b43984eb60e75e782` |
| nix-eda | `8f990fb77529c09e540e453cd836af9930ec58db` |
| Verilator | nixpkgs 5.040 (Hydra). Not nix-eda 5.044, which is a source build. |
| Caches | `cache.nixos.org` (the nixpkgs builds) |

`scripts/run-lanex-nix.sh` refuses any other Nix version. The shell downloads the nixpkgs builds of the EDA tools. It does not compile nix-eda's Verilator 5.044.

The Guide tab is the default page: PDK, MCP provider (protocol 2025-11-25, file upload, skills), Verilog-only chat, Icarus simulation, schematic / FSM / ASM / Petri, LibreLane flow, layout, then a shuttle harness.
