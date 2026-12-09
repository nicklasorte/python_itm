"""Installation self-test (matlab_itm itm_selftest_rev1, commit a59880a).

Runs the same 12 checks, with the same names, pass conditions, and detail
sentences, against reference files packaged with python_itm
(``python_itm/selftest_data``, byte-identical to ``tests/reference``).
The last three checks download terrain; they report SKIP when
``network=False`` or when the USGS tile server is unreachable.

    passed, results = python_itm.itm_selftest_rev1()
    passed, results = python_itm.itm_selftest_rev1(network=False)

From a shell: ``python -m python_itm selftest [--offline]`` (exit 0 when
every check passes or skips, 1 when any fails).
"""

from __future__ import annotations

import csv
import time
import urllib.request
from importlib import resources
from pathlib import Path

import numpy as np

from .errors import ItmError

NETWORK_PROBE = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/n39w077/USGS_1_n39w077.tif"


class _Failed(Exception):
    pass


def _must(cond, fmt, *args):
    if not cond:
        raise _Failed(fmt % args if args else fmt)


def _round(x, n):
    """MATLAB round(x, n): halves away from zero."""
    s = 10.0 ** n
    x = np.asarray(x, float)
    return np.sign(x) * np.floor(np.abs(x) * s + 0.5) / s


def _rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def _profiles(path: Path) -> list[list[float]]:
    out = []
    for line in path.read_text().splitlines():
        v = [float(t) for t in line.strip().split(",") if t.strip()]
        if len(v) > 2:
            out.append(v)
    return out


def _w(info) -> int:
    return int(np.ravel(info["warnings"])[0])


class _Ref:
    """Reference files, read once per run."""

    def __init__(self, folder: Path):
        self.dir = folder
        self._cache = {}

    def rows(self, name):
        if name not in self._cache:
            self._cache[name] = _rows(self.dir / name)
        return self._cache[name]

    def pfls(self, name):
        if name not in self._cache:
            self._cache[name] = _profiles(self.dir / name)
        return self._cache[name]


def _p2p_case(c, pfls, idx_col="pfl"):
    from .matlab_api import itm_p2p_rev1

    return itm_p2p_rev1(c["h_tx"], c["h_rx"], pfls[int(c[idx_col])], c["f"], c["time"], confidence=c["situation"],
                        location=c["location"], climate=int(c["climate"]), N_0=c["N_0"], polarization=int(c["pol"]),
                        epsilon=c["eps"], sigma=c["sigma"], mdvar=int(c["mdvar"]), validity="off")


# ---------------------------------------------------------------------------- checks

def _check_maps(ref):
    from .matlab_api import itm_radio_climate_rev1, itm_surface_refractivity_rev1

    c = int(np.ravel(itm_radio_climate_rev1(38.9, -77.0))[0])
    n = float(np.ravel(itm_surface_refractivity_rev1(38.9, -77.0))[0])
    _must(c == 6, "Climate at Washington, DC is %d; expected 6.", c)
    _must(300 < n < 350, "N0 at Washington, DC is %.2f; expected 300-350.", n)
    return "climate %d, N0 %.2f at Washington, DC" % (c, n)


def _check_ntia_example(ref):
    from .matlab_api import itm_p2p_rev1

    text = (ref.dir / "ntia_example_pfl.txt").read_text().replace("\n", ",")
    pfl = [float(t) for t in text.split(",") if t.strip()]
    args = dict(climate=5, N_0=301, polarization=1, epsilon=15, sigma=0.005, mdvar=1)
    L, _ = itm_p2p_rev1(15, 3, pfl, 3500, [[10], [65], [90]], confidence=[[10, 60, 90]], **args)
    published = np.array([[110.9, 117.2, 129.1], [110.9, 117.4, 129.2], [110.9, 117.5, 129.3]])
    _must(np.shape(L) == (3, 3) and np.all(np.abs(_round(L, 1) - published) < 1e-9),
          "Table differs from NTIA o_p2pcr_tbl.txt.")
    L50, iv = itm_p2p_rev1(15, 3, pfl, 3500, 50, **args)
    got = [float(_round(L50, 1)), float(_round(iv["d_km"], 3)), float(_round(iv["N_s"], 1)),
           float(_round(iv["delta_h_m"], 1)), iv["mode"]]
    _must(np.allclose(got, [114.5, 3.635, 251.5, 3.2, 1], rtol=0, atol=1e-9),
          "Intermediate values differ from NTIA o_p2pcr.txt.")
    return "3x3 table and intermediate values match NTIA"


def _check_ntia_csv(ref):
    from .matlab_api import itm_p2p_rev1

    T = ref.rows("ntia_p2p.csv")
    P = ref.pfls("ntia_pfls.csv")
    err = []
    for r, pfl in zip(T, P):
        A, _ = itm_p2p_rev1(r["h_tx__meter"], r["h_rx__meter"], pfl, r["f__mhz"], r["time"], confidence=r["situation"],
                            location=r["location"], climate=int(r["climate"]), N_0=r["N_0"], polarization=int(r["pol"]),
                            epsilon=r["epsilon"], sigma=r["sigma"], mdvar=int(r["mdvar"]), validity="off")
        err.append(abs(float(A) - r["A__db"]))
    _must(len(err) == len(T) and len(T) > 0, "ntia_p2p.csv and ntia_pfls.csv have different lengths.")
    _must(max(err) <= 0.005, "Max difference %.4f dB exceeds the 0.005 dB rounding of p2p.csv.", max(err))
    return "%d cases, max difference %.4f dB (2-decimal reference)" % (len(T), max(err))


def _check_cpp(ref):
    C, E, P = ref.rows("rand_cases.csv"), ref.rows("rand_expected.csv"), ref.pfls("rand_pfls.csv")
    dA, n_mode, n_warn = 0.0, 0, 0
    for c, e in zip(C, E):
        A, info = _p2p_case(c, P)
        dA = max(dA, abs(float(A) - e["A_db"]))
        n_mode += info["mode"] != int(e["mode"])
        n_warn += _w(info) != int(e["warnings"])
    _must(dA <= 1e-9, "Max loss difference %.3g dB exceeds 1e-9 dB.", dA)
    _must(n_mode == 0, "%d propagation modes differ.", n_mode)
    _must(n_warn == 0, "%d warning flags differ.", n_warn)
    return "max difference %.2g dB; modes and warnings identical" % dA


def _check_branch(ref):
    C, E, P = ref.rows("branch_cases.csv"), ref.rows("branch_expected.csv"), ref.pfls("branch_pfls.csv")
    dA, n_err = 0.0, 0
    for k, (c, e) in enumerate(zip(C, E)):
        if e["rtn"] >= 1000:
            try:
                _p2p_case(c, P, "pfl_idx")
            except ItmError:
                n_err += 1
                continue
            _must(False, "Case %d should raise ITM error %d.", k, int(e["rtn"]))
        A, info = _p2p_case(c, P, "pfl_idx")
        dA = max(dA, abs(float(A) - e["A_db"]))
        _must(info["mode"] == int(e["mode"]) and _w(info) == int(e["warnings"]), "Case %d: mode or warnings differ.", k)
    _must(dA <= 1e-9, "Max loss difference %.3g dB exceeds 1e-9 dB.", dA)
    return "max difference %.2g dB; %d error returns raised" % (dA, n_err)


def _check_area(ref):
    from .matlab_api import itm_area_rev1

    C, E = ref.rows("area_cases.csv"), ref.rows("area_expected.csv")
    dA, n_err = 0.0, 0
    for k, (c, e) in enumerate(zip(C, E)):
        def run(c=c):
            return itm_area_rev1(c["h_tx"], c["h_rx"], c["d_km"], c["delta_h"], c["f"], c["time"],
                                 confidence=c["situation"], location=c["location"], tx_siting=int(c["tx_siting"]),
                                 rx_siting=int(c["rx_siting"]), climate=int(c["climate"]), N_0=c["N_0"],
                                 polarization=int(c["pol"]), epsilon=c["eps"], sigma=c["sigma"], mdvar=int(c["mdvar"]),
                                 validity="off")
        if e["rtn"] >= 1000:
            try:
                run()
            except ItmError:
                n_err += 1
                continue
            _must(False, "Area case %d should raise ITM error %d.", k, int(e["rtn"]))
        A, info = run()
        dA = max(dA, abs(float(A) - e["A_db"]) / max(1.0, abs(e["A_db"])))
        _must(info["mode"] == int(e["mode"]) and _w(info) == int(e["warnings"]),
              "Area case %d: mode or warnings differ.", k)
    _must(dA <= 1e-9, "Max relative loss difference %.3g exceeds 1e-9.", dA)
    return "max relative difference %.2g; %d error returns raised" % (dA, n_err)


def _check_vector(ref):
    from .matlab_api import itm_p2p_rev1

    C, E, P = ref.rows("rand_cases.csv"), ref.rows("rand_expected.csv"), ref.pfls("rand_pfls.csv")
    keys = ["h_tx", "h_rx", "climate", "N_0", "f", "pol", "eps", "sigma", "mdvar", "location", "situation", "pfl"]
    groups = {}
    for k, c in enumerate(C):
        groups.setdefault(tuple(c[x] for x in keys), []).append(k)
    groups = [g for g in groups.values() if len(g) >= 5]
    worst = 0.0
    for rows in groups:
        c = C[rows[0]]
        Lv, _ = itm_p2p_rev1(c["h_tx"], c["h_rx"], P[int(c["pfl"])], c["f"], [C[r]["time"] for r in rows],
                             confidence=c["situation"], location=c["location"], climate=int(c["climate"]),
                             N_0=c["N_0"], polarization=int(c["pol"]), epsilon=c["eps"], sigma=c["sigma"],
                             mdvar=int(c["mdvar"]), validity="off")
        worst = max([worst] + [abs(float(a) - E[r]["A_db"]) for a, r in zip(np.ravel(Lv), rows)])
    _must(len(groups) >= 20 and worst <= 1e-9, "Vector calls differ from C++ by %.3g dB.", worst)
    return "%d reliability sweeps, max difference %.2g dB" % (len(groups), worst)


def _check_itu(ref):
    from .matlab_api import itm_radio_climate_rev1, itm_surface_refractivity_rev1

    T = ref.rows("itu_lookup_expected.csv")
    lat = np.array([r["lat"] for r in T])
    lon = np.array([r["lon"] for r in T])
    c = np.ravel(itm_radio_climate_rev1(lat, lon))
    n = np.ravel(itm_surface_refractivity_rev1(lat, lon))
    exp_c = np.array([r["climate"] for r in T])
    _must(np.array_equal(c, exp_c), "%d climate codes differ.", int(np.count_nonzero(c != exp_c)))
    dn = float(np.max(np.abs(n - np.array([r["N_0"] for r in T]))))
    _must(dn <= 1e-8, "N0 differs by %.3g N-units.", dn)
    return "%d points; climate identical, N0 within %.1g" % (len(T), dn)


# matlab_itm error identifier -> the python_itm ItmError code for the same input
_ERROR_CODES = {"itm:InvalidReliability": 1007, "itm:InvalidConfidence": 1006, "itm:InvalidFrequency": 1009,
                "itm:InvalidTxHeight": 1000, "itm:InvalidMdvar": 1014, "itm:InvalidProfile": "python:BadProfile"}


def _check_errors(ref):
    from .matlab_api import itm_p2p_rev1

    pfl = [100.0, 100.0] + [0.0] * 101
    cases = [
        (lambda: itm_p2p_rev1(30, 10, pfl, 2700, 0), "itm:InvalidReliability"),
        (lambda: itm_p2p_rev1(30, 10, pfl, 2700, 50, confidence=100), "itm:InvalidConfidence"),
        (lambda: itm_p2p_rev1(30, 10, pfl, 19, 50), "itm:InvalidFrequency"),
        (lambda: itm_p2p_rev1(0.4, 10, pfl, 2700, 50), "itm:InvalidTxHeight"),
        (lambda: itm_p2p_rev1(30, 10, pfl, 2700, 50, mdvar=4), "itm:InvalidMdvar"),
        (lambda: itm_p2p_rev1(30, 10, pfl[:-1], 2700, 50), "itm:InvalidProfile"),
    ]
    for run, ident in cases:
        code = ""
        try:
            run()
        except ItmError as e:
            code = e.code
        _must(code == _ERROR_CODES[ident], "Expected %s (code %s), got \"%s\".", ident, _ERROR_CODES[ident], code)
    return "%d invalid inputs rejected with the right identifier" % len(cases)


def _check_3dep(ref):
    from .geodesic import inverse
    from .matlab_api import itm_terrain_profile_rev1

    pfl, info = itm_terrain_profile_rev1(38.8895, -77.0353, 39.0458, -76.6413)
    dist, _ = inverse(38.8895, -77.0353, 39.0458, -76.6413)
    _must(abs(pfl[0] * pfl[1] - dist) <= 1e-6 * dist, "Profile length doesn't match the geodesic.")
    _must(np.all(np.asarray(info["source_code"]) == 1), "Not every point came from 3DEP.")
    z = np.asarray(pfl[2:], float)
    _must(np.all((z > -10) & (z < 200)), "Elevations outside -10 to 200 m.")
    return "%d points at %.1f m, all 3DEP, %.0f to %.0f m" % (z.size, pfl[1], z.min(), z.max())


def _check_copernicus(ref):
    from .matlab_api import itm_terrain_elevation_rev1

    z, info = itm_terrain_elevation_rev1(np.array([51.50, 36.50]), np.array([-0.12, -30.50]))
    _must(np.array_equal(np.ravel(info["source_code"]), [2, 0]), "London should be GLO-30 and the Atlantic none.")
    z = np.ravel(z)
    _must(-5 < z[0] < 60 and z[1] == 0, "Elevations out of range: %g, %g.", z[0], z[1])
    return "London %.1f m (GLO-30), mid-Atlantic 0 m" % z[0]


def _check_end_to_end(ref):
    from .matlab_api import itm_p2p_rev1, itm_pathloss_rev1

    tx, rx, rel = [38.8895, -77.0353, 30], [39.0458, -76.6413, 10], [1, 10, 50, 90, 99]
    L, info, _, _ = itm_pathloss_rev1(tx, rx, 2700, rel)
    L = np.ravel(L)
    _must(np.all(L[1:] >= L[:-1]), "Loss decreases with reliability.")
    _must(info["A_fs_db"] - 10 < L[2] < 250, "Median loss %.1f dB is implausible.", L[2])
    L2, _ = itm_p2p_rev1(30, 10, info["pfl"], 2700, rel, climate=info["climate"], N_0=info["N_0"])
    _must(np.max(np.abs(L - np.ravel(L2))) < 1e-12, "Wrapper differs from the core.")
    return "loss at 1/50/99%% = %.2f / %.2f / %.2f dB, climate %d" % (L[0], L[2], L[4], info["climate"])


CHECKS = [
    ("ITU maps load", _check_maps),
    ("NTIA published example and table", _check_ntia_example),
    ("NTIA p2p.csv cases", _check_ntia_csv),
    ("740 cases vs NTIA C++ ITM v1.4", _check_cpp),
    ("41 branch cases vs NTIA C++ ITM v1.4", _check_branch),
    ("2,143 area-mode cases vs NTIA C++ ITM v1.4", _check_area),
    ("Reliability vector equals scalar calls", _check_vector),
    ("Climate and N0 vs WInnForum (309 points)", _check_itu),
    ("Input errors raise ITM identifiers", _check_errors),
    ("Terrain: 3DEP profile (network)", _check_3dep),
    ("Terrain: Copernicus and ocean (network)", _check_copernicus),
    ("End-to-end path loss (network)", _check_end_to_end),
]


def network_ok(timeout_s: float = 15.0) -> bool:
    """True when the USGS 3DEP tile server answers (HEAD of one tile)."""
    try:
        req = urllib.request.Request(NETWORK_PROBE, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001  any failure means "unreachable"
        return False


def packaged_reference_dir() -> Path:
    """The packaged reference files (python_itm/selftest_data)."""
    return Path(str(resources.files("python_itm") / "selftest_data"))


def itm_selftest_rev1(*, network: bool = True, progress=None, reference_dir: str | Path | None = None):
    """Run the installation self-test (matlab_itm itm_selftest_rev1).

    Args:
        network: run the three checks that download terrain (default True).
            They SKIP when False or when the USGS server is unreachable.
        progress: optional callable, given each result row (a dict) as it
            finishes.
        reference_dir: folder of reference files; default is the copy
            packaged with python_itm. (A Python addition, for testing.)

    Returns:
        (passed, results): passed is True when no check failed; results is
        a list of dicts with name, status ("PASS", "FAIL", or "SKIP"),
        detail, and seconds, one per check, in MATLAB's order.
    """
    folder = Path(reference_dir) if reference_dir is not None else packaged_reference_dir()
    if not (folder / "rand_cases.csv").is_file():
        raise ItmError("itm:selftest:NoReference", f"Reference files not found at {folder}.")
    ref = _Ref(folder)
    net = None
    results = []
    for name, fn in CHECKS:
        is_net = name.endswith("(network)")
        if is_net and network and net is None:
            net = network_ok()
        t0 = time.perf_counter()
        if is_net and not network:
            status, detail = "SKIP", "network checks turned off"
        elif is_net and not net:
            status, detail = "SKIP", "USGS tile server unreachable"
        else:
            try:
                detail, status = fn(ref), "PASS"
            except _Failed as e:
                status, detail = "FAIL", str(e)
            except Exception as e:  # noqa: BLE001  a crash in a check is a failure of that check
                status, detail = "FAIL", f"{type(e).__name__}: {e}"
        row = {"name": name, "status": status, "detail": detail, "seconds": time.perf_counter() - t0}
        results.append(row)
        if progress is not None:
            progress(row)
    passed = not any(r["status"] == "FAIL" for r in results)
    return passed, results


def _print_headless(network: bool, out=None) -> bool:
    """itm_app_rev1("--selftest"): print each check, then PASSED or FAILED."""
    import sys

    out = out or sys.stdout
    print("ITM v1.4 point-to-point (Python port): self-test", file=out)
    passed, T = itm_selftest_rev1(
        network=network, progress=lambda r: print(f"  {r['status']:<4s}  {r['name']:<42s}  {r['detail']}", file=out))
    if passed:
        print(f"PASSED: {sum(r['status'] == 'PASS' for r in T)} passed, {sum(r['status'] == 'SKIP' for r in T)} skipped",
              file=out)
    else:
        print(f"FAILED: {sum(r['status'] == 'FAIL' for r in T)} failed", file=out)
    return passed

