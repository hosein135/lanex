# Nix

LanEx runs LibreLane in a pinned Nix shell. Docker remains available as the Container engine in the run menu.

| Pin | Value |
| --- | --- |
| Nix | 2.28.5 (`https://releases.nixos.org/nix/nix-2.28.5/install`) |
| nixpkgs | `github:NixOS/nixpkgs/nixos-25.05` at `ac62194c3917d5f474c1a844b6fd6da2db95077d` |
| nixpkgs for EDA | `b3aad468604d3e488d627c0b43984eb60e75e782` |
| nix-eda | `8f990fb77529c09e540e453cd836af9930ec58db` |
| LibreLane | `1e4f4d5bf9d2693798b12dc0c1cd0337ad266a0d` (its own lock, the FOSSi cache) |
| Caches | `cache.nixos.org`, `https://nix-cache.fossi-foundation.org` |

`scripts/run-lanex-nix.sh` refuses any other Nix version. The first `nix develop` downloads the EDA tools from the FOSSi cache.

The Guide tab is the default page: PDK, MCP provider (protocol 2025-11-25, file upload, skills), Verilog-only chat, Icarus simulation, schematic / FSM / ASM / Petri, LibreLane flow, layout, then a shuttle harness.
