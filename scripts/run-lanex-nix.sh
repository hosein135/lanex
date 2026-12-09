#!/usr/bin/env bash
# Start LanEx inside the pinned Nix shell (Nix 2.28.5, nixpkgs nixos-25.05).
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"
PIN="2.28.5"
if ! command -v nix >/dev/null 2>&1; then
  echo "Nix ${PIN} is not installed."
  echo "Install that exact version from https://releases.nixos.org/nix/nix-${PIN}/install"
  exit 1
fi
ver="$(nix --version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -n1 || true)"
if [ "$ver" != "$PIN" ]; then
  echo "This tree requires Nix ${PIN}. This machine has Nix ${ver:-unknown}."
  echo "Other versions are refused so the flake pins stay stable."
  exit 1
fi
exec nix --accept-flake-config develop --no-update-lock-file --command \
  env LANEX_NIX=1 python3 -m lanex "$@"
