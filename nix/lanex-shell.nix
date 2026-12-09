# The flake is the shell that actually runs. It uses nixpkgs Hydra builds for
# Yosys, OpenROAD (and its sta binary), Magic, KLayout, Icarus, Verilator,
# GTKWave, and Graphviz. nix-eda still supplies VLSI Netgen, because nixpkgs'
# `netgen` is a different program and this pin has no `netgen-vlsi`.
{ pkgs }:
pkgs.mkShell {
  packages = with pkgs; [
    yosys
    openroad
    magic-vlsi
    klayout
    iverilog
    verilator
    gtkwave
    graphviz
    git
    coreutils
  ];
}
