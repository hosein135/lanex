# Documented shell contents. The flake builds the real shell from nix-eda so
# LibreLane and its EDA tools stay on the same pin as devops/.tack/pins.toml.
{ eda }:
let
  py = eda.python3.withPackages (ps: [ ps.librelane ]);
in
eda.mkShell {
  packages = [ py eda.git eda.gtkwave eda.iverilog eda.graphviz ] ++ (eda.librelane.includedTools or [ ]);
}
