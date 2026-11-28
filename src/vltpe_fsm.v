/*
 * Copyright (c) 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N,
 *                    RV College of Engineering
 * SPDX-License-Identifier: Apache-2.0
 *
 * vltpe_fsm: control FSM of the VL-TPE (shared by all architectures so that
 * the wrapper logic is identical; flat/tree/null tie fast = 1).
 *
 *   IDLE --start--> EVAL --fast--> IDLE      (1 cycle,  cap_fast)
 *                    |
 *                    +--!fast--> SLOW2 --> IDLE   (2 cycles, cap_slow)
 *
 * One-hot state, plus dedicated busy/done flops so every pin-visible control
 * output comes straight from a flip-flop (no decode glitches).
 * Latency = number of edges from the accepting edge to the edge setting done.
 */

`default_nettype none

module vltpe_fsm (
    input  wire clk,
    input  wire rst,        // synchronous, active high
    input  wire start,      // single-cycle pulse; ignored unless IDLE
    input  wire fast,       // completion detector output
    output wire cap_fast,   // capture fast-path result at this edge
    output wire cap_slow,   // capture slow-path result at this edge
    output reg  busy,
    output reg  done
);

  (* fsm_encoding = "none" *) reg s_idle;
  (* fsm_encoding = "none" *) reg s_eval;
  (* fsm_encoding = "none" *) reg s_slow;

  wire go    = s_idle & start;
  wire stuck = ~(s_idle | s_eval | s_slow);   // recovery from an illegal state

  assign cap_fast = s_eval & fast;
  assign cap_slow = s_slow;

  always @(posedge clk) begin
    if (rst) begin
      s_idle <= 1'b1;
      s_eval <= 1'b0;
      s_slow <= 1'b0;
      busy   <= 1'b0;
      done   <= 1'b0;
    end else begin
      s_idle <= (s_idle & ~start) | cap_fast | cap_slow | stuck;
      s_eval <= go;
      s_slow <= s_eval & ~fast;
      busy   <= go | (s_eval & ~fast);
      if (go) done <= 1'b0;
      else if (cap_fast | cap_slow) done <= 1'b1;
    end
  end

endmodule
