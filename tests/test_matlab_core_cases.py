"""Three-way agreement on every reference case: C++ vs. MATLAB vs. Python (PLAN.md; RT-07)."""

import math

import pytest

from conftest import FIX, REF, TOL_REF_DB, read_csv, read_pfls


def _matlab_rows():
    path = FIX / "matlab" / "core_cases.csv"
    assert path.exists(), "needs stage S0b (MATLAB exports)"
    lines = path.read_text().splitlines()
    assert "matlab_itm=a59880a" in lines[0]
    out = {}
    for l in lines[2:]:
        s, k, a = l.split(",")
        out[(s, int(k))] = float(a)
    return out


@pytest.mark.matlab
def test_three_way_core_cases(capsys):
    from python_itm.area import itm_area_tls_ex
    from python_itm.errors import ItmError
    from python_itm.p2p import itm_p2p_tls_ex

    M = _matlab_rows()
    assert len(M) == 740 + 74 + 41 + 2143
    worst = {"cpp_matlab": 0.0, "py_matlab": 0.0, "py_cpp": 0.0}
    n_ok = 0
    for name in ("rand", "edge", "branch", "area"):
        cases = read_csv(REF / f"{name}_cases.csv")
        exp = read_csv(REF / f"{name}_expected.csv")
        pfls = read_pfls(REF / f"{name}_pfls.csv") if name != "area" else None
        for k, (c, e) in enumerate(zip(cases, exp)):
            m = M[(name, k)]
            if e["rtn"] >= 1000:
                assert math.isnan(m), f"{name} {k}: C++ error {int(e['rtn'])} but MATLAB returned {m}"
                continue
            if name == "area":
                p = itm_area_tls_ex(c["h_tx"], c["h_rx"], int(c["tx_siting"]), int(c["rx_siting"]), c["d_km"],
                                    c["delta_h"], int(c["climate"]), c["N_0"], c["f"], int(c["pol"]), c["eps"],
                                    c["sigma"], int(c["mdvar"]), c["time"], c["location"], c["situation"]).A_db
            else:
                idx = "pfl" if "pfl" in c else "pfl_idx"
                p = itm_p2p_tls_ex(c["h_tx"], c["h_rx"], pfls[int(c[idx])], int(c["climate"]), c["N_0"], c["f"],
                                   int(c["pol"]), c["eps"], c["sigma"], int(c["mdvar"]), c["time"], c["location"],
                                   c["situation"]).A_db
            n_ok += 1
            worst["cpp_matlab"] = max(worst["cpp_matlab"], abs(e["A_db"] - m))
            worst["py_matlab"] = max(worst["py_matlab"], abs(p - m))
            worst["py_cpp"] = max(worst["py_cpp"], abs(p - e["A_db"]))
    with capsys.disabled():
        print(f"\nthree-way on {n_ok} successful cases: " + ", ".join(f"{k} {v:.3g} dB" for k, v in worst.items()))
    assert worst["py_cpp"] <= TOL_REF_DB      # vs. the stored C++ outputs
    assert worst["py_matlab"] <= 1e-9
    assert worst["cpp_matlab"] <= 1e-9
