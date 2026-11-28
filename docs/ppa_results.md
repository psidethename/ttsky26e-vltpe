# VL-TPE: Measured Results (Stage 3 + Stage 5)

Every number below was copied from a completed GitHub Actions run of this repository. Each section is labelled with its source:

| Label | Source |
|---|---|
| **[RTL-SIM]** | `test` workflow: cocotb 2.1.0 + Icarus, and the plain-Verilog self-check |
| **[GL-SIM]** | `gds` workflow, `gl_test` job: the same cocotb tests on the routed gate-level netlist |
| **[SYNTH]** | LibreLane Yosys synthesis report (`06-yosys-synthesis/reports/stat.json`), before placement |
| **[ROUTED]** | LibreLane final metrics and post-route STA (`55-openroad-stapostpnr`), after place, CTS, route and RC extraction |
| **[THEORY]** | Formulas from `docs/architecture.md` §2 |

Flow: Tiny Tapeout `tt-gds-action@ttsky26e` (LibreLane), `sky130A`, `sky130_fd_sc_hd`, 1x1 tile, unmodified template `src/config.json` (`CLOCK_PERIOD = 20 ns`, `PL_TARGET_DENSITY_PCT = 60`).

All four builds use the same wrapper and the same flow. They differ only in `localparam integer ARCH` in `src/project.v`.

| Build | Branch | gds run |
|---|---|---|
| A flat | `ppa-flat` | 46175769132 |
| B tree (4×8 + selector) | `ppa-tree` | 46175773304 |
| C VL-TPE (**submitted**) | `main` | 46175641732 |
| NULL (valid only) | `ppa-null` | 46175777462 |

---

## 1. Functional verification

**[RTL-SIM]** `test` workflow on `main`: **11/11 cocotb tests pass**. The plain-Verilog self-check passes **1041/1041** encodes with 0 failures.

**[GL-SIM]** `gl_test` on `main`: **11/11 pass** on the routed netlist.

The `ppa-*` branches pass the same 11 tests against their own reference model (fixed 1-cycle, `SLOW = 0`).

Randomized tests, 250 vectors per distribution, fixed seeds, VL-TPE:

| Distribution | p (theory) | pass / fail | Slow fraction, theory | Slow fraction, **measured** | Mean latency, theory | Mean latency, **measured** |
|---|---|---|---|---|---|---|
| D1 uniform 32-bit | 0.999985 | 250 / 0 | 0.000015 | **0.000** | 1.0000 | **1.000** |
| D2 uniform bit position | 0.5 | 250 / 0 | 0.500 | **0.480** | 1.500 | **1.480** |
| D3 MSB-biased (70/27/3) | 0.70 | 250 / 0 | 0.300 | **0.308** | 1.300 | **1.308** |
| D4 LSB-biased (10/85/5) | 0.10 | 250 / 0 | 0.900 | **0.924** | 1.900 | **1.924** |

The measured mean latency equals 1 + (measured slow fraction) in every case, which confirms that the latency is exactly 1 or 2 cycles. A Monte-Carlo run of the input model with 10⁵ samples gives slow fractions of 0.00001 / 0.501 / 0.300 / 0.900.

The directed tests also pass:
- all 32 walking ones;
- all-zero and all-ones inputs;
- `0xFFFF0000`, `0x0000FFFF`, `0x00010000`, `0x0000FFFE`;
- the alternating patterns;
- highest set bit with random lower bits;
- all 24 byte orders;
- WR in the START-accept, EVAL and SLOW2 cycles (dropped);
- START during SLOW2 (ignored);
- reset during an encode;
- strobes held high across reset;
- `uio_oe == 0xF0` and the `uio` output copies, checked every cycle.

---

## 2. Area

| Metric | A flat | B tree | **C VL-TPE** | NULL |
|---|---|---|---|---|
| **[SYNTH]** cells | 203 | 214 | **220** | 159 |
| **[SYNTH]** std-cell area (µm²) | 2258.4 | 2298.5 | **2398.6** | 1863.0 |
| **[SYNTH]** flip-flops | 49 | 49 | **52** | 44 |
| **[SYNTH]** core area = total − NULL (µm²) | 395.4 | 435.4 | **535.5** | 0 |
| **[ROUTED]** std cells (incl. taps, CTS, repair/hold buffers) | 484 | 498 | **505** | 472 |
| **[ROUTED]** std-cell area (µm²) | 3218.1 | 3288.2 | **3405.8** | 3130.5 |
| **[ROUTED]** utilisation of core | 19.5 % | 19.9 % | **20.6 %** | 19.0 % |
| **[ROUTED]** die / core area (µm²) | 17954.7 / 16493.3 | same | same | same |

**VL-TPE costs the most area.**

* Total synthesized area is **+6.2 % vs flat** and **+4.4 % vs tree**.
* Encoder core area (total minus the NULL build) is **+35.4 % vs flat** and **+23.0 % vs tree**.
* The extra cost comes from three things:
  * 3 more flip-flops (the SLOW2 state, a separate `busy` and the `slow` result flop; flat and tree optimise these away);
  * the second capture path into the result registers, which acts as a 2:1 mux on `idx`/`valid`;
  * the completion detector. A tree reuses its group-valid OR logic for VALID, but in the VL-TPE the completion detector also drives the capture control.

---

## 3. Timing

All timing is **[ROUTED]**, from post-route STA with extracted parasitics. The worst corner is `max_ss_100C_1v60`, and TT is `nom_tt_025C_1v80`.

### 3.1 Signoff numbers for the whole tile

| | A flat | B tree | **C VL-TPE** | NULL |
|---|---|---|---|---|
| Worst setup slack, all corners (ns) | 11.859 | 12.292 | **12.894** | 11.287 |
| Fmax = 1/(20 − WNS) | 122.8 MHz | 129.7 MHz | **140.7 MHz** | 114.8 MHz |
| Limiting path | data[3] → INDEX[0] | `rst_sync` → data[0] | data[27] → `slow` | `rst_sync` → data[26] |
| Worst hold slack (ns) | 0.107 | 0.106 | 0.108 | 0.286 |
| Setup / hold violations | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

**These whole-tile Fmax figures are not an architecture comparison.** In the tree and NULL builds, the limiting path is the **wrapper's reset synchroniser**: one flop fanning out to every reset flop, buffered differently in each placement run. The NULL build has no encoder at all, yet it has the worst Fmax. The run-to-run variation from this path is about 1.4 ns. Section 3.2 therefore isolates the encoder paths.

All builds meet the 50 MHz (20 ns) target with more than 11 ns of slack. Real-chip speed is in any case limited by the pads, which are rated at about 33 MHz output toggle and 66 MHz input.

### 3.2 Encoder paths only (data register → result / control registers)

| Worst-corner value (ns) | A flat | B tree | **C VL-TPE** | NULL |
|---|---|---|---|---|
| Worst endpoint | INDEX[0] | INDEX[0] | `slow` | VALID |
| Slack | 11.859 | 13.857 | **12.894** | 13.283 |
| Encoder-limited period T = 20 − slack | 8.141 | 6.143 | **7.106** | 6.717 |
| Encoder-limited Fmax | 122.8 MHz | 162.8 MHz | **140.7 MHz** | 148.9 MHz |
| Logic delay, excluding clk→Q and hold-fix buffers | 5.700 | 4.899 | **5.666** (`done`) | 4.331 |
| Logic levels on that path | 16 | 5 | **6** | 3 |
| Hold-fix delay buffer on that path | 1.217 | 0 | 1.094 (`slow`) | 1.186 |
| TT-corner logic delay | 2.953 | 2.164 | **2.495** | 1.872 |

Key observations:

1. **The "flat" RTL became a 16-level ripple chain.** ABC mapped INDEX[0] of the 32-input priority function to a chain of 13 `o21ba` cells. This minimises area but makes it the slowest encoder, as predicted in `architecture.md` §1, where the RTL style does not fix the netlist structure.
2. **The tree is the fastest encoder,** with 5 logic levels.
3. **The VL-TPE's critical path is the completion detector.** The path is `data[27]` → OR4 → OR2 → OR3 (the MSB-half OR tree) → AND (`s_eval & fast` = capture-fast) → the result and control flops. The INDEX endpoints take the same route: OR tree → capture-enable → result mux (8 levels). **The LSB sub-encoder is not on the critical path.** Every endpoint's worst path starts in the MSB half, so a multicycle constraint on the slow path would **not** raise the VL-TPE's Fmax in this implementation. The planned `exp-mcp` experiment is therefore unnecessary, and it was not built.

### 3.3 Break-even with measured delays

Here r = T_flat / T_vl and p\* = 2 − r (architecture.md §2.2). The VL-TPE beats a 1-cycle design only if p > p\*.

| Comparison | Delay basis | r | p\* | Verdict |
|---|---|---|---|---|
| VL-TPE vs flat | encoder-limited period, worst corner | 8.141 / 7.106 = 1.146 | **0.854** | wins only if more than 85 % of inputs take the fast path |
| VL-TPE vs flat | logic only, worst corner | 5.700 / 5.666 = 1.006 | **0.994** | practically never |
| VL-TPE vs flat | logic only, TT | 2.953 / 2.495 = 1.184 | **0.816** | wins only if p > 0.82 |
| VL-TPE vs tree | encoder-limited period, worst corner | 6.143 / 7.106 = 0.864 | 1.136 | **never** |
| VL-TPE vs tree | logic only, TT | 2.164 / 2.495 = 0.867 | 1.133 | **never** |

Time per operation at each design's encoder-limited period in the worst corner. The latency is T × cycles, using the measured mean latency from §1. This combines **measured** T with **simulated** latency:

| Workload | A flat (1 cycle) | B tree (1 cycle) | **C VL-TPE (measured cycles)** |
|---|---|---|---|
| D1 uniform | 8.14 ns | 6.14 ns | 7.11 ns (1.000) |
| D2 bit position | 8.14 ns | 6.14 ns | 10.52 ns (1.480) |
| D3 MSB-biased | 8.14 ns | 6.14 ns | 9.30 ns (1.308) |
| D4 LSB-biased | 8.14 ns | 6.14 ns | 13.67 ns (1.924) |

---

## 4. Routing, congestion and physical checks

| **[ROUTED]** | A flat | B tree | **C VL-TPE** | NULL |
|---|---|---|---|---|
| Global-route usage (demand / resources) | 7.37 % | 8.02 % | **8.10 %** | 7.25 % |
| Global-route overflow (H / V / total) | 0 / 0 / 0 | 0 / 0 / 0 | **0 / 0 / 0** | 0 / 0 / 0 |
| Detailed-route wirelength (µm) | 5598 | 5998 | **5901** | 5316 |
| Vias (global route) | 1732 | 1797 | **1887** | 1670 |
| Route DRC / Magic DRC / LVS / antenna | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | **0 / 0 / 0 / 0** | 0 / 0 / 0 / 0 |
| Max slew / max cap violations | 0 / 0 | 0 / 0 | **0 / 0** | 0 / 0 |

There is no congestion in any build. The `main` build also passed the Tiny Tapeout **precheck**.

## 5. Power

**[ROUTED]**, OpenROAD `power__total`, using the **flow's default vectorless switching activity**. This is not workload-driven and not measured on silicon.

| | A flat | B tree | **C VL-TPE** | NULL |
|---|---|---|---|---|
| Total (mW) | 0.3098 | 0.3109 | **0.3101** | 0.2735 |
| Internal / switching (mW) | 0.2415 / 0.068 | 0.2404 / 0.071 | **0.2401 / 0.070** | 0.2162 / 0.057 |

The three encoders differ by less than 0.4 %. With default activity, this estimate cannot separate them. The clock tree and flip-flops dominate. Workload-dependent power, such as the VL-TPE idling its second cycle on fast-path inputs, would need simulation-based (VCD/SAIF) power analysis, which the Tiny Tapeout flow does not run. **No power advantage is claimed.**

---

## 6. Conclusion (answer to the research question)

On SKY130 at 32 bits, in the Tiny Tapeout single-cycle-signoff flow, the **variable-latency telescopic encoder does not give a useful PPA trade-off** against a well-structured fixed-latency tree encoder:

* **Area:** it is the largest of the three (+4.4 % vs tree, +6.2 % vs flat; +23 % / +35 % in core-only area).
* **Delay:** its cycle is limited by the completion detector plus capture control, which is as deep as a whole tree encoder. The tree is 14 % faster (6.14 ns vs 7.11 ns).
* **Average latency:** it is slower than the tree for every workload, including D1, where 100 % of inputs take the fast path. It beats the flat baseline only because synthesis made the flat encoder a 16-level ripple chain, and only when more than about 82–85 % of inputs hit the MSB half. Under that condition, the first two rows of the time-per-operation table in §3.3 already show the tree is faster still.
* **Against a fixed 2-cycle design,** the VL-TPE is never worse, saving p cycles per operation ([THEORY], confirmed by the measured mean latencies). However, at 32 bits nothing forces a 2-cycle design.

**Why:** the telescopic idea pays off only when the fast-path logic, *including the completion detector*, is much shorter than the full function. Here the completion detector (a 16-input OR, 3 levels in sky130) sits in series with the capture decision. Its depth is comparable to the whole 32-bit tree encoder (5 levels), so nothing is gained.

### Optimisations worth trying (not implemented in this submission)

1. **Precompute the completion flag at load time.** Register `msb_nz = |data[31:16]` when byte 2 or 3 is written. That removes the OR tree from the EVAL-cycle path, leaving PE16 → mux. This costs 1 flop and is the change most likely to make r > 1 against the tree.
2. **Do the capture with an AND-OR select** of the two halves, which are mutually exclusive by construction, instead of priority-ordered enables.
3. **Scale up.** At 64 or 128 bits, a 2-level OR detector grows slower than a full encoder, so the telescopic split becomes more attractive. Doing this requires a wider tile or a serial load, and it is future work.
4. **Fix the flat baseline structure** (for example `(* keep *)` boundaries or a different ABC script) if a stronger flat baseline is wanted. This study deliberately used the default flow for every design.
