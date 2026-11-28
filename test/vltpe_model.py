# SPDX-FileCopyrightText: 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RVCE)
# SPDX-License-Identifier: Apache-2.0
"""Bit-accurate Python reference model of the VL-TPE study + input distributions.

Shared by the cocotb testbench (test.py) and the analysis script
(analysis/latency_model.py), so both use exactly the same definitions.
"""

MASK32 = 0xFFFFFFFF

ARCH_NAMES = {0: "flat", 1: "tree", 2: "vltpe", 3: "null"}


def reference(v, arch=2):
    """Return (index, valid, slow, latency_cycles) for a 32-bit input.

    index = floor(log2(v)) for v != 0, and 0 for v == 0 (defined).
    VL-TPE (arch 2): slow = (v[31:16] == 0), latency = 2 if slow else 1.
    Flat / tree / null (arch 0, 1, 3): fixed 1 cycle, slow = 0.
    Null (arch 3) computes only valid; index is always 0.
    """
    v &= MASK32
    valid = int(v != 0)
    index = v.bit_length() - 1 if v else 0
    if arch == 3:
        index = 0
    if arch == 2:
        slow = int((v >> 16) == 0)
        latency = 2 if slow else 1
    else:
        slow = 0
        latency = 1
    return index, valid, slow, latency


def with_top_bit(rng, pos):
    """Value whose highest set bit is `pos`, with uniformly random lower bits."""
    lower = rng.getrandbits(pos) if pos > 0 else 0
    return (1 << pos) | lower


# name -> probability p that the MSB half [31:16] is non-zero (theory)
P_THEORY = {
    "uniform": 1.0 - 2.0 ** -16,   # D1: uniform 32-bit values
    "position": 0.5,               # D2: uniform highest-bit position 0..31
    "msb_biased": 0.70,            # D3: interrupt-like, 70/27/3
    "lsb_biased": 0.10,            # D4: 10/85/5
}

DISTRIBUTIONS = tuple(P_THEORY.keys())


def sample(dist, rng):
    """Draw one 32-bit input from distribution `dist` using random.Random `rng`."""
    if dist == "uniform":
        return rng.getrandbits(32)
    if dist == "position":
        return with_top_bit(rng, rng.randrange(32))
    if dist == "msb_biased":
        p_msb, p_lsb = 0.70, 0.27      # remaining 0.03 -> all-zero
    elif dist == "lsb_biased":
        p_msb, p_lsb = 0.10, 0.85      # remaining 0.05 -> all-zero
    else:
        raise ValueError(f"unknown distribution {dist!r}")
    r = rng.random()
    if r < p_msb:
        return with_top_bit(rng, rng.randrange(16, 32))
    if r < p_msb + p_lsb:
        return with_top_bit(rng, rng.randrange(0, 16))
    return 0


def avg_latency(p):
    """Average VL-TPE latency in cycles for P(MSB half non-zero) = p."""
    return 2.0 - p


def break_even_vs_flat(r):
    """p* above which VL-TPE beats a 1-cycle flat PE, with r = T_flat / T_vl.

    VL-TPE time = (2 - p) * T_vl, flat time = T_flat  ->  p > 2 - r.
    Values >= 1 mean VL-TPE never wins; <= 0 means it always wins.
    """
    return 2.0 - r


# Fixed seeds used by the randomized tests (one per distribution).
SEEDS = {"uniform": 0x5EED0001, "position": 0x5EED0002,
         "msb_biased": 0x5EED0003, "lsb_biased": 0x5EED0004}
