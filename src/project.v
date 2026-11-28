/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * VL-TPE: 32-bit Variable-Latency Telescopic Priority Encoder - Tiny Tapeout
 * TTSKY26e, 1x1 tile.
 *
 * Highest set bit wins (bit 31 = highest priority). INDEX = floor(log2(IN));
 * all-zero input gives VALID = 0, INDEX = 0.
 *   MSB half [31:16] non-zero -> fast path, result 1 cycle after START accept
 *   MSB half all zero        -> slow path, result 2 cycles after accept
 *
 * Pin map
 *   ui_in[7:0]   : data byte
 *   uio_in[1:0]  : byte select (0 = bits 7:0 ... 3 = bits 31:24)
 *   uio_in[2]    : WR    - rising edge writes ui_in into the selected byte
 *   uio_in[3]    : START - rising edge launches an encode
 *   uo_out[4:0]  : INDEX
 *   uo_out[5]    : VALID
 *   uo_out[6]    : DONE
 *   uo_out[7]    : SLOW  (1 = result came from the 2-cycle slow path)
 *   uio_out[7:4] : {BUSY, SLOW, VALID, DONE}
 *   uio_oe       : 8'b1111_0000 (constant; uio[3:0] are never driven)
 *
 * WR / START are synchronised (2 FF) and edge-detected. WR and START are
 * ignored while BUSY; if both edges are detected in the same cycle START wins
 * and the write is dropped. ui_in / byte select must be stable from 1 clock
 * before WR rises until 4 clocks after. ena is ignored (always 1 when powered).
 *
 * Timing note: the Tiny Tapeout flow signs off every reg-to-reg path in one
 * clock period (no multicycle SDC). The slow path is still genuinely 2 cycles
 * in this RTL (data register frozen while busy), so it simply has margin.
 */

`default_nettype none

module tt_um_psidethename_vltpe (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // Architecture under test. The submission (main branch) uses 2.
  //   0 = flat PE, 1 = tree PE, 2 = VL-TPE, 3 = NULL (valid only, PPA reference)
  // The ppa-* comparison branches change only this line.
  localparam integer ARCH = 2;

  // ---------------- reset synchroniser ----------------
  reg [1:0] rst_sync;
  always @(posedge clk) rst_sync <= {rst_sync[0], rst_n};
  wire rst = ~rst_sync[1];

  // ---------------- strobe synchronisers + rising-edge detect ----------------
  // The *_prev flops always follow the synchronised level (also during reset),
  // so a strobe that is already high when reset is released is not mistaken
  // for a rising edge.
  reg [1:0] wr_sync;
  reg [1:0] st_sync;
  reg       wr_prev;
  reg       st_prev;
  always @(posedge clk) begin
    wr_sync <= {wr_sync[0], uio_in[2]};
    st_sync <= {st_sync[0], uio_in[3]};
    wr_prev <= wr_sync[1];
    st_prev <= st_sync[1];
  end
  wire wr_pulse = wr_sync[1] & ~wr_prev & ~rst;
  wire st_pulse = st_sync[1] & ~st_prev & ~rst;

  // ---------------- encoder core ----------------
  wire [4:0] idx;
  wire       valid;
  wire       slow;
  wire       busy;
  wire       done;

  // ---------------- 32-bit data register (byte-wise loaded) ----------------
  // Frozen while busy and in the cycle START is accepted.
  reg  [31:0] data;
  wire        wr_en = wr_pulse & ~busy & ~st_pulse;

  always @(posedge clk) begin
    if (rst) begin
      data <= 32'd0;
    end else if (wr_en) begin
      case (uio_in[1:0])
        2'd0: data[7:0]   <= ui_in;
        2'd1: data[15:8]  <= ui_in;
        2'd2: data[23:16] <= ui_in;
        default: data[31:24] <= ui_in;
      endcase
    end
  end

  vltpe_core #(
      .ARCH(ARCH)
  ) u_core (
      .clk  (clk),
      .rst  (rst),
      .start(st_pulse),
      .data (data),
      .idx  (idx),
      .valid(valid),
      .slow (slow),
      .busy (busy),
      .done (done)
  );

  // ---------------- outputs (all driven directly by flip-flops) ----------------
  assign uo_out  = {slow, done, valid, idx};
  assign uio_out = {busy, slow, valid, done, 4'b0000};
  assign uio_oe  = 8'b1111_0000;

  // List all unused inputs to prevent warnings
  wire _unused = &{ena, uio_in[7:4], 1'b0};

endmodule
