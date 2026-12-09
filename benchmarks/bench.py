"""Timing benchmark for python_itm (run from a clone: python benchmarks/bench.py).

Prints milliseconds per call, best of 5 runs, for:
  core    p2p() on the 251 real-terrain profiles (median 833 points), one reliability
  table   p2p() with 1,000 reliabilities x 3 confidences
  ntia    itm_p2p_cr_ex on the same profiles (NTIA's scalar entry point)
  area    area() at 50 distances
  path    pathloss() Washington to Baltimore, tiles cached (1,278 points)
  links   pathloss() for the 251 links (tiles cached)
"""

import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import python_itm  # noqa: E402
from python_itm.p2p import itm_p2p_cr_ex  # noqa: E402


def best(f, n=5):
    out = []
    for _ in range(n):
        t = time.perf_counter()
        f()
        out.append(time.perf_counter() - t)
    return min(out)


def main():
    rows = gzip.open(REPO / "tests/fixtures/matlab/link_profiles.csv.gz", "rt").read().splitlines()[1:]
    pfls = [[float(x) for x in r.split(",")[3:]] for r in rows]
    lines = (REPO / "tests/fixtures/matlab/links.csv").read_text().splitlines()[2:]
    links = []
    for line in lines:
        r = line.split(",")
        key = tuple(float(v) for v in r[1:7])
        if not links or links[-1] != key:
            links.append(key)
    rel = np.linspace(0.1, 99.9, 1000)[:, None]
    conf = np.array([[10.0, 50.0, 90.0]])
    res = {}
    res["core"] = best(lambda: [python_itm.p2p(30, 10, p, 2700, 50, climate=6, N_0=324.0, validity="off") for p in pfls]) / len(pfls)
    res["table"] = best(lambda: [python_itm.p2p(30, 10, p, 2700, rel, confidence=conf, climate=6, N_0=324.0, validity="off") for p in pfls[:50]]) / 50
    res["ntia"] = best(lambda: [itm_p2p_cr_ex(30, 10, p, 6, 324.0, 2700, 1, 25.0, 0.02, 13, 50.0, 50.0) for p in pfls]) / len(pfls)
    res["area"] = best(lambda: [python_itm.area(30, 10, d, 90, 2700, 50) for d in np.linspace(1, 200, 50)]) / 50
    tx, rx = [38.8895, -77.0353, 30], [39.0458, -76.6413, 10]
    python_itm.pathloss(tx, rx, 2700, 50)
    res["path"] = best(lambda: python_itm.pathloss(tx, rx, 2700, 50))
    res["links"] = best(lambda: [python_itm.pathloss(list(k[:3]), list(k[3:]), 2700, 50) for k in links], n=2) / len(links)
    for k, v in res.items():
        print(f"{k:6s} {v * 1e3:8.3f} ms")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps({k: v * 1e3 for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main()
