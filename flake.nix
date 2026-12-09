{
  description = "LanEx — Nix-hermetic LibreLane cockpit";

  nixConfig = {
    extra-experimental-features = [ "nix-command" "flakes" ];
    extra-substituters = [ "https://nix-cache.fossi-foundation.org" ];
    extra-trusted-public-keys = [
      "nix-cache.fossi-foundation.org:3+K59iFwXqKsL7BNu6Guy0v+uTlwsxYQxjspXzqLYQs="
    ];
  };

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/ac62194c3917d5f474c1a844b6fd6da2db95077d";
    nixpkgs_eda.url = "github:nixos/nixpkgs/b3aad468604d3e488d627c0b43984eb60e75e782";
    nix-eda.url = "github:fossi-foundation/nix-eda/8f990fb77529c09e540e453cd836af9930ec58db";
    nix-eda.inputs.nixpkgs.follows = "nixpkgs_eda";
  };

  outputs = { self, nixpkgs, nix-eda, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
    in {
      devShells = nixpkgs.lib.genAttrs systems (system:
        let
          eda = nix-eda.legacyPackages.${system};
          py = eda.python3.withPackages (ps: [ ps.librelane ]);
          tools = eda.librelane.includedTools or [ ];
        in eda.mkShell {
          packages = [ py eda.git eda.gtkwave eda.iverilog eda.graphviz ] ++ tools;
          shellHook = ''
            export LANEX_NIX=1
            export PYTHONNOUSERSITE=1
            export PYTHONPATH="${self}''${PYTHONPATH:+:}$PYTHONPATH"
          '';
        });
    };
}
