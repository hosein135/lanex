# The running shell is LibreLane's published devShell (flake.nix re-exports
# librelane.devShells). That is the build already in the FOSSi cache:
# Yosys, OpenROAD, OpenSTA, Magic, Netgen, KLayout, Verilator, Icarus,
# GTKWave, and Graphviz. Do not replace those packages here; a different
# hash makes Nix compile them.
{ }
