/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * completion_det: two-level OR-tree completion detector of the VL-TPE.
 *   done = (|in[W-1:W/2]) | (|in[W/2-1:0])
 * For the 32-bit VL-TPE it is applied to the MSB half [31:16]:
 *   fast = |in[31:24] | |in[23:16]
 *
 * Hazard note: the input is the registered data vector, which is frozen while
 * the encoder is busy, and `done` is only sampled at a clock edge (never drives
 * a pin). Any static/dynamic hazard on the OR tree therefore settles before it
 * is sampled; this is checked by STA.
 */

`default_nettype none

module completion_det #(
    parameter integer W = 16     // must be even
) (
    input  wire [W-1:0] in,
    output wire         done
);

  localparam integer H = W / 2;

  wire hi = |in[W-1:H];
  wire lo = |in[H-1:0];

  assign done = hi | lo;

endmodule
