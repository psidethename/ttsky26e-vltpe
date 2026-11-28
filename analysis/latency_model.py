# SPDX-FileCopyrightText: 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RVCE)
# SPDX-License-Identifier: Apache-2.0
"""VL-TPE latency / break-even analysis (THEORY + Monte-Carlo of the input model).

Usage:
    python analysis/latency_model.py              # tables to stdout
    python analysis/latency_model.py --n 200000   # more Monte-Carlo samples
    python analysis/latency_model.py --t-flat 4.1 --t-vl 3.6
        # plug in MEASURED critical-path delays (ns) from STA to get the
        # measured ratio r and break-even p*

Everything printed here is either a formula or a Monte-Carlo estimate of the
input distributions. No timing value is invented: r is only reported when you
pass measured --t-flat / --t-vl values.
"""

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test"))

from vltpe_model import (DISTRIBUTIONS, P_THEORY, SEEDS, avg_latency,  # noqa: E402
                         break_even_vs_flat, sample)


def monte_carlo(dist, n, seed):
    rng = random.Random(seed)
    slow = sum(1 for _ in range(n) if (sample(dist, rng) >> 16) == 0)
    return slow / n


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=100000, help="Monte-Carlo samples per distribution")
    ap.add_argument("--t-flat", type=float, help="measured flat-PE critical path (ns)")
    ap.add_argument("--t-vl", type=float, help="measured VL-TPE clock-limiting path (ns)")
    args = ap.parse_args()

    print("== Average latency L(p) = 2 - p  [THEORY]")
    print(f"{'p':>6} {'L(p) cycles':>12} {'saving vs fixed-2':>18}")
    for p in (0.0, 0.1, 0.25, 0.5, 0.7, 0.9, 1.0):
        print(f"{p:6.2f} {avg_latency(p):12.3f} {p:18.3f}")
    print("Break-even vs a fixed 2-cycle design at the same clock: p* = 0\n")

    print("== Break-even vs a 1-cycle flat PE, r = T_flat / T_vl: p* = 2 - r  [THEORY]")
    print(f"{'r':>6} {'p*':>8}  meaning")
    for r in (0.8, 1.0, 1.1, 1.2, 1.5, 2.0):
        pstar = break_even_vs_flat(r)
        meaning = ("never wins" if pstar >= 1 else
                   "always wins" if pstar <= 0 else f"wins if p > {pstar:.2f}")
        print(f"{r:6.2f} {pstar:8.2f}  {meaning}")
    print()

    if args.t_flat and args.t_vl:
        r = args.t_flat / args.t_vl
        pstar = break_even_vs_flat(r)
        print(f"== MEASURED (from your STA numbers): T_flat={args.t_flat} ns, "
              f"T_vl={args.t_vl} ns -> r={r:.3f}, p*={pstar:.3f}\n")

    print(f"== Input distributions (Monte-Carlo, n={args.n}, fixed seeds)")
    print(f"{'dist':>11} {'p theory':>10} {'slow theory':>12} {'slow MC':>9} "
          f"{'L theory':>9} {'L MC':>7}")
    for dist in DISTRIBUTIONS:
        p = P_THEORY[dist]
        slow_mc = monte_carlo(dist, args.n, SEEDS[dist])
        print(f"{dist:>11} {p:10.6f} {1 - p:12.6f} {slow_mc:9.5f} "
              f"{avg_latency(p):9.4f} {avg_latency(1 - slow_mc):7.4f}")


if __name__ == "__main__":
    main()
