# VL-TPE: Stage 1 Architecture

32-bit Variable-Latency Telescopic Priority Encoder for one Tiny Tapeout TTSKY26e 1x1 tile.

Authors: Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RV College of Engineering)

Status labels used in this document:

| Label | Meaning |
|---|---|
| **[VERIFIED]** | Read from an official Tiny Tapeout source on 2026-11-28 |
| **[THEORY]** | Analytical estimate. Not measured. |
| **[RTL-SIM]**, **[SYNTH]**, **[ROUTED]** | Filled in later, only from actual tool output |

No area, timing or power numbers appear in this document. Every number here is either a Tiny Tapeout fact or a formula.

---

## 0. Tiny Tapeout TTSKY26e constraints

| Item | Value | Source |
|---|---|---|
| Shuttle | TTSKY26e, on ChipFoundry shuttle **CI-2612** (shared with TTSKY26d) | [VERIFIED] tinytapeout.com/runs |
| Submission deadline | **2026-11-30** | [VERIFIED] tinytapeout.com/runs |
| PDK | `sky130A` (`pdk: sky130A` in gds.yaml) | [VERIFIED] template `.github/workflows/gds.yaml` |
| Template | `TinyTapeout/ttsky-verilog-template` (main) | [VERIFIED] |
| Action tag | Template `main` still pins `tt-gds-action@ttsky26d`. A `ttsky26e` tag exists (2026-11-24), and GitHub reports that ttsky26d and ttsky26e "are identical". We will pin `@ttsky26e`. | [VERIFIED] tt-gds-action tags + compare |
| Workflows | `gds` (jobs: gds, precheck, gl_test, viewer), `docs`, `test`, plus `fpga` in the template | [VERIFIED] |
| Flow | LibreLane (devcontainer pins LibreLane 3.0.14) | [VERIFIED] template commits |
| Tile size | "A single tile is about 167x108 uM". Valid sizes: 1x1, 1x2, 2x2, 3x2, 4x2, 6x2, 8x2. We use **1x1**. | [VERIFIED] template info.yaml comment |
| Usable std-cell area | Not documented as a number. The real figure (core area, utilisation) comes from the first gds run. | Unknown → measure |
| Top module | Must start with `tt_um_` and should include the GitHub username to be unique | [VERIFIED] template info.yaml |
| Ports | `ui_in[7:0]` in, `uo_out[7:0]` out, `uio_in/uio_out/uio_oe[7:0]` (oe: 1 = output), `ena`, `clk`, `rst_n` | [VERIFIED] template project.v |
| `ena` | "always 1 when the design is powered, so you can ignore it" | [VERIFIED] template project.v |
| All outputs | "must be assigned. If not used, assign to 0." | [VERIFIED] |
| info.yaml | `title, author, discord, description, language, clock_hz, tiles, top_module, source_files, pinout(ui/uo/uio 0..7), yaml_version: 6` ("Do not change!") | [VERIFIED] |
| Source files | Listed in `info.yaml: source_files` **and** in `test/Makefile: PROJECT_SOURCES` | [VERIFIED] |
| Timing | `src/config.json`: `CLOCK_PERIOD: 20` (ns, 50 MHz), `CLOCK_PORT: clk`, `PL_TARGET_DENSITY_PCT: 60`. Everything below the "DO NOT CHANGE" line stays untouched. No multicycle SDC hook is provided. | [VERIFIED] template src/config.json |
| Pads | SKY130 pads rated at about 33 MHz output toggle and 66 MHz input. 4 mA drive. Inputs are not 5 V tolerant. | [VERIFIED] tinytapeout.com/specs/gpio |
| Tests | cocotb 2.1.0 + Icarus. The test job fails on failing tests through `cocotb_tools.check_results`. | [VERIFIED] template commits + test.yaml |
| GL test | The gds workflow re-runs **the same cocotb test** on the gate-level netlist (`GATES=yes`, `UNIT_DELAY=#1`). Tests must therefore use **pins only** and never probe internal signals. | [VERIFIED] template test/Makefile + gds.yaml |

Files missing from your current zip, which we take from the template unchanged except for the action tags: `.github/workflows/*`, `src/config.json`, `test/requirements.txt`, `test/README.md`, `.devcontainer/`, `.gitignore`, `LICENSE`.

---

## 1. The three architectures

All three share the **same Tiny Tapeout wrapper**: the byte loader, the 32-bit data register, the synchronisers, the output registers and the same pins. Only the encoder core changes, so the PPA comparison isolates the encoder.

Reference function, used by all three and by the Python model:

```
VALID = (IN != 0)
INDEX = VALID ? floor(log2(IN)) : 5'd0        // all-zero input -> INDEX = 0 (defined)
SLOW  = (IN[31:16] == 0)                       // VL-TPE only; 0 for A and B
```

### A. Flat PE (baseline, fixed 1 cycle)

A single 32-input priority function: a bounded `for` loop or `casez` from bit 0 to bit 31, with the last match winning. It feeds `idx_r` directly. Logically it is a 32-level priority chain, but Yosys/ABC restructures it into a balanced network. **The "flat" RTL does not guarantee a flat netlist.** This matters for the conclusions (see §6).

### B. Hierarchical tree PE (fixed 1 cycle)

```
IN[31:24] -> PE8 -> (v3, i3[2:0]) -+
IN[23:16] -> PE8 -> (v2, i2[2:0]) -+-> PE4 over {v3,v2,v1,v0} -> g[1:0]
IN[15: 8] -> PE8 -> (v1, i1[2:0]) -+   INDEX = {g, mux4(g; i3,i2,i1,i0)}
IN[ 7: 0] -> PE8 -> (v0, i0[2:0]) -+   VALID = v3|v2|v1|v0
```

The module is parameterised on the leaf width (`LEAF = 8` by default). Leaf encoders run in parallel, and a second-level selector picks the highest valid group. The path is one cycle, all combinational.

### C. VL-TPE (telescopic, 1 or 2 cycles)

```
              +--------------------+
IN[31:16] --->| PE16 (MSB half)    |--- msb_idx[3:0] ----+
         |    +--------------------+                     |
         +--->| Completion detector|--- fast ----+       v
              | OR tree (16 -> 1)  |             |   +-------+     +--------+
              +--------------------+             +-->|  FSM  |---->| out    |
              +--------------------+                 | + 5b  |     | regs   |--> pins
IN[15: 0] --->| PE16 (LSB half)    |--- lsb_idx[3:0] -->| mux   |     |        |
              +--------------------+--- lsb_any ------>+-------+     +--------+
```

* **Completion detector:** `fast = |IN[31:16]`, built as `(|IN[31:24]) | (|IN[23:16])`, which matches the paper's two-level OR tree.
* **Fast path (`fast = 1`):** the result is `{1'b1, msb_idx}`, registered at the end of cycle 1. `SLOW = 0`.
* **Slow path (`fast = 0`):** the result is `{1'b0, lsb_idx}`, registered at the end of cycle 2. `SLOW = 1`. `VALID = lsb_any`. All-zero input ends here with `VALID = 0` and `INDEX = 0`.
* The **data register is frozen while busy**, so the LSB path really has 2 cycles of settling time.

Separate modules (Stage 2):

| File | Module | Role |
|---|---|---|
| `src/pe_leaf.v` | `pe_leaf #(W)` | W-bit highest-set-bit encoder + any flag (used as PE16 and PE8) |
| `src/completion_det.v` | `completion_det #(W)` | two-level OR tree |
| `src/pe_flat.v` | `pe_flat` | arch A |
| `src/pe_tree.v` | `pe_tree #(LEAF)` | arch B |
| `src/vltpe_fsm.v` | `vltpe_fsm` | control FSM (one-hot), latency 1 or 2 |
| `src/vltpe_core.v` | `vltpe_core #(ARCH)` | picks A, B or C behind one common interface |
| `src/project.v` | `tt_um_psidethename_vltpe` | GPIO protocol, synchronisers, data register; `localparam integer ARCH = 2` (0 = flat, 1 = tree, 2 = VL-TPE, 3 = NULL) |

---

## 2. Latency model and break-even analysis [THEORY]

Let *p* = P(IN[31:16] ≠ 0).

**Average cycles:** L(p) = p·1 + (1 − p)·2 = **2 − p** cycles.

### 2.1 VL-TPE vs a fixed 2-cycle design (same clock)

L_VL = 2 − p ≤ 2 = L_fixed2, so the **break-even is p\* = 0**: VL-TPE is never slower and saves *p* cycles per operation. This is the only comparison the paper's framing guarantees. It is also the weakest one, because a fixed 2-cycle 32-bit PE is not a natural competitor at 50 MHz.

### 2.2 VL-TPE vs the flat 1-cycle design (each at its own Fmax)

Time per operation: t_VL = (2 − p)·T_VL and t_flat = T_flat. Let r = T_flat / T_VL. VL-TPE wins when

  **p > p\* = 2 − r**

| r = T_flat / T_VL | p\* | Meaning |
|---|---|---|
| ≤ 1.0 | ≥ 1 | VL-TPE never wins |
| 1.2 | 0.8 | Needs a strongly MSB-biased workload |
| 1.5 | 0.5 | Wins on half of position-uniform traffic |
| 2.0 | 0 | Always wins |

**The key point for this flow:** VL-TPE can only reach r > 1 if its clock is set by the *fast* path, which needs a multicycle constraint on the LSB path. The Tiny Tapeout flow times **every** reg-to-reg path in one 20 ns cycle (§4). STA therefore sizes T_VL by the slower of the two halves, which is about the cost of a 16-bit encoder plus a 2:1 mux, close to the tree PE. Expect **r ≈ 1 or slightly below** once the FSM and mux overhead is counted, which means p\* ≥ 1: in signoff Fmax terms, **VL-TPE is not expected to beat the flat PE**. This is a hypothesis for the measurements in Stage 5 to confirm or refute.

### 2.3 At a fixed board clock (50 MHz, the actual chip)

Flat and tree take 1 cycle and VL-TPE takes 2 − p cycles, so VL-TPE is equal or worse in cycles. At the pins the difference is even smaller. A full transaction (4 byte writes with 2-FF synchronisers, then START) takes tens of cycles, so the 1-cycle saving is a few percent of a transaction. We report this honestly instead of claiming a speed-up.

### 2.4 Input distributions

| ID | Distribution | p | L(p) [THEORY] | Expected slow fraction |
|---|---|---|---|---|
| D1 | Uniform 32-bit values | 1 − 2⁻¹⁶ ≈ 0.999985 | ≈ 1.000015 | ≈ 0.0015 % (expect 0 hits in 10³ samples) |
| D2 | Uniform highest-bit position (0..31), random lower bits | 0.5 | 1.5 | 50 % |
| D3 | MSB-biased, interrupt-like: 70 % MSB-half set / 27 % LSB-only / 3 % zero | 0.70 | 1.30 | 30 % |
| D4 | LSB-biased: 10 % MSB / 85 % LSB-only / 5 % zero | 0.10 | 1.90 | 90 % |

D1 is included on purpose. It shows that "uniform random" input is a misleading benchmark for a telescopic unit, because almost every vector takes the fast path. The testbench will **measure** the slow fraction and the mean cycles of D1–D4 at the pins (with fixed seeds) and compare them with this table.

---

## 3. Control FSM and timing

States (one-hot, 3 flops): `IDLE`, `EVAL` (cycle 1), `SLOW2` (cycle 2).

```
            start_pulse
   IDLE ---------------------> EVAL
    ^  ^                        |  fast=1 : capture MSB result, done<=1
    |  +------------------------+
    |                           |  fast=0
    |   capture LSB result      v
    +------------------------ SLOW2
```

| Edge | IDLE→EVAL (accept) | EVAL→IDLE (fast) | EVAL→SLOW2 | SLOW2→IDLE |
|---|---|---|---|---|
| busy_r | 1 | 0 | 1 | 0 |
| done_r | 0 | 1 | 0 | 1 |
| idx/valid/slow | hold | {1,msb_idx}/1/0 | hold | {0,lsb_idx}/lsb_any/1 |

**Latency definition** (checked by the testbench): the number of clock edges from the edge that accepts START to the edge that sets `done`. This is exactly 1 for fast and exactly 2 for slow. At the pins it equals the number of cycles that `busy` is high.

**Hazard safety of the completion detector.** `fast` is a combinational OR of the **registered** data, and that data cannot change outside IDLE. `fast` is sampled only at the EVAL→next edge, more than one full cycle after the data last changed. Any OR-tree glitch has settled long before the edge (STA checks this), and `fast` never reaches a pin. In a synchronous design, "hazard-safe" means exactly this. The asynchronous-handshake meaning of completion detection does not apply here.

**Glitch-free pins.** Every pin-visible output is a flop output: `idx_r, valid_r, done_r, slow_r, busy_r`. `uio_oe` is a constant.

---

## 4. Multicycle paths vs Tiny Tapeout single-cycle signoff

* The paper used a multicycle SDC for the LSB path. **The Tiny Tapeout flow does not:** `config.json` sets one 20 ns clock and the flow generates the SDC. We will not hand-edit the protected part of `config.json` for the submission.
* As a result, STA checks `data[15:0] → PE16(LSB) → idx_r` against **one** cycle, even though the RTL gives it two. This is **pessimistic, so signoff is safe**. The design is guaranteed correct at any frequency STA approves, and the slow path simply has a spare cycle of margin.
* The multicycle claim is still *true*, even though signoff does not use it: `data[15:0]` only affects `idx_r/valid_r` through the SLOW2 capture. The EVAL capture uses only `data[31:16]`, and the data register cannot change between accept and SLOW2. A `set_multicycle_path -setup 2` from `data_reg[15:0]` to `{idx_r, valid_r}` (with `-hold 1`) would be legal.
* **Optional research experiment (not submitted):** an `exp-mcp` branch adds that SDC through LibreLane's SDC variables. It measures how much Fmax the telescopic idea gains in theory. The result would be reported as "flow-modified, not signoff for TTSKY26e".
* **Fmax reporting:** Fmax = 1 / (T − WNS_setup) at the worst corner the flow reports. We also pull the **fast-path** and **slow-path** delays separately from the STA path reports, so r in §2.2 is measured rather than assumed.
* The paper's Fmax numbers are **not reused** anywhere.

---

## 5. GPIO protocol

Your current protocol is kept, with the fixes below.

| Pin | Dir | Function |
|---|---|---|
| `ui[7:0]` | in | data byte |
| `uio[1:0]` | in | byte select (0 = bits 7:0 … 3 = bits 31:24) |
| `uio[2]` | in | WR. A rising edge writes `ui` into the selected byte (ignored while busy) |
| `uio[3]` | in | START. A rising edge launches an encode (ignored while busy) |
| `uo[4:0]` | out | INDEX |
| `uo[5]` / `uo[6]` / `uo[7]` | out | VALID / DONE / SLOW |
| `uio[4]` / `uio[5]` / `uio[6]` / `uio[7]` | out | DONE / VALID / SLOW / BUSY |
| `uio_oe` | — | constant `8'b1111_0000` in every state, including during reset. `uio[3:0]` are never driven. |

Host timing (in clk cycles):

* `ui` and `uio[1:0]` stable from ≥ 1 cycle **before** WR rises until ≥ 4 cycles **after** WR rises. They are sampled directly when the synchronised edge arrives, 2–3 cycles after the pin edge.
* WR and START each high for ≥ 2 cycles and low for ≥ 2 cycles.
* WR and START rising edges at least 4 cycles apart. If both edges are detected in the same cycle, START wins and the write is dropped. This is documented and tested.
* Keep WR and START low while releasing reset.
* Results (`idx/valid/slow`) hold until the next accepted START. Use them only while `done = 1`.

### Problems found in the current `project.v`, and the fixes

| # | Issue | Fix |
|---|---|---|
| 1 | **`busy = (state != S_IDLE)` is combinational on a binary 2-bit state.** The EVAL→SLOW2 transition (01→10) can glitch `busy` low at the pin. This violates "registered outputs must not glitch". | One-hot state and a dedicated `busy_r` flop |
| 2 | If WR or START is high when reset is released, the edge detector sees a false rising edge, causing a spurious write or encode. | Reset the edge-detect flops to the *current* synchronised level. Gating for the first cycles after reset is the alternative. |
| 3 | `rst_n` is used directly as a synchronous reset. If the host releases it asynchronously, flops can leave reset on different cycles. | 2-flop reset synchroniser (2 extra flops) |
| 4 | When START and WR collide, the write is silently dropped. | Keep the behaviour, but document and test it |
| 5 | The header credits "Dr. Kariyappa B S", which does not match the required author list. | Use the info.yaml author line |
| 6 | The top name `tt_um_vl_tpe` does not include a username, which the template asks for. | Rename (see the decisions in §8) |
| 7 | `ena` is ignored. | Keep, as the template allows. Documented. |
| 8 | The test reads outputs at the clock edge without `ReadOnly`, which is fragile in GL simulation. | Sample after `ReadOnly()` / on the falling edge |

---

## 6. Expected area and timing trade-offs [THEORY, qualitative only]

* **Wrapper dominates.** Every build has about 32 data flops, 3 sync + edge flops per strobe, 2 reset-sync flops and about 8–10 output/state flops. The encoders are a small share, so expect a **small** difference in total tile area between the three architectures. To isolate the core, we add a fourth build, `ARCH=3` (**NULL core**: no encoder, outputs tied to constants), and report the *core area* as area(X) − area(NULL).
* **Flat vs tree.** After ABC, both may converge to similar netlists. Any difference that appears is evidence about synthesis and does not prove the RTL style matters. We report it honestly either way.
* **VL-TPE vs tree.** VL-TPE is essentially a 2×16 tree, plus one or two extra flops (SLOW2, busy), the 5-bit capture mux enables and the OR tree. The OR tree overlaps with the group-valid logic a tree needs anyway. Expectation: VL-TPE is **slightly larger** than the tree, with a critical path about one 16-bit encoder plus a mux, close to the tree under single-cycle STA.
* **Where VL-TPE can win:** only under a multicycle constraint (§4) with an MSB-biased workload (D3). Even then, the 32-bit case leaves little room, roughly one gate level out of several. The telescopic idea scales better at 64 or 128 bits. That is a reasonable "future work" statement, but it will not be presented as a result.
* **Fit:** a 1×1 tile is expected to hold this design comfortably. We will **not** claim it fits until the gds run reports utilisation and routing.

---

## 7. How the three architectures are built and compared ("same flow")

Tiny Tapeout builds one top module per repo. The comparison therefore uses **branches that differ by one line** (`localparam integer ARCH` in `src/project.v`):

| Branch | `ARCH` | Purpose |
|---|---|---|
| `main` | 2 (VL-TPE) | **the submission** |
| `ppa-flat` | 0 | arch A |
| `ppa-tree` | 1 | arch B |
| `ppa-null` | 3 | wrapper-only reference |
| `exp-mcp` (optional) | 2 + multicycle SDC | research only, never submitted |

Each branch push runs the identical `gds` workflow (same LibreLane, same `config.json`, same 20 ns clock). From each run's artifact we extract: synthesized std-cell area, cell count, worst setup slack → Fmax per corner, critical path, core/die area and utilisation, global-routing overflow (congestion), and the flow's power report, labelled **vectorless/default-activity**. Workload-accurate power is not available in this flow, and we will not report it as if it were. The `viewer`/Pages job may fail on non-default branches. That does not affect the gds artifact.

---

## 8. Decisions (approved 2026-11-28)

1. **Top module name:** `tt_um_psidethename_vltpe`. It follows the template's username rule and stays unchanged after the import to RVCE-ECE.
2. **Comparison method:** one branch per architecture plus the NULL core (§7). The silicon carries only the VL-TPE.
3. **Protocol fixes 1–8 in §5:** all implemented in `src/project.v` and `src/vltpe_fsm.v`.
4. **Tooling:** Git for Windows and the GitHub CLI were installed with winget. The repo is built from the official template zip (`ttsky-verilog-template@main`), with the action tags changed to `@ttsky26e`.

NULL core definition (ARCH = 3): it computes `VALID = |data` only, with `INDEX = 0` and a fixed 1 cycle. This keeps the 32 data flops alive, which they would not be if nothing read them. The "core area" of X is therefore area(X) − area(NULL): the index logic plus the control beyond a 32-input OR.

## 9. Schedule (deadline 2026-11-30, target finish 2026-11-29)

| When | Stage |
|---|---|
| 11-28 | Stage 1 approval → Stage 2 RTL + Stage 3 tests together → push → `test` green |
| 11-28/29 | Stage 4 info.yaml/docs → `gds` + `docs` green on `main`; push `ppa-*` branches |
| 11-29 | Stage 5 PPA tables from real runs → import to RVCE-ECE → enable Pages → re-run → submit revision |
