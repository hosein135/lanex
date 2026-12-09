{
  description = "LanEx — Nix-hermetic LibreLane cockpit";

  nixConfig = {
    extra-substituters = "https://nix-cache.fossi-foundation.org";
    extra-trusted-public-keys = "nix-cache.fossi-foundation.org:3+K59iFwXqKsL7BNu6Guy0v+uTlwsxYQxjspXzqLYQs=";
  };

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/ac62194c3917d5f474c1a844b6fd6da2db95077d";
    nixpkgs_eda.url = "github:nixos/nixpkgs/b3aad468604d3e488d627c0b43984eb60e75e782";
    nix-eda.url = "github:fossi-foundation/nix-eda/8f990fb77529c09e540e453cd836af9930ec58db";
    nix-eda.inputs.nixpkgs.follows = "nixpkgs_eda";
    # The Python package and includedTools live on the LibreLane flake, which
    # follows this nix-eda. nix-eda.legacyPackages.python3 has no librelane attr.
    librelane.url = "github:librelane/librelane/1e4f4d5bf9d2693798b12dc0c1cd0337ad266a0d";
    librelane.inputs.nix-eda.follows = "nix-eda";
  };

  outputs = { self, nixpkgs, librelane, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
    in {
      devShells = nixpkgs.lib.genAttrs systems (system:
        let
          pkgs = librelane.legacyPackages.${system};
          ll = pkgs.python3.pkgs.librelane;
          py = pkgs.python3.withPackages (_ps: [ ll ]);
        in {
          default = pkgs.mkShell {
            packages = [ py pkgs.git pkgs.gtkwave pkgs.iverilog pkgs.graphviz ] ++ ll.includedTools;
            shellHook = ''
              export LANEX_NIX=1
              export PYTHONNOUSERSITE=1
              export PYTHONPATH="${self}''${PYTHONPATH:+:}$PYTHONPATH"
            '';
          };
        });
    };
}
