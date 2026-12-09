"""S3: seeded fuzz of python_itm against the compiled NTIA C++ (PLAN.md, S3).

Inputs span each NTIA hard limit plus 10 % beyond it, so every error return
is reached. Positive scale inputs (heights, frequency, epsilon, sigma, path
length) are drawn log-uniformly so typical values aren't swamped by large
ones. Profiles come from tests/reference/rand_pfls.csv. Finite inputs only.
The default run checks the first 5,000 point-to-point and 1,000 area cases;
`pytest -m slow` checks all 100,000 and 20,000.
"""

import math

import numpy as np
import pytest

from conftest import REF, TOL_INTERMEDIATE, TOL_LOSS_DB, intermediate_tuple, read_pfls

SEED = 20261208
N_P2P, N_AREA = 100_000, 20_000
MDVARS = [-1, 0, 1, 2, 3, 4, 9, 10, 11, 12, 13, 14, 19, 20, 21, 22, 23, 24, 29, 30, 31, 32, 33, 34]


def _logu(rng, lo, hi, n):
    return np.exp(rng.uniform(math.log(lo), math.log(hi), n))


def _common(rng, n):
    return dict(
        h_tx=_logu(rng, 0.45, 3300, n), h_rx=_logu(rng, 0.45, 3300, n),
        climate=rng.integers(0, 9, n), N_0=rng.uniform(225, 440, n), f=_logu(rng, 18, 22000, n),
        pol=rng.integers(-1, 3, n), eps=_logu(rng, 0.9, 100, n), sigma=_logu(rng, 1e-5, 10, n) * rng.choice([1, 1, 1, 1, 1, 1, 1, 1, 1, -1], n),
        mdvar=rng.choice(MDVARS, n), time=rng.uniform(-10, 110, n), location=rng.uniform(-10, 110, n),
        situation=rng.uniform(-10, 110, n))


def p2p_cases():
    rng = np.random.default_rng(SEED)
    c = _common(rng, N_P2P)
    c["pfl"] = rng.integers(0, 155, N_P2P)
    return c


def area_cases():
    rng = np.random.default_rng(SEED + 1)
    c = _common(rng, N_AREA)
    c["tx_site"] = rng.integers(-1, 4, N_AREA)
    c["rx_site"] = rng.integers(-1, 4, N_AREA)
    c["d_km"] = _logu(rng, 0.05, 2200, N_AREA) * rng.choice([1] * 49 + [-1], N_AREA)
    c["delta_h"] = rng.uniform(-50, 1100, N_AREA)
    return c


def _compare(py_call, cpp, label):
    from python_itm.errors import ItmError

    rtn, A, w, iv = cpp
    if rtn >= 1000:
        with pytest.raises(ItmError) as e:
            py_call()
        assert e.value.code == rtn, f"{label}: code {e.value.code} vs C++ {rtn}"
        return
    r = py_call()
    assert (r.rtn, r.warnings, r.intermediate.mode) == (rtn, w, iv["mode"]), f"{label}: rtn/warnings/mode"
    assert abs(r.A_db - A) <= TOL_LOSS_DB, f"{label}: A_db {r.A_db!r} vs C++ {A!r}"
    got = intermediate_tuple(r.intermediate)
    exp = {"A_ref": iv["A_ref__db"], "A_fs": iv["A_fs__db"], "d_km": iv["d__km"], "delta_h": iv["delta_h__meter"],
           "dh0": iv["d_hzn__meter"][0], "dh1": iv["d_hzn__meter"][1], "he0": iv["h_e__meter"][0],
           "he1": iv["h_e__meter"][1], "th0": iv["theta_hzn"][0], "th1": iv["theta_hzn"][1], "N_s": iv["N_s"]}
    for k, v in exp.items():
        tol = TOL_LOSS_DB if k in ("A_ref", "A_fs") else TOL_INTERMEDIATE * max(1.0, abs(v))
        assert abs(got[k] - v) <= tol, f"{label}: {k} {got[k]!r} vs C++ {v!r}"


def _run_p2p(oracle, n):
    from python_itm.p2p import itm_p2p_tls_ex

    c = p2p_cases()
    pfls = read_pfls(REF / "rand_pfls.csv")
    stats = {"ok": 0, "err": 0}
    for k in range(n):
        args = (float(c["h_tx"][k]), float(c["h_rx"][k]), pfls[int(c["pfl"][k])], int(c["climate"][k]),
                float(c["N_0"][k]), float(c["f"][k]), int(c["pol"][k]), float(c["eps"][k]), float(c["sigma"][k]),
                int(c["mdvar"][k]), float(c["time"][k]), float(c["location"][k]), float(c["situation"][k]))
        cpp = oracle.p2p_tls_ex(*args)
        stats["err" if cpp[0] >= 1000 else "ok"] += 1
        _compare(lambda: itm_p2p_tls_ex(*args), cpp, f"p2p fuzz case {k}")
    return stats


def _run_area(oracle, n):
    from python_itm.area import itm_area_tls_ex

    c = area_cases()
    stats = {"ok": 0, "err": 0}
    for k in range(n):
        args = (float(c["h_tx"][k]), float(c["h_rx"][k]), int(c["tx_site"][k]), int(c["rx_site"][k]),
                float(c["d_km"][k]), float(c["delta_h"][k]), int(c["climate"][k]), float(c["N_0"][k]),
                float(c["f"][k]), int(c["pol"][k]), float(c["eps"][k]), float(c["sigma"][k]), int(c["mdvar"][k]),
                float(c["time"][k]), float(c["location"][k]), float(c["situation"][k]))
        cpp = oracle.area_tls_ex(*args)
        stats["err" if cpp[0] >= 1000 else "ok"] += 1
        _compare(lambda: itm_area_tls_ex(*args), cpp, f"area fuzz case {k}")
    return stats


def test_fuzz_p2p_quick(oracle):
    s = _run_p2p(oracle, 5000)
    assert s["ok"] > 100 and s["err"] > 100, s


def test_fuzz_area_quick(oracle):
    s = _run_area(oracle, 1000)
    assert s["ok"] > 50 and s["err"] > 50, s


@pytest.mark.slow
def test_fuzz_p2p_full(oracle):
    print(_run_p2p(oracle, N_P2P))


@pytest.mark.slow
def test_fuzz_area_full(oracle):
    print(_run_area(oracle, N_AREA))
