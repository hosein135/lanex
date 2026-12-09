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
# Flakes only. The tools come from cache.nixos.org (the nixpkgs builds).
# Do not point this at nix-eda: its Verilator is 5.044 and is compiled here
# because the FOSSi cache is not available to an untrusted user.
export NIX_PATH=""
export NIX_CONFIG="${NIX_CONFIG:-}
experimental-features = nix-command flakes
warn-dirty = false
"
nix_cmd() {
  nix --extra-experimental-features "nix-command flakes" --accept-flake-config "$@"
}
# Re-lock when flake.nix changes. The previous lock followed a different
# nix-eda, so its tool hashes were not the ones in the FOSSi cache.
if [ ! -f flake.lock ] || [ flake.nix -nt flake.lock ]; then
  echo "Writing flake.lock from the pinned inputs."
  nix_cmd flake lock
fi
exec nix --extra-experimental-features "nix-command flakes" --accept-flake-config \
  develop --no-update-lock-file --command \
  env LANEX_NIX=1 python3 -m lanex "$@"
