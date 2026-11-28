// SPDX-FileCopyrightText: 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RVCE)
// SPDX-License-Identifier: Apache-2.0
//
// Plain-Verilog self-checking testbench (no cocotb needed). Drives the
// tt_um_psidethename_vltpe pins with the documented protocol, compares every
// encode with a Verilog reference function and checks the latency.
//
// Run (from test/):
//   iverilog -g2012 -DTB_ARCH=2 -o selfcheck.vvp ../src/*.v tb_selfcheck.v
//   vvp -n selfcheck.vvp
// TB_ARCH must match `localparam integer ARCH` in src/project.v.

`timescale 1ns / 1ps
`default_nettype none

`ifndef TB_ARCH
`define TB_ARCH 2
`endif

module tb_selfcheck;

  reg clk = 1'b0;
  always #10 clk = ~clk;          // 50 MHz

  reg        rst_n = 1'b0;
  reg  [7:0] ui_in = 8'd0;
  reg  [7:0] uio_in = 8'd0;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  tt_um_psidethename_vltpe dut (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  integer n_pass = 0;
  integer n_fail = 0;
  integer n_slow = 0;
  integer i;
  integer seed;
  reg [31:0] v;

  function [4:0] ref_idx(input [31:0] x);
    integer k;
    begin
      ref_idx = 5'd0;
      for (k = 0; k < 32; k = k + 1)
        if (x[k]) ref_idx = k[4:0];
      if (`TB_ARCH == 3) ref_idx = 5'd0;
    end
  endfunction

  task write_byte(input [1:0] sel, input [7:0] val);
    begin
      @(negedge clk);
      ui_in       = val;
      uio_in[1:0] = sel;
      uio_in[2]   = 1'b0;
      @(negedge clk);
      uio_in[2] = 1'b1;
      repeat (3) @(negedge clk);
      uio_in[2] = 1'b0;
      repeat (4) @(negedge clk);
    end
  endtask

  task load(input [31:0] x);
    begin
      write_byte(2'd0, x[7:0]);
      write_byte(2'd1, x[15:8]);
      write_byte(2'd2, x[23:16]);
      write_byte(2'd3, x[31:24]);
    end
  endtask

  task check(input [31:0] x);
    integer lat;
    integer n;
    integer e_lat;
    reg     seen;
    reg     fin;
    reg     e_valid;
    reg     e_slow;
    reg [4:0] e_idx;
    begin
      load(x);
      @(negedge clk);
      uio_in[3] = 1'b1;
      lat  = 0;
      seen = 1'b0;
      fin  = 1'b0;
      for (n = 0; n < 12; n = n + 1) begin
        @(negedge clk);
        if (n == 2) uio_in[3] = 1'b0;
        if (uio_oe !== 8'hF0 || uio_out[3:0] !== 4'h0 ||
            {uio_out[6], uio_out[5], uio_out[4]} !== {uo_out[7], uo_out[5], uo_out[6]}) begin
          $display("FAIL %h: bad uio_oe/uio_out (%b %b)", x, uio_oe, uio_out);
          n_fail = n_fail + 1;
        end
        if (!fin) begin
          if (uio_out[7]) begin
            lat  = lat + 1;
            seen = 1'b1;
          end else if (seen) begin
            fin = 1'b1;
          end
        end
      end
      e_idx   = ref_idx(x);
      e_valid = |x;
      e_slow  = (`TB_ARCH == 2) ? (x[31:16] == 16'd0) : 1'b0;
      e_lat   = e_slow ? 2 : 1;
      if (uo_out[6] !== 1'b1 || uo_out[5] !== e_valid || uo_out[4:0] !== e_idx ||
          uo_out[7] !== e_slow || lat != e_lat) begin
        $display("FAIL %h: idx=%0d/%0d valid=%b/%b slow=%b/%b done=%b lat=%0d/%0d",
                 x, uo_out[4:0], e_idx, uo_out[5], e_valid, uo_out[7], e_slow,
                 uo_out[6], lat, e_lat);
        n_fail = n_fail + 1;
      end else begin
        n_pass = n_pass + 1;
      end
      if (uo_out[7]) n_slow = n_slow + 1;
    end
  endtask

  initial begin
    rst_n = 1'b0;
    repeat (10) @(posedge clk);
    @(negedge clk);
    rst_n = 1'b1;
    repeat (4) @(negedge clk);

    for (i = 0; i < 32; i = i + 1) check(32'd1 << i);
    check(32'h00000000);
    check(32'hFFFFFFFF);
    check(32'hFFFF0000);
    check(32'h0000FFFF);
    check(32'h00010000);
    check(32'h0000FFFE);
    check(32'hAAAAAAAA);
    check(32'h55555555);
    check(32'h80000001);

    seed = 2026;
    for (i = 0; i < 1000; i = i + 1) begin
      v = $random(seed);
      v = v >> ($random(seed) & 31);   // spread the highest set bit over 0..31
      check(v);
    end

    $display("SELFCHECK arch=%0d pass=%0d fail=%0d slow_path=%0d", `TB_ARCH, n_pass,
             n_fail, n_slow);
    if (n_fail != 0) $fatal(1, "SELFCHECK FAILED");
    $finish;
  end

endmodule
