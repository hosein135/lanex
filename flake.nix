{
  description = "LanEx — tools from nixpkgs binary packages, not from-source EDA builds";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/ac62194c3917d5f474c1a844b6fd6da2db95077d";

  outputs = { self, nixpkgs, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
    in {
      # nix-eda's Verilator is 5.044 because it replaces the nixpkgs source.
      # That derivation is not on cache.nixos.org, so Nix compiles it.
      # These attributes are the Hydra builds of the same tools.
      devShells = nixpkgs.lib.genAttrs systems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          librelane = pkgs.python3.pkgs.buildPythonPackage rec {
            pname = "librelane";
            version = "3.0.4";
            format = "wheel";
            src = pkgs.fetchPypi {
              inherit pname version;
              format = "wheel";
              dist = "py3";
              python = "py3";
              hash = "sha256-iXPKfmDV9rFoTKRXI6e+tfJ+RXiMYtOsuVmCQlBPo1w=";
            };
            doCheck = false;
            propagatedBuildInputs = with pkgs.python3.pkgs; [
              click
              pyyaml
              rich
              lxml
              psutil
              httpx
            ];
          };
          py = pkgs.python3.withPackages (_ps: [ librelane ]);
        in {
          default = pkgs.mkShell {
            packages = [
              py
              pkgs.yosys
              pkgs.openroad
              pkgs.magic-vlsi
              pkgs.klayout
              pkgs.iverilog
              pkgs.verilator
              pkgs.gtkwave
              pkgs.graphviz
              pkgs.git
              pkgs.coreutils
            ];
            shellHook = ''
              export LANEX_NIX=1
              export PYTHONNOUSERSITE=1
            '';
          };
        });
    };
}
