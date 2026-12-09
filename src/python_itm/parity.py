"""Print the three-way agreement table: NTIA C++, matlab_itm, python_itm (PLAN.md).

    python -m python_itm.parity            # offline rows
    python -m python_itm.parity --online   # also the end-to-end rows (downloads terrain)

Run it from a clone of the repository: it reads tests/reference (C++
outputs) and tests/fixtures/matlab (MATLAB outputs, stage S0b).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import math
import sys
from pathlib import Path

import numpy as np


def _rows(path):
    with open(path, newline="") as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def _pfls(path):
    return [[float(t) for t in line.split(",") if t.strip()] for line in open(path) if line.count(",") > 1]


def _python_ref(name, c, pfls):
    from .area import itm_area_tls_ex
    from .p2p import itm_p2p_tls_ex

    if name == "area":
        return itm_area_tls_ex(c["h_tx"], c["h_rx"], int(c["tx_siting"]), int(c["rx_siting"]), c["d_km"], c["delta_h"],
                               int(c["climate"]), c["N_0"], c["f"], int(c["pol"]), c["eps"], c["sigma"], int(c["mdvar"]),
                               c["time"], c["location"], c["situation"]).A_db
    idx = "pfl" if "pfl" in c else "pfl_idx"
    return itm_p2p_tls_ex(c["h_tx"], c["h_rx"], pfls[int(c[idx])], int(c["climate"]), c["N_0"], c["f"], int(c["pol"]),
                          c["eps"], c["sigma"], int(c["mdvar"]), c["time"], c["location"], c["situation"]).A_db


def table(repo: Path, online: bool = False):
    from . import lookups
    from .p2p import p2p

    ref, fix = repo / "tests" / "reference", repo / "tests" / "fixtures" / "matlab"
    out = []
    matlab = {}
    if (fix / "core_cases.csv").is_file():
        for line in (fix / "core_cases.csv").read_text().splitlines()[2:]:
            s, k, a = line.split(",")
            matlab[(s, int(k))] = float(a)
    w = {"py_cpp": 0.0, "cpp_m": 0.0, "py_m": 0.0}
    n = 0
    for name in ("rand", "edge", "branch", "area"):
        cases, exp = _rows(ref / f"{name}_cases.csv"), _rows(ref / f"{name}_expected.csv")
        pfls = _pfls(ref / f"{name}_pfls.csv") if name != "area" else None
        for k, (c, e) in enumerate(zip(cases, exp)):
            if e["rtn"] >= 1000:
                continue
            p = _python_ref(name, c, pfls)
            n += 1
            w["py_cpp"] = max(w["py_cpp"], abs(p - e["A_db"]))
            if matlab:
                m = matlab[(name, k)]
                w["cpp_m"] = max(w["cpp_m"], abs(e["A_db"] - m))
                w["py_m"] = max(w["py_m"], abs(p - m))
    out.append(("C++ vs. Python", f"{n} reference cases", w["py_cpp"], 1e-9))
    if matlab:
        out.append(("C++ vs. MATLAB", f"{n} reference cases", w["cpp_m"], 1e-9))
        out.append(("MATLAB vs. Python, core", f"{n} reference cases", w["py_m"], 1e-9))
    else:
        out.append(("C++ vs. MATLAB", "no S0b fixtures", None, 1e-9))
        out.append(("MATLAB vs. Python, core", "no S0b fixtures", None, 1e-9))
    if (fix / "link_profiles.csv.gz").is_file():
        rows = gzip.open(fix / "link_profiles.csv.gz", "rt").read().splitlines()[1:]
        links = {}
        for line in (fix / "links.csv").read_text().splitlines()[2:]:
            r = line.split(",")
            links.setdefault((r[0],) + tuple(float(v) for v in r[1:8]), []).append((float(r[8]), float(r[9])))
        worst = 0.0
        for row, (key, vals) in zip(rows, links.items()):
            v = row.split(",")
            L = p2p(key[3], key[6], [float(x) for x in v[3:]], key[7], [a for a, _ in vals], climate=int(v[1]),
                    N_0=float(v[2]), validity="off")
            worst = max(worst, float(np.abs(L - np.array([b for _, b in vals])).max()))
        out.append(("MATLAB vs. Python, model on MATLAB profiles", f"{len(rows)} links", worst, 1e-9))
    look = _rows(ref / "itu_lookup_expected.csv")
    lat = np.array([r["lat"] for r in look]); lon = np.array([r["lon"] for r in look])
    clim_bad = int(np.count_nonzero(lookups.radio_climate(lat, lon) != np.array([int(r["climate"]) for r in look])))
    n0 = float(np.abs(lookups.surface_refractivity(lat, lon) - np.array([r["N_0"] for r in look])).max())
    out.append(("Lookups: climate mismatches", f"{len(look)} points", float(clim_bad), 0.0))
    out.append(("Lookups: N_0 (N-units)", f"{len(look)} points", n0, 1e-8))
    if online and (fix / "links.csv").is_file():
        from .pathloss import pathloss

        knife, other = [], 0.0
        for row, (key, vals) in zip(rows, links.items()):
            mp = [float(x) for x in row.split(",")[3:]]
            L, info = pathloss(list(key[1:4]), list(key[4:7]), key[7], [a for a, _ in vals], return_info=True)
            d = float(np.abs(L - np.array([b for _, b in vals])).max())
            edge = min(abs(r - round(r)) for r in (0.1 * info["d_hzn_m"][0] / mp[1], 0.1 * info["d_hzn_m"][1] / mp[1]))
            if d > 1e-5 and edge < 1e-9:      # ITM's truncation knife edge (PLAN.md, S7)
                knife.append(d)
            else:
                other = max(other, d)
        out.append(("MATLAB vs. Python, end to end", f"{len(links) - len(knife)} links", other, 1e-5))
        out.append(("  on ITM's truncation knife edge", f"{len(knife)} links", max(knife or [0.0]), 0.1))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m python_itm.parity")
    ap.add_argument("--online", action="store_true", help="also run the end-to-end rows (downloads terrain)")
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2], help="repository clone")
    a = ap.parse_args(argv)
    if not (a.repo / "tests" / "reference").is_dir():
        print(f"{a.repo} isn't a python_itm clone (no tests/reference); pass --repo", file=sys.stderr)
        return 2
    ok = True
    print(f"{'Comparison':46s} {'Inputs':22s} {'Largest difference':>20s}  Tolerance  Result")
    for name, inputs, worst, tol in table(a.repo, a.online):
        if worst is None:
            print(f"{name:46s} {inputs:22s} {'not run':>20s}  {tol:<9.0e}  -")
            continue
        good = worst <= tol
        ok &= good
        print(f"{name:46s} {inputs:22s} {worst:20.3g}  {tol:<9.0e}  {'pass' if good else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
