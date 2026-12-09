"""S4: arrays of reliability and confidence (PLAN.md, S4)."""

import time

import numpy as np
import pytest

from conftest import FIX, REF, read_csv, read_pfls


def _cases(n=50):
    cases = read_csv(REF / "rand_cases.csv")
    pfls = read_pfls(REF / "rand_pfls.csv")
    exp = read_csv(REF / "rand_expected.csv")
    out = [(k, c, pfls[int(c["pfl"])]) for k, (c, e) in enumerate(zip(cases, exp)) if e["rtn"] < 1000]
    return out[:n]


def _kw(c):
    return dict(climate=int(c["climate"]), N_0=c["N_0"], polarization=int(c["pol"]), epsilon=c["eps"],
                sigma=c["sigma"], mdvar=int(c["mdvar"]), validity="off")


def test_vectorized_equals_scalar_loop():
    """50 links x 999 reliabilities x 3 confidences: array call == scalar NTIA call per element."""
    import python_itm
    from python_itm.p2p import itm_p2p_tls_ex

    rel = np.linspace(0.1, 99.9, 999)[:, None]
    conf = np.array([[10.0, 50.0, 90.0]])
    for k, c, pfl in _cases():
        A = python_itm.p2p(c["h_tx"], c["h_rx"], pfl, c["f"], rel, confidence=conf, **_kw(c))
        assert A.shape == (999, 3)
        for i in range(0, 999, 37):             # scalar spot checks: 27 x 3 per link
            for j in range(3):
                s = itm_p2p_tls_ex(c["h_tx"], c["h_rx"], pfl, int(c["climate"]), c["N_0"], c["f"], int(c["pol"]),
                                   c["eps"], c["sigma"], int(c["mdvar"]), rel[i, 0], 50.0, conf[0, j]).A_db
                assert abs(A[i, j] - s) <= 1e-10, f"case {k} rel {rel[i,0]} conf {conf[0,j]}: {A[i,j]!r} vs {s!r}"


def test_vectorized_variability_equals_scalar_variability():
    """Every element of the array Variability equals the scalar port (150,000 elements)."""
    from python_itm import variability as v

    rng = np.random.default_rng(20261208)
    for _ in range(50):
        args = dict(h_e=(rng.uniform(1, 500), rng.uniform(1, 500)), delta_h=rng.uniform(0, 500),
                    f_mhz=rng.uniform(20, 20000), d_m=rng.uniform(1e3, 2e6), A_ref=rng.uniform(0, 100),
                    climate=int(rng.integers(1, 8)), mdvar=int(rng.choice([0, 1, 2, 3, 10, 11, 12, 13, 20, 23, 33])))
        t = np.linspace(0.1, 99.9, 999)[:, None]
        s = np.array([[10.0, 50.0, 90.0]])
        V, _ = v.variability_array(t, 50.0, s, **args)
        for i in range(999):
            for j in range(3):
                vs, _ = v.variability(t[i, 0], 50.0, s[0, j], **args)
                assert V[i, j] == vs or abs(V[i, j] - vs) <= 1e-10


def test_many_reliabilities_cost_about_one():
    import python_itm

    k, c, pfl = _cases(1)[0]
    one = lambda: python_itm.p2p(c["h_tx"], c["h_rx"], pfl, c["f"], 50.0, **_kw(c))
    many = lambda: python_itm.p2p(c["h_tx"], c["h_rx"], pfl, c["f"], np.linspace(0.1, 99.9, 1000), **_kw(c))
    one(); many()
    t1 = min(_timeit(one) for _ in range(5))
    t2 = min(_timeit(many) for _ in range(5))
    assert t2 < 5 * t1, f"1000 reliabilities took {t2/t1:.1f}x one"


def _timeit(f):
    t = time.perf_counter(); f(); return time.perf_counter() - t


def test_area_arrays():
    import python_itm
    from python_itm.area import itm_area_tls_ex

    rel = np.array([1.0, 50.0, 99.0])[:, None]
    conf = np.array([[10.0, 90.0]])
    A = python_itm.area(30, 10, 50.0, 90, 2700, rel, confidence=conf, tx_siting=1)
    for i in range(3):
        for j in range(2):
            s = itm_area_tls_ex(30, 10, 1, 0, 50.0, 90, 5, 301.0, 2700, 1, 25.0, 0.02, 3, rel[i, 0], 50.0,
                                conf[0, j]).A_db
            assert abs(A[i, j] - s) <= 1e-10


@pytest.mark.matlab
def test_matches_matlab_core_grid():
    import python_itm

    path = FIX / "matlab" / "core_grid.csv"
    assert path.exists(), "needs stage S0b (MATLAB exports)"
    lines = path.read_text().splitlines()
    assert "matlab_itm=a59880a" in lines[0]
    rows = [dict(zip(lines[1].split(","), map(float, l.split(",")))) for l in lines[2:]]
    cases = {k: (c, p) for k, c, p in _cases(10**6)}
    for r in rows:
        c, pfl = cases[int(r["case"])]
        A = python_itm.p2p(c["h_tx"], c["h_rx"], pfl, c["f"], r["reliability"], confidence=r["confidence"], **_kw(c))
        assert abs(float(A) - r["A_db"]) <= 1e-9, r
