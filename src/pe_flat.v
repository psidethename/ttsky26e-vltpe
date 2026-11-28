/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_flat: architecture A - conventional flat 32-bit priority encoder.
 * A single 32-input priority function (bit 31 = highest priority), written as
 * one behavioural priority chain. Note: synthesis (Yosys/ABC) is free to
 * restructure this; "flat RTL" does not guarantee a flat netlist.
 *   idx   = floor(log2(in)), 0 when in == 0
 *   valid = |in
 */

`default_nettype none

module pe_flat #(
    parameter integer W  = 32,
    parameter integer IW = 5     // must be $clog2(W)
) (
    input  wire [W-1:0]  in,
    output reg  [IW-1:0] idx,
    output wire          valid
);

  integer i;

  always @* begin
    idx = {IW{1'b0}};
    for (i = 0; i < W; i = i + 1)
      if (in[i]) idx = i[IW-1:0];
  end

  assign valid = |in;

endmodule
