![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# VL-TPE: Variable-Latency Telescopic Priority Encoder (Tiny Tapeout TTSKY26e)

A 32-bit **variable-latency telescopic priority encoder** in one 1x1 Tiny
Tapeout tile on the SkyWater SKY130A process. The design is based on our paper
*"Physical Implementation and Comparative Analysis of Variable-Latency
Telescopic Priority Encoder"* (RV College of Engineering).

- Top module: `tt_um_psidethename_vltpe`
- Datasheet / pin usage: [docs/info.md](docs/info.md)
- Architecture, latency model and design decisions: [docs/architecture.md](docs/architecture.md)

## What it does

`INDEX[4:0]` is the position of the highest set bit of a 32-bit input (bit 31
has the highest priority). `VALID` reports a non-zero input. The input is split
into two 16-bit halves:

| Case | Path | Latency | `SLOW` |
|---|---|---|---|
| `IN[31:16] != 0` | MSB sub-encoder (fast) | 1 clock | 0 |
| `IN[31:16] == 0`, `IN != 0` | LSB sub-encoder (slow) | 2 clocks | 1 |
| `IN == 0` | slow, `VALID = 0`, `INDEX = 0` | 2 clocks | 1 |

An OR-tree **completion detector** over the MSB half chooses the path. A
one-hot FSM sequences the encode. All outputs are registered.

## Research question

> Can a variable-latency telescopic priority encoder give a useful area, delay
> or average-latency trade-off compared with a fixed-latency flat encoder and
> a fixed-latency hierarchical (tree) encoder?

The study is set up to **test** this claim, not to assume it:

* Average latency is `L(p) = 2 - p` cycles, where `p = P(IN[31:16] != 0)`.
* Against a fixed 2-cycle design, VL-TPE wins for every `p > 0`.
* Against a 1-cycle flat encoder, VL-TPE wins only if `p > 2 - T_flat/T_vl`.
  The Tiny Tapeout flow signs off every path in a single cycle, so we expect
  `T_vl ≈ T_flat`. That would mean no win, and the measurements will confirm
  or refute it.
* Uniformly random 32-bit inputs almost never take the slow path
  (`1 - p = 2^-16`), so the study also uses bit-position-uniform,
  MSB-biased and LSB-biased workloads.

All three architectures are built in the **same** LibreLane flow, with the
same constraints and the same pin wrapper. They live on branches that differ
by one line (`localparam integer ARCH` in `src/project.v`):

| Branch | ARCH | Design |
|---|---|---|
| `main` | 2 | **VL-TPE (submitted)** |
| `ppa-flat` | 0 | flat 32-bit PE |
| `ppa-tree` | 1 | tree PE (4 x 8-bit leaves + group selector) |
| `ppa-null` | 3 | wrapper reference (valid only), used to subtract the wrapper area |

**Measured results:** [docs/ppa_results.md](docs/ppa_results.md). Every
number in that file comes from a completed workflow run.

* **Functional:** 11/11 cocotb tests pass on RTL and on the routed gate-level
  netlist. The plain-Verilog self-check passes 1041/1041.
* **Physical:** all builds route with 0 DRC, 0 LVS, 0 antenna and 0
  congestion overflow. VL-TPE uses 20.6 % of the tile.
* **Answer to the research question:** at 32 bits in this flow, the VL-TPE is
  the largest design. Its cycle is limited by the completion detector, and a
  tree encoder beats it on area, delay and average latency. It only beats the
  ripple-chain flat baseline when more than about 85 % of inputs take the
  fast path.

## Repository layout

```
src/project.v         Tiny Tapeout top level: GPIO protocol, synchronisers, data register
src/vltpe_core.v      architecture select + registered results
src/vltpe_fsm.v       control FSM (IDLE / EVAL / SLOW2, one-hot)
src/pe_leaf.v         W-bit sub-encoder (16-bit halves, 8-bit leaves)
src/completion_det.v  two-level OR-tree completion detector
src/pe_flat.v         architecture A: flat PE
src/pe_tree.v         architecture B: tree PE
src/config.json       Tiny Tapeout default LibreLane config (unchanged)
test/test.py          cocotb testbench (directed + randomized, pins only, RTL + GL)
test/vltpe_model.py   Python reference model + input distributions
test/tb_selfcheck.v   plain-Verilog self-checking testbench
analysis/latency_model.py  latency / break-even analysis
analysis/extract_ppa.py    PPA table from downloaded gds artifacts
```

## Running the tests

```sh
cd test
pip install -r requirements.txt     # cocotb 2.1.0, pytest
make -B                             # RTL simulation (Icarus Verilog)
# gate-level: copy the netlist from the gds run to test/gate_level_netlist.v
make -B GATES=yes
# plain Verilog only:
iverilog -g2012 -DTB_ARCH=2 -o selfcheck.vvp ../src/*.v tb_selfcheck.v && vvp -n selfcheck.vvp
python ../analysis/latency_model.py
```

The randomized test writes `test/output/latency_results.csv`, with the
measured slow-path fraction and mean latency for each input distribution.
GitHub Actions uploads it as part of the `test-results` artifact.

## Authors

Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N, RV College of Engineering

## Acknowledgements

We gratefully acknowledge the Center of Excellence (CoE) in Integrated Circuits
and Systems (ICAS) and the Department of Electronics and Communication
Engineering (ECE), RVCE, for providing the necessary resources and guidance.
Special thanks to Dr. H V Ravish Aradhya (HoD - ECE), Dr. K R Usha Rani
(Associate Dean - PG), Dr. K. S. Geetha (Vice Principal) and Dr. K. N.
Subramanya (Principal) for their constant encouragement and support.

## About Tiny Tapeout

[Tiny Tapeout](https://tinytapeout.com) is an educational project that makes it
easier and cheaper than ever to get digital and analog designs manufactured on
a real chip. This repository is built from the official
[ttsky-verilog-template](https://github.com/TinyTapeout/ttsky-verilog-template).
GitHub Actions build the ASIC files with LibreLane. Enable GitHub Pages
(Settings > Pages > Source: GitHub Actions) to get the results page.
