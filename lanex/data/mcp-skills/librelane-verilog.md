# LibreLane hierarchical Verilog

Write synthesizable Verilog that LibreLane 3 can elaborate with Yosys.

- One module per concern. A parent instantiates children by module name.
- Ports are ANSI (`input wire clk`, `output reg [7:0] y`).
- Clock is `clk`. Reset, when present, is active-low `rst_n`.
- No delays, no `initial` for logic, no hierarchical references from outside the design.
- Keep the file as module declarations only.
