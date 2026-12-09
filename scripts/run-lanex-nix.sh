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
# Same as LibreLane run.sh enable_flakes: flakes stay off in nix.conf, so this
# process turns them on. The flag is required before Nix will read flake.nix.
export NIX_PATH=""
# experimental-features is not restricted. substituters and trusted-public-keys
# are: an untrusted user cannot set them here, and Nix drops them with a warning.
# The FOSSi cache is declared in flake.nix nixConfig and accepted with
# --accept-flake-config, the same place LibreLane puts it.
export NIX_CONFIG="${NIX_CONFIG:-}
experimental-features = nix-command flakes
warn-dirty = false
"
nix_cmd() {
  nix --extra-experimental-features "nix-command flakes" --accept-flake-config "$@"
}
if [ ! -f flake.lock ] || ! grep -q 'librelane/librelane' flake.lock; then
  echo "Writing flake.lock from the pinned inputs."
  nix_cmd flake lock
fi
exec nix --extra-experimental-features "nix-command flakes" --accept-flake-config \
  develop --no-update-lock-file --command \
  env LANEX_NIX=1 python3 -m lanex "$@"
