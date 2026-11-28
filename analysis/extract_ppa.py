# SPDX-FileCopyrightText: 2026 Prem M, Pratham M Rao, Riithun S, Prasad G, Shylashree N (RVCE)
# SPDX-License-Identifier: Apache-2.0
"""Pull PPA numbers out of downloaded Tiny Tapeout `gds` workflow artifacts.

1. For each branch (main, ppa-flat, ppa-tree, ppa-null) open the gds run on
   GitHub -> Artifacts -> download "tt_submission" (or the full run artifact)
   and unzip it into a folder, e.g. ppa/vltpe, ppa/flat, ppa/tree, ppa/null.
2. python analysis/extract_ppa.py ppa/vltpe ppa/flat ppa/tree ppa/null

The script searches each folder for LibreLane metrics files (metrics.json /
metrics.csv) and prints the matching keys side by side. Key names differ
between LibreLane versions, so it matches by substring and prints the exact
key it used. It never fills in a value that is not in the files.
"""

import csv
import json
import os
import sys

# label -> substrings that identify the metric key (first match wins)
WANTED = [
    ("std-cell area (um^2)", ["design__instance__area__stdcell", "design__instance__area"]),
    ("cell count", ["design__instance__count__stdcell", "design__instance__count"]),
    ("core area (um^2)", ["design__core__area"]),
    ("die area (um^2)", ["design__die__area"]),
    ("utilization", ["design__instance__utilization__stdcell", "design__instance__utilization"]),
    ("setup WNS worst corner (ns)", ["timing__setup__ws"]),
    ("hold WNS worst corner (ns)", ["timing__hold__ws"]),
    ("setup TNS (ns)", ["timing__setup__tns"]),
    ("GRT overflow / congestion", ["global_route__overflow", "route__overflow"]),
    ("routed wirelength (um)", ["route__wirelength"]),
    ("route DRC errors", ["route__drc_errors"]),
    ("power total (W, vectorless)", ["power__total"]),
    ("max-slew violations", ["design__max_slew_violation__count"]),
    ("LVS errors", ["design__lvs_error__count"]),
    ("magic DRC errors", ["magic__drc_error__count"]),
]


def find_metrics(folder):
    for root, _dirs, files in os.walk(folder):
        for name in ("metrics.json", "metrics.csv"):
            if name in files:
                return os.path.join(root, name)
    return None


def load_metrics(path):
    if path.endswith(".json"):
        with open(path) as f:
            return json.load(f)
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if len(rows) >= 2 and len(rows[0]) == len(rows[1]):      # header row + value row
        return dict(zip(rows[0], rows[1]))
    return {r[0]: r[1] for r in rows if len(r) >= 2}         # key,value rows


def pick(metrics, subs):
    for sub in subs:
        exact = [k for k in metrics if k == sub]
        if exact:
            return exact[0], metrics[exact[0]]
    for sub in subs:
        keys = sorted(k for k in metrics if sub in k and "__corner" not in k)
        if keys:
            return keys[0], metrics[keys[0]]
    return None, None


def main(folders):
    if not folders:
        print(__doc__)
        return 1
    data = {}
    for folder in folders:
        path = find_metrics(folder)
        if not path:
            print(f"!! no metrics.json / metrics.csv under {folder}")
            continue
        data[os.path.basename(os.path.normpath(folder))] = (path, load_metrics(path))
    labels = list(data)
    print("metric".ljust(30) + "".join(l.rjust(16) for l in labels))
    for label, subs in WANTED:
        line = label.ljust(30)
        used = set()
        for l in labels:
            key, val = pick(data[l][1], subs)
            used.add(key)
            line += (str(val) if val is not None else "n/a").rjust(16)
        print(line + "   [" + ", ".join(sorted(k for k in used if k)) + "]")
    print("\nFmax = 1 / (CLOCK_PERIOD - setup WNS); CLOCK_PERIOD = 20 ns in src/config.json.")
    for l in labels:
        _key, ws = pick(data[l][1], ["timing__setup__ws"])
        try:
            ws = float(ws)
            print(f"  {l}: worst-corner Fmax = {1000.0 / (20.0 - ws):.1f} MHz")
        except (TypeError, ValueError):
            print(f"  {l}: setup WNS not found")
    for l in labels:
        print(f"source[{l}] = {data[l][0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
