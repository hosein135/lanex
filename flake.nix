{
  description = "LanEx — Nix-hermetic LibreLane cockpit";

  # Same cache declaration as LibreLane devops/flake.nix. --accept-flake-config
  # in scripts/run-lanex-nix.sh accepts it.
  nixConfig = {
    extra-substituters = "https://nix-cache.fossi-foundation.org";
    extra-trusted-public-keys = "nix-cache.fossi-foundation.org:3+K59iFwXqKsL7BNu6Guy0v+uTlwsxYQxjspXzqLYQs=";
  };

  inputs = {
    # Do not follow a different nix-eda. LibreLane's lock is the one the FOSSi
    # cache was built from; overriding it changes every tool hash and Nix
    # compiles them.
    librelane.url = "github:librelane/librelane/1e4f4d5bf9d2693798b12dc0c1cd0337ad266a0d";
  };

  outputs = { self, librelane, ... }: {
    # LibreLane's own dev shell: Yosys, OpenROAD, OpenSTA, Magic, Netgen,
    # KLayout, Verilator, Icarus, GTKWave, and Graphviz, as already built.
    devShells = librelane.devShells;
  };
}
