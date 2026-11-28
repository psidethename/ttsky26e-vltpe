# SPDX-FileCopyrightText: 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RVCE)
# SPDX-License-Identifier: Apache-2.0
"""Self-checking cocotb testbench for the VL-TPE Tiny Tapeout project.

Only the top-level pins are used, so the same tests run on the RTL and on the
gate-level netlist (GATES=yes, run by the gds workflow).

Inputs are driven and outputs are sampled on the falling clock edge, half a
period away from the active (rising) edge, which keeps RTL and GL races out.

The architecture under test is read from `localparam integer ARCH` in
src/project.v, so the ppa-* branches (flat/tree/null) run the same tests with
the matching reference model.
"""

import csv
import itertools
import os
import random
import re

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from vltpe_model import (ARCH_NAMES, DISTRIBUTIONS, P_THEORY, SEEDS,
                         avg_latency, reference, sample)

CLK_NS = 20          # 50 MHz, matches CLOCK_PERIOD in src/config.json
HERE = os.path.dirname(os.path.abspath(__file__))
N_RAND = int(os.environ.get("VLTPE_NRAND", "250"))


def _detect_arch():
    path = os.path.join(HERE, "..", "src", "project.v")
    try:
        with open(path) as f:
            m = re.search(r"localparam\s+integer\s+ARCH\s*=\s*(\d+)\s*;", f.read())
        return int(m.group(1)) if m else 2
    except OSError:
        return 2


ARCH = _detect_arch()


class TB:
    """Pin-level driver / monitor implementing the documented host protocol."""

    def __init__(self, dut):
        self.dut = dut
        self.sel = 0
        self.wr = 0
        self.start = 0

    def drive(self):
        self.dut.uio_in.value = (self.sel & 3) | (self.wr << 2) | (self.start << 3)

    async def fall(self, n=1):
        for _ in range(n):
            await FallingEdge(self.dut.clk)

    def sample(self):
        """Read all outputs and check the invariants that must hold every cycle."""
        uo = int(self.dut.uo_out.value)
        uio = int(self.dut.uio_out.value)
        oe = int(self.dut.uio_oe.value)
        assert oe == 0xF0, f"uio_oe = {oe:#04x}, expected 0xf0"
        assert (uio & 0x0F) == 0, f"uio_out[3:0] = {uio & 0xF:#x}, expected 0"
        s = {
            "idx": uo & 0x1F,
            "valid": (uo >> 5) & 1,
            "done": (uo >> 6) & 1,
            "slow": (uo >> 7) & 1,
            "busy": (uio >> 7) & 1,
        }
        assert (uio >> 4) & 1 == s["done"], "uio_out[4] != done"
        assert (uio >> 5) & 1 == s["valid"], "uio_out[5] != valid"
        assert (uio >> 6) & 1 == s["slow"], "uio_out[6] != slow"
        return s

    async def reset(self, cycles=10):
        self.dut.ena.value = 1
        self.dut.ui_in.value = 0
        self.sel = self.wr = self.start = 0
        self.drive()
        self.dut.rst_n.value = 0
        await ClockCycles(self.dut.clk, cycles)
        await self.fall()
        self.sample()                       # oe / tie-offs valid during reset
        self.dut.rst_n.value = 1
        await self.fall(4)                  # 2-FF reset synchroniser release
        s = self.sample()
        assert s == {"idx": 0, "valid": 0, "done": 0, "slow": 0, "busy": 0}, \
            f"outputs not cleared after reset: {s}"

    async def write_byte(self, sel, val):
        """Data/select set 1 cycle before WR rises, WR high 3, low 4 cycles."""
        await self.fall()
        self.dut.ui_in.value = val & 0xFF
        self.sel = sel
        self.wr = 0
        self.drive()
        await self.fall()
        self.wr = 1
        self.drive()
        await self.fall(3)
        self.wr = 0
        self.drive()
        await self.fall(4)

    async def load(self, value, order=(0, 1, 2, 3)):
        for b in order:
            await self.write_byte(b, (value >> (8 * b)) & 0xFF)

    async def encode(self, max_cycles=16):
        """Raise START for 3 cycles; return (final sample, busy cycles)."""
        await self.fall()
        self.start = 1
        self.drive()
        latency = 0
        seen = False
        result = None
        for n in range(max_cycles):
            await self.fall()
            if n == 2:
                self.start = 0
                self.drive()
            s = self.sample()
            if s["busy"]:
                assert result is None, "busy re-asserted after completion"
                assert s["done"] == 0, "done high while busy"
                latency += 1
                seen = True
            elif seen and result is None:
                result = s
                if n >= 2:
                    break
        assert seen, "busy never asserted after START"
        assert result is not None, "encode did not complete"
        if self.start:
            self.start = 0
            self.drive()
        await self.fall(2)
        return result, latency


def mismatch(v, s, latency):
    """Compare one encode with the reference model; return '' if it matches."""
    e_idx, e_valid, e_slow, e_lat = reference(v, ARCH)
    errs = []
    if s["done"] != 1:
        errs.append("done=0")
    if s["valid"] != e_valid:
        errs.append(f"valid={s['valid']} exp {e_valid}")
    if s["idx"] != e_idx:
        errs.append(f"index={s['idx']} exp {e_idx}")
    if s["slow"] != e_slow:
        errs.append(f"slow={s['slow']} exp {e_slow}")
    if latency != e_lat:
        errs.append(f"latency={latency} exp {e_lat}")
    return f"{v:#010x}: " + ", ".join(errs) if errs else ""


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    tb = TB(dut)
    await tb.reset()
    dut._log.info(f"architecture under test: ARCH={ARCH} ({ARCH_NAMES.get(ARCH, '?')})")
    return tb


async def check(tb, v, order=(0, 1, 2, 3)):
    await tb.load(v, order)
    s, latency = await tb.encode()
    err = mismatch(v, s, latency)
    assert not err, err
    return s, latency


# --------------------------------------------------------------------------
# Directed tests
# --------------------------------------------------------------------------

@cocotb.test()
async def test_reset_and_oe(dut):
    """Reset clears all outputs; uio_oe is 0xF0 during and after reset."""
    tb = await setup(dut)
    for _ in range(8):
        await tb.fall()
        s = tb.sample()
        assert s["busy"] == 0 and s["done"] == 0
    await tb.reset(cycles=3)


@cocotb.test()
async def test_walking_ones(dut):
    """All 32 single-bit positions: index, valid, slow flag and latency."""
    tb = await setup(dut)
    for b in range(32):
        await check(tb, 1 << b)


@cocotb.test()
async def test_corners(dut):
    """All zeros/ones, half masks, boundaries around bit 16."""
    tb = await setup(dut)
    for v in (0x00000000, 0xFFFFFFFF, 0xFFFF0000, 0x0000FFFF,
              0x00010000, 0x0000FFFE, 0x0000FFFF, 0x00018000,
              0x00008000, 0x80000000, 0x80000001, 0x00000001):
        await check(tb, v)


@cocotb.test()
async def test_alternating(dut):
    """Alternating / checkerboard bit patterns."""
    tb = await setup(dut)
    for v in (0xAAAAAAAA, 0x55555555, 0xAAAA0000, 0x55550000,
              0x0000AAAA, 0x00005555, 0xA5A5A5A5, 0x5A5A5A5A,
              0x0F0F0F0F, 0xF0F0F0F0, 0x00F000F0, 0x000F000F):
        await check(tb, v)


@cocotb.test()
async def test_top_bit_random_lower(dut):
    """Every highest-bit position with random lower bits (fixed seed)."""
    tb = await setup(dut)
    rng = random.Random(0x70B17)
    for pos in range(32):
        for _ in range(2):
            lower = rng.getrandbits(pos) if pos else 0
            await check(tb, (1 << pos) | lower)


@cocotb.test()
async def test_byte_orders(dut):
    """Byte-wise loading in all 24 byte orders, plus overwriting a byte."""
    tb = await setup(dut)
    for order in itertools.permutations(range(4)):
        await check(tb, 0x00810000, order)      # fast path, index 23
        await check(tb, 0x00000081, order)      # slow path, index 7
    # overwrite: byte 3 = 0xFF then 0x00 -> result comes from the low bytes
    await tb.load(0x00004000)
    await tb.write_byte(3, 0xFF)
    await tb.write_byte(3, 0x00)
    s, latency = await tb.encode()
    err = mismatch(0x00004000, s, latency)
    assert not err, err


async def _start_with_conflicting_write(tb, offset, cycles=12):
    """Raise START, then WR (byte 3 <- 0xFF) `offset` cycles later.

    Returns (final sample, number of busy cycles)."""
    await tb.fall()
    tb.dut.ui_in.value = 0xFF
    tb.sel = 3
    tb.drive()
    await tb.fall()
    tb.start = 1
    if offset == 0:
        tb.wr = 1
    tb.drive()
    busy_cycles = 0
    s = None
    for n in range(1, cycles + 1):
        await tb.fall()
        if n == offset:
            tb.wr = 1
        if n == 3:
            tb.start = 0
        if n == offset + 3:
            tb.wr = 0
        tb.drive()
        s = tb.sample()
        busy_cycles += s["busy"]
    tb.wr = tb.start = 0
    tb.drive()
    await tb.fall(2)
    return s, busy_cycles


@cocotb.test()
async def test_writes_ignored_while_busy(dut):
    """A WR edge landing in the START-accept cycle or while busy is dropped."""
    tb = await setup(dut)
    cases = [(0x00000100, 0), (0x00000100, 1), (0x00010000, 0), (0x00010000, 1)]
    if ARCH == 2:
        cases.append((0x00000100, 2))           # lands in the SLOW2 cycle
    for v, offset in cases:
        await tb.load(v)
        s, busy_cycles = await _start_with_conflicting_write(tb, offset)
        err = mismatch(v, s, busy_cycles)
        assert not err, f"offset {offset}: {err}"
        # second encode without any write: data must still be v
        s, latency = await tb.encode()
        err = mismatch(v, s, latency)
        assert not err, f"offset {offset}, re-encode: {err}"


@cocotb.test()
async def test_start_ignored_while_busy(dut):
    """A second START edge during the slow path's second cycle is ignored."""
    tb = await setup(dut)
    if ARCH != 2:
        dut._log.info("fixed 1-cycle architecture: a START edge cannot land while busy; skipped")
        return
    v = 0x00000100
    await tb.load(v)
    await tb.fall()
    pattern = [1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]   # START pin, per cycle
    busy_trace = []
    s = None
    for level in pattern:
        tb.start = level
        tb.drive()
        await tb.fall()
        s = tb.sample()
        busy_trace.append(s["busy"])
    tb.start = 0
    tb.drive()
    runs = "".join(str(b) for b in busy_trace).strip("0").split("0")
    assert sum(busy_trace) == 2 and len([r for r in runs if r]) == 1, \
        f"expected exactly one 2-cycle busy window, got trace {busy_trace}"
    err = mismatch(v, s, 2)
    assert not err, err


@cocotb.test()
async def test_reset_mid_operation(dut):
    """rst_n asserted while busy clears state, outputs and the data register."""
    tb = await setup(dut)
    await check(tb, 0xFFFFFFFF)                 # leave non-zero results behind
    await tb.load(0x00000100)
    await tb.fall()
    tb.start = 1
    tb.drive()
    await tb.fall()                             # F1
    tb.dut.rst_n.value = 0
    await tb.fall(2)                            # F3: accepted before reset lands
    s = tb.sample()
    assert s["busy"] == 1, f"expected busy at F3, got {s}"
    for _ in range(4):
        await tb.fall()
        s = tb.sample()
        assert s == {"idx": 0, "valid": 0, "done": 0, "slow": 0, "busy": 0}, \
            f"outputs not cleared by reset: {s}"
    tb.start = 0
    tb.drive()
    await tb.fall(3)
    tb.dut.rst_n.value = 1
    await tb.fall(4)
    s, latency = await tb.encode()              # data register must be 0 now
    err = mismatch(0, s, latency)
    assert not err, f"after reset: {err}"


@cocotb.test()
async def test_strobes_high_across_reset(dut):
    """WR/START already high when reset is released must not act as edges."""
    tb = await setup(dut)
    tb.dut.rst_n.value = 0
    tb.dut.ui_in.value = 0xFF
    tb.sel = 3
    tb.wr = 1
    tb.start = 1
    tb.drive()
    await ClockCycles(dut.clk, 8)
    await tb.fall()
    tb.dut.rst_n.value = 1
    for _ in range(10):
        await tb.fall()
        s = tb.sample()
        assert s["busy"] == 0 and s["done"] == 0, f"spurious START after reset: {s}"
    tb.wr = tb.start = 0
    tb.drive()
    await tb.fall(3)
    s, latency = await tb.encode()
    err = mismatch(0, s, latency)
    assert not err, f"spurious write after reset: {err}"


# --------------------------------------------------------------------------
# Randomized tests: four input distributions, fixed seeds
# --------------------------------------------------------------------------

@cocotb.test()
async def test_random_distributions(dut):
    """Random vectors from D1-D4 vs the Python model; reports slow fraction."""
    tb = await setup(dut)
    os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
    rows = []
    failures = []
    for dist in DISTRIBUTIONS:
        rng = random.Random(SEEDS[dist])
        n_pass = n_fail = n_slow = lat_sum = 0
        for _ in range(N_RAND):
            v = sample(dist, rng)
            await tb.load(v)
            s, latency = await tb.encode()
            err = mismatch(v, s, latency)
            if err:
                n_fail += 1
                failures.append(f"[{dist}] {err}")
            else:
                n_pass += 1
            n_slow += s["slow"]
            lat_sum += latency
        p = P_THEORY[dist]
        row = {
            "arch": ARCH_NAMES.get(ARCH, str(ARCH)),
            "distribution": dist,
            "seed": hex(SEEDS[dist]),
            "n": N_RAND,
            "pass": n_pass,
            "fail": n_fail,
            "slow_fraction_measured": round(n_slow / N_RAND, 4),
            "mean_latency_measured": round(lat_sum / N_RAND, 4),
            "p_theory": round(p, 6),
            "slow_fraction_theory": round(1 - p, 6) if ARCH == 2 else 0.0,
            "mean_latency_theory": round(avg_latency(p), 6) if ARCH == 2 else 1.0,
        }
        rows.append(row)
        dut._log.info(
            f"{dist:11s} n={N_RAND} pass={n_pass} fail={n_fail} "
            f"slow={row['slow_fraction_measured']:.4f} (theory {row['slow_fraction_theory']:.4f}) "
            f"mean latency={row['mean_latency_measured']:.4f} cycles "
            f"(theory {row['mean_latency_theory']:.4f})")
    with open(os.path.join(HERE, "output", "latency_results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    for msg in failures[:20]:
        dut._log.error(msg)
    assert not failures, f"{len(failures)} random vectors mismatched"
