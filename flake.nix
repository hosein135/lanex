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

  outputs = { self, nixpkgs, nixpkgs_eda, librelane, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
    in {
      # LibreLane and nix-eda replace these with their own source builds:
      # Yosys 0.62, OpenROAD, OpenSTA, ABC, OR-Tools 9.14, Magic, KLayout,
      # Icarus (a git snapshot), Verilator 5.044, and GHDL. nixpkgs already
      # has Hydra builds of the same tools. Netgen stays nix-eda's package:
      # nixpkgs' `netgen` is the NGSolve mesh generator, and `netgen-vlsi`
      # is not in this pin.
      devShells = nixpkgs.lib.genAttrs systems (system:
        let
          pkgs = librelane.legacyPackages.${system};
          npkgs = nixpkgs_eda.legacyPackages.${system};
          lib = pkgs.lib;
          # LibreLane calls yosys.withPlugins / yosys.withPythonPackages and
          # openroad.withPythonPackages. The nixpkgs binaries do not carry
          # those wrappers, so add them around the already-built packages.
          withPython = target:
            let
              call = target': pkglist:
                pkgs.buildPythonEnvForInterpreter {
                  target = lib.extendDerivation true { python3 = npkgs.python3; } target';
                  inherit lib;
                  inherit (pkgs) buildEnv makeBinaryWrapper;
                }
                pkglist;
            in
            (pkglist: call target pkglist)
            // {
              override = args: pkglist: call (args.target or target) pkglist;
            };
          yosys = lib.extendDerivation true {
            python3 = npkgs.python3;
            withPlugins = plugins:
              lib.extendDerivation true { python3 = npkgs.python3; } (npkgs.yosys.withPlugins plugins);
            withPythonPackages = withPython npkgs.yosys;
          } npkgs.yosys;
          openroad = lib.extendDerivation true {
            python3 = npkgs.python3;
            withPythonPackages = withPython npkgs.openroad;
          } npkgs.openroad;
          ll = pkgs.python3.pkgs.librelane.override {
            inherit yosys openroad;
            # nixpkgs OpenROAD ships the sta binary; there is no separate OpenSTA package.
            opensta = npkgs.openroad;
            verilator = npkgs.verilator;
            iverilog = npkgs.iverilog;
            magic-vlsi = npkgs.magic-vlsi;
            klayout-app = npkgs.klayout;
            klayout = npkgs.klayout;
            yosys-plugin-set = [ ];
          };
          py = pkgs.python3.withPackages (_ps: [ ll ]);
        in {
          default = pkgs.mkShell {
            packages = [ py ]
              ++ ll.includedTools
              ++ [ npkgs.git npkgs.gtkwave npkgs.graphviz npkgs.coreutils ];
            shellHook = ''
              export LANEX_NIX=1
              export PYTHONNOUSERSITE=1
              export PATH="${py}/bin:${pkgs.lib.makeBinPath ll.includedTools}:$PATH"
            '';
          };
        });
    };
}
