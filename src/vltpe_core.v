/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * vltpe_core: encoder core with registered outputs, behind one interface for
 * every architecture compared in the study.
 *
 *   ARCH = 0 : A - flat 32-bit PE,            fixed 1 cycle, slow = 0
 *   ARCH = 1 : B - tree PE (4 x 8-bit leaves), fixed 1 cycle, slow = 0
 *   ARCH = 2 : C - VL-TPE (2 x 16-bit + completion detector), 1 or 2 cycles
 *   ARCH = 3 : NULL reference - computes valid = |data only (idx = 0),
 *              used to subtract the wrapper from the area comparison
 *
 * The data input must stay constant while busy (guaranteed by the top level).
 * Hence data[15:0] -> {idx, valid} in ARCH 2 really has two cycles; the
 * Tiny Tapeout flow still times it as a single-cycle path (pessimistic, safe).
 */

`default_nettype none

module vltpe_core #(
    parameter integer ARCH = 2
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        start,
    input  wire [31:0] data,
    output reg  [4:0]  idx,
    output reg         valid,
    output reg         slow,
    output wire        busy,
    output wire        done
);

  wire       fast;      // completion: 1 -> result ready after the EVAL cycle
  wire [4:0] f_idx;     // result captured on the fast (1-cycle) path
  wire       f_valid;
  wire [4:0] s_idx;     // result captured on the slow (2-cycle) path
  wire       s_valid;

  generate
    if (ARCH == 0) begin : g_flat
      pe_flat #(
          .W (32),
          .IW(5)
      ) u_pe (
          .in   (data),
          .idx  (f_idx),
          .valid(f_valid)
      );
      assign fast    = 1'b1;
      assign s_idx   = 5'd0;
      assign s_valid = 1'b0;

    end else if (ARCH == 1) begin : g_tree
      pe_tree #(
          .W   (32),
          .IW  (5),
          .LEAF(8),
          .LW  (3)
      ) u_pe (
          .in   (data),
          .idx  (f_idx),
          .valid(f_valid)
      );
      assign fast    = 1'b1;
      assign s_idx   = 5'd0;
      assign s_valid = 1'b0;

    end else if (ARCH == 3) begin : g_null
      assign f_idx   = 5'd0;
      assign f_valid = |data;
      assign fast    = 1'b1;
      assign s_idx   = 5'd0;
      assign s_valid = 1'b0;

    end else begin : g_vltpe
      wire [3:0] msb_idx;
      wire [3:0] lsb_idx;
      wire       msb_any;   // equal to fast; kept only for structural symmetry
      wire       lsb_any;

      // MSB-half sub-encoder (fast path)
      pe_leaf #(
          .W (16),
          .IW(4)
      ) u_msb (
          .in (data[31:16]),
          .idx(msb_idx),
          .any(msb_any)
      );

      // LSB-half sub-encoder (slow path)
      pe_leaf #(
          .W (16),
          .IW(4)
      ) u_lsb (
          .in (data[15:0]),
          .idx(lsb_idx),
          .any(lsb_any)
      );

      // Completion detector: two-level OR tree over the MSB half
      completion_det #(
          .W(16)
      ) u_cd (
          .in  (data[31:16]),
          .done(fast)
      );

      assign f_idx   = {1'b1, msb_idx};
      assign f_valid = 1'b1;
      assign s_idx   = {1'b0, lsb_idx};
      assign s_valid = lsb_any;

      wire _unused_vl = msb_any;
    end
  endgenerate

  wire cap_fast;
  wire cap_slow;

  vltpe_fsm u_fsm (
      .clk     (clk),
      .rst     (rst),
      .start   (start),
      .fast    (fast),
      .cap_fast(cap_fast),
      .cap_slow(cap_slow),
      .busy    (busy),
      .done    (done)
  );

  // Registered results: they only change at a capture edge, so the pins
  // never see the combinational encoders.
  always @(posedge clk) begin
    if (rst) begin
      idx   <= 5'd0;
      valid <= 1'b0;
      slow  <= 1'b0;
    end else if (cap_fast) begin
      idx   <= f_idx;
      valid <= f_valid;
      slow  <= 1'b0;
    end else if (cap_slow) begin
      idx   <= s_idx;
      valid <= s_valid;
      slow  <= 1'b1;
    end
  end

endmodule
