# Pins and hierarchy

- Inputs on the left of a symbol, outputs on the right, clock along the bottom.
- Name ports the way the schematic will label them. Do not invent power pins (`VPWR`, `VGND`) unless the user asked for a gate-level netlist with `USE_POWER_PINS`.
- Prefer a small hierarchy (a top plus leaf modules) over one flat module when the request names more than one function.
