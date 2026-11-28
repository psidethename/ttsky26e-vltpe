/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_tree: architecture B - hierarchical (tree) priority encoder.
 *
 *   in[W-1:0] is split into NG = W/LEAF groups of LEAF bits.
 *   Level 1: NG parallel LEAF-bit encoders -> (group valid, local index)
 *   Level 2: an NG-bit priority encoder over the group-valid flags selects the
 *            highest non-empty group; its local index is muxed out.
 *   idx = {group, local_index[group]}
 *
 * Default W = 32, LEAF = 8 -> four 8-bit leaves + a 4-bit group selector.
 * Requires W/LEAF >= 2 and both powers of two.
 */

`default_nettype none

module pe_tree #(
    parameter integer W    = 32,
    parameter integer IW   = 5,  // $clog2(W)
    parameter integer LEAF = 8,
    parameter integer LW   = 3   // $clog2(LEAF)
) (
    input  wire [W-1:0]  in,
    output wire [IW-1:0] idx,
    output wire          valid
);

  localparam integer NG = W / LEAF;
  localparam integer GW = IW - LW;   // $clog2(NG)

  wire [NG-1:0]    gv;   // group valid
  wire [NG*LW-1:0] gi;   // packed local indices

  genvar g;
  generate
    for (g = 0; g < NG; g = g + 1) begin : g_leaf
      pe_leaf #(
          .W (LEAF),
          .IW(LW)
      ) u_leaf (
          .in (in[g*LEAF+:LEAF]),
          .idx(gi[g*LW+:LW]),
          .any(gv[g])
      );
    end
  endgenerate

  wire [GW-1:0] gsel;

  pe_leaf #(
      .W (NG),
      .IW(GW)
  ) u_sel (
      .in (gv),
      .idx(gsel),
      .any(valid)
  );

  assign idx = {gsel, gi[gsel*LW+:LW]};

endmodule
