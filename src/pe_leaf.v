/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_leaf: W-bit highest-set-bit priority encoder (bit W-1 = highest priority).
 *   idx = index of the highest set bit, 0 when in == 0
 *   any = |in
 * Used as the 16-bit sub-encoder of the VL-TPE and as the 8-bit leaf /
 * 4-bit group selector of the tree encoder.
 */

`default_nettype none

module pe_leaf #(
    parameter integer W  = 16,
    parameter integer IW = 4     // must be $clog2(W)
) (
    input  wire [W-1:0]  in,
    output reg  [IW-1:0] idx,
    output wire          any
);

  integer i;

  // Bounded loop, unrolled at elaboration: the last (highest) set bit wins.
  always @* begin
    idx = {IW{1'b0}};
    for (i = 0; i < W; i = i + 1)
      if (in[i]) idx = i[IW-1:0];
  end

  assign any = |in;

endmodule
