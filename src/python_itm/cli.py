"""Command-line tool: python -m python_itm {pathloss,p2p,area,lookup,selftest} ...

Prints JSON by default (or CSV with --csv). Exit code 0 on success, 2 for an
ITM error (message on stderr).

Examples:
    python -m python_itm pathloss --tx 38.8895,-77.0353,30 --rx 39.0458,-76.6413,10 --f 2700 --rel 1 50 99
    python -m python_itm area --h-tx 30 --h-rx 10 --d-km 50 --delta-h 90 --f 2700 --rel 10 50 90
    python -m python_itm p2p --h-tx 30 --h-rx 10 --elevations z.csv --spacing 30 --f 2700 --rel 50
    python -m python_itm lookup --lat 38.8895 --lon -77.0353
    python -m python_itm selftest --offline
    python -m python_itm app

selftest exits 0 when every check passes or skips and 1 when any fails.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np


def _point(text):
    v = [float(x) for x in text.split(",")]
    if len(v) != 3:
        raise argparse.ArgumentTypeError("use lat,lon,height_m")
    return v


def _parser():
    p = argparse.ArgumentParser(prog="python -m python_itm", description="NTIA ITM v1.4 path loss (basic transmission loss, dB).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, rel=True):
        sp.add_argument("--f", type=float, required=True, help="frequency, MHz (20-20000)")
        sp.add_argument("--rel", type=float, nargs="+", required=True, help="reliability (time) percentages")
        sp.add_argument("--conf", type=float, default=50.0, help="confidence (situation) percentage, default 50")
        sp.add_argument("--climate", type=int, help="radio climate 1-7")
        sp.add_argument("--N0", type=float, help="sea-level refractivity, N-units")
        sp.add_argument("--pol", choices=["vertical", "horizontal"], default="vertical")
        sp.add_argument("--epsilon", type=float, default=25.0)
        sp.add_argument("--sigma", type=float, default=0.02)
        sp.add_argument("--mdvar", type=int)
        sp.add_argument("--validity", choices=["error", "warn", "off"], default="error")
        sp.add_argument("--csv", action="store_true", help="print CSV: reliability,confidence,loss_db")

    sp = sub.add_parser("pathloss", help="loss between two locations; terrain, climate, and N0 automatic")
    sp.add_argument("--tx", type=_point, required=True, help="lat,lon,height_m")
    sp.add_argument("--rx", type=_point, required=True, help="lat,lon,height_m")
    sp.add_argument("--climate-rule", choices=["midpoint", "endpoints"], default="midpoint")
    sp.add_argument("--terrain-source", default="auto")
    sp.add_argument("--offline", action="store_true", help="no downloads (cached tiles and maps only)")
    common(sp)

    sp = sub.add_parser("p2p", help="loss for a terrain profile you supply")
    sp.add_argument("--h-tx", type=float, required=True)
    sp.add_argument("--h-rx", type=float, required=True)
    sp.add_argument("--elevations", required=True, help="file of evenly spaced elevations (m), TX to RX, one per line or comma-separated")
    sp.add_argument("--spacing", type=float, required=True, help="spacing between elevations, m")
    common(sp)

    sp = sub.add_parser("area", help="area mode: no terrain profile")
    sp.add_argument("--h-tx", type=float, required=True)
    sp.add_argument("--h-rx", type=float, required=True)
    sp.add_argument("--d-km", type=float, required=True)
    sp.add_argument("--delta-h", type=float, required=True, help="terrain irregularity, m (90 average terrain)")
    sp.add_argument("--tx-siting", type=int, default=0)
    sp.add_argument("--rx-siting", type=int, default=0)
    common(sp)

    sp = sub.add_parser("lookup", help="ITU-R radio climate and N0 at a point")
    sp.add_argument("--lat", type=float, required=True)
    sp.add_argument("--lon", type=float, required=True)

    sp = sub.add_parser("selftest", help="installation self-test (matlab_itm itm_selftest_rev1); exit 0 or 1")
    sp.add_argument("--offline", action="store_true", help="skip the three checks that download terrain")
    sub.add_parser("app", help="open the self-test window (needs tkinter and a display)")
    return p


def main(argv=None) -> int:
    import os

    import python_itm
    from python_itm import lookups
    from python_itm.constants import describe_warnings
    from python_itm.errors import ItmError

    a = _parser().parse_args(argv)
    if a.cmd == "selftest":
        from python_itm.selftest import _print_headless

        return 0 if _print_headless(network=not a.offline) else 1
    if a.cmd == "app":
        from python_itm.apps import itm_app_rev1
        from python_itm.errors import ItmError

        try:
            itm_app_rev1()["mainloop"]()
        except ItmError as e:
            print(str(e), file=sys.stderr)
            return 2
        return 0
    try:
        if a.cmd == "lookup":
            print(json.dumps({"lat": a.lat, "lon": a.lon, "climate": int(lookups.radio_climate(a.lat, a.lon)),
                              "N_0": float(lookups.surface_refractivity(a.lat, a.lon))}))
            return 0
        rel = np.asarray(a.rel, float)
        kw = dict(confidence=a.conf, epsilon=a.epsilon, sigma=a.sigma, validity=a.validity, return_info=True)
        pol = 1 if a.pol == "vertical" else 0
        extra = {}
        if a.cmd == "pathloss":
            if a.offline:
                os.environ["PYTHON_ITM_OFFLINE"] = "1"
            L, info = python_itm.pathloss(a.tx, a.rx, a.f, rel, polarization=pol, mdvar=13 if a.mdvar is None else a.mdvar,
                                          climate=a.climate, N_0=a.N0, climate_rule=a.climate_rule,
                                          terrain_source=a.terrain_source, **kw)
            extra = {"climate": info["climate"], "N_0": info["N_0"], "d_km": info["d_km"],
                     "elevation_deg": list(info["elevation_deg"]), "mode_code_122": info["mode_code"]}
        elif a.cmd == "p2p":
            text = open(a.elevations).read().replace(",", " ").split()
            pfl = python_itm.make_pfl([float(t) for t in text], a.spacing)
            L, info = python_itm.p2p(a.h_tx, a.h_rx, pfl, a.f, rel, polarization=pol,
                                     mdvar=13 if a.mdvar is None else a.mdvar,
                                     climate=5 if a.climate is None else a.climate,
                                     N_0=301.0 if a.N0 is None else a.N0, **kw)
            extra = {"d_km": info["intermediate"].d__km}
        else:
            L, info = python_itm.area(a.h_tx, a.h_rx, a.d_km, a.delta_h, a.f, rel, tx_siting=a.tx_siting,
                                      rx_siting=a.rx_siting, polarization=pol, mdvar=3 if a.mdvar is None else a.mdvar,
                                      climate=5 if a.climate is None else a.climate,
                                      N_0=301.0 if a.N0 is None else a.N0, **kw)
            extra = {"d_km": a.d_km}
    except ItmError as e:
        print(str(e), file=sys.stderr)
        return 2
    loss = [float(v) for v in np.ravel(L)]
    wb = int(np.bitwise_or.reduce(np.ravel(info["warnings"]).astype(np.int64)))
    if a.csv:
        print("reliability,confidence,loss_db")
        for r, v in zip(np.ravel(rel), loss):
            print(f"{float(r)!r},{float(a.conf)!r},{v!r}")
        return 0
    out = {"loss_db": loss, "reliability": [float(v) for v in rel], "confidence": a.conf, "f_mhz": a.f,
           "mode": int(info["mode"]), "free_space_db": float(info["intermediate"].A_fs__db),
           "warnings": describe_warnings(wb)}
    out.update(extra)
    print(json.dumps(out))
    return 0
