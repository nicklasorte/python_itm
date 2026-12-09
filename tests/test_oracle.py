"""S0: the compiled NTIA C++ reproduces the stored reference outputs."""

import pytest

from conftest import REF, REF_LIBM, read_csv, read_pfls

EXACT = REF_LIBM      # the references are exact only on a libm that gives the reference machine's bits
FIELDS = ["A_db", "A_ref", "A_fs", "d_km", "delta_h", "dh0", "dh1", "he0", "he1", "th0", "th1", "N_s"]


def _row(rtn, A, w, iv):
    return {"rtn": rtn, "warnings": w, "A_db": A, "A_ref": iv["A_ref__db"], "A_fs": iv["A_fs__db"],
            "d_km": iv["d__km"], "delta_h": iv["delta_h__meter"], "dh0": iv["d_hzn__meter"][0],
            "dh1": iv["d_hzn__meter"][1], "he0": iv["h_e__meter"][0], "he1": iv["h_e__meter"][1],
            "th0": iv["theta_hzn"][0], "th1": iv["theta_hzn"][1], "N_s": iv["N_s"], "mode": iv["mode"]}


def _compare(got, exp, label):
    assert got["rtn"] == int(exp["rtn"]), label
    if got["rtn"] >= 1000:
        return
    assert got["warnings"] == int(exp["warnings"]), label
    assert got["mode"] == int(exp["mode"]), label
    for k in FIELDS:
        if EXACT:
            assert got[k] == exp[k], f"{label} {k}: {got[k]!r} != {exp[k]!r}"
        else:
            assert abs(got[k] - exp[k]) <= 1e-9 * max(1.0, abs(exp[k])), f"{label} {k}"


@pytest.mark.parametrize("name", ["rand", "edge", "branch"])
def test_oracle_p2p(oracle, name):
    cases = read_csv(REF / f"{name}_cases.csv")
    pfls = read_pfls(REF / f"{name}_pfls.csv")
    expected = read_csv(REF / f"{name}_expected.csv")
    assert len(cases) == len(expected) == {"rand": 740, "edge": 74, "branch": 41}[name]
    idx = "pfl" if "pfl" in cases[0] else "pfl_idx"
    for k, (c, e) in enumerate(zip(cases, expected)):
        got = _row(*oracle.p2p_tls_ex(c["h_tx"], c["h_rx"], pfls[int(c[idx])], c["climate"], c["N_0"], c["f"],
                                      c["pol"], c["eps"], c["sigma"], c["mdvar"], c["time"], c["location"],
                                      c["situation"]))
        _compare(got, e, f"{name} case {k}")


def test_oracle_area(oracle):
    cases = read_csv(REF / "area_cases.csv")
    expected = read_csv(REF / "area_expected.csv")
    assert len(cases) == len(expected) == 2143
    for k, (c, e) in enumerate(zip(cases, expected)):
        got = _row(*oracle.area_tls_ex(c["h_tx"], c["h_rx"], c["tx_siting"], c["rx_siting"], c["d_km"],
                                       c["delta_h"], c["climate"], c["N_0"], c["f"], c["pol"], c["eps"],
                                       c["sigma"], c["mdvar"], c["time"], c["location"], c["situation"]))
        _compare(got, e, f"area case {k}")
