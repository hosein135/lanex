# Documented shell contents. The flake builds the real shell from the LibreLane
# package set (nix-eda plus the LibreLane overlay), same pins as .tack/pins.toml.
{ pkgs }:
let
  ll = pkgs.python3.pkgs.librelane;
  py = pkgs.python3.withPackages (_ps: [ ll ]);
in
pkgs.mkShell {
  packages = [ py pkgs.git pkgs.gtkwave pkgs.iverilog pkgs.graphviz ] ++ ll.includedTools;
}
