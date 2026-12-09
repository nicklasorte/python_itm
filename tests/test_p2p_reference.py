"""S1: point-to-point mode matches the NTIA C++ (PLAN.md, S1)."""

import pytest

from conftest import FIX, REF, TOL_LOSS_DB, TOL_PUBLISHED_DB, check_against_expected, read_csv, read_pfls

COUNTS = {"rand": 740, "edge": 74, "branch": 41}


@pytest.mark.parametrize("name", ["rand", "edge", "branch"])
def test_p2p_matches_cpp_reference(name):
    from python_itm.p2p import itm_p2p_tls_ex

    cases = read_csv(REF / f"{name}_cases.csv")
    pfls = read_pfls(REF / f"{name}_pfls.csv")
    expected = read_csv(REF / f"{name}_expected.csv")
    assert len(cases) == len(expected) == COUNTS[name]
    idx = "pfl" if "pfl" in cases[0] else "pfl_idx"
    for k, (c, e) in enumerate(zip(cases, expected)):
        def call(c=c):
            return itm_p2p_tls_ex(c["h_tx"], c["h_rx"], pfls[int(c[idx])], int(c["climate"]), c["N_0"], c["f"],
                                  int(c["pol"]), c["eps"], c["sigma"], int(c["mdvar"]), c["time"], c["location"],
                                  c["situation"])
        check_against_expected(call, e, f"{name} case {k}")


def _ntia_rows():
    rows = read_csv(FIX / "ntia" / "p2p.csv")
    pfls = read_pfls(FIX / "ntia" / "pfls.csv")
    assert len(rows) == len(pfls) == 5
    return list(zip(rows, pfls))


def test_ntia_published_p2p(oracle):
    """NTIA p2p.csv: vs. the oracle at full tolerance, and vs. the published 2-decimal A__db."""
    from python_itm.p2p import itm_p2p_tls_ex

    for k, (r, pfl) in enumerate(_ntia_rows()):
        args = (r["h_tx__meter"], r["h_rx__meter"], pfl, int(r["climate"]), r["N_0"], r["f__mhz"], int(r["pol"]),
                r["epsilon"], r["sigma"], int(r["mdvar"]), r["time"], r["location"], r["situation"])
        got = itm_p2p_tls_ex(*args)
        rtn, A, w, iv = oracle.p2p_tls_ex(*args)
        assert got.rtn == rtn and got.warnings == w and got.intermediate.mode == iv["mode"], f"row {k}"
        assert abs(got.A_db - A) <= TOL_LOSS_DB, f"row {k}: {got.A_db!r} vs oracle {A!r}"
        # Published value 207.65 etc.: hand check, |A - A__db| <= 0.005
        assert abs(got.A_db - r["A__db"]) <= TOL_PUBLISHED_DB, f"row {k}: {got.A_db:.4f} vs published {r['A__db']}"


def test_cr_maps_to_tls_and_remaps_errors():
    """ITM_P2P_CR = TLS(time=reliability, location=50, situation=confidence); 1003->1007, 1005->1006."""
    from python_itm.errors import ItmError
    from python_itm.p2p import itm_p2p_cr_ex, itm_p2p_tls_ex

    (r, pfl), = _ntia_rows()[:1]
    base = (r["h_tx__meter"], r["h_rx__meter"], pfl, 5, 301.0, 230.0, 1, 15.0, 0.008, 12)
    cr = itm_p2p_cr_ex(*base, 23.0, 50.0)          # confidence 23, reliability 50
    tls = itm_p2p_tls_ex(*base, 50.0, 50.0, 23.0)  # time 50, location 50, situation 23
    assert cr.A_db == tls.A_db
    with pytest.raises(ItmError) as e:
        itm_p2p_cr_ex(*base, 50.0, 100.0)           # reliability out of range: 1003 becomes 1007
    assert e.value.code == 1007
    with pytest.raises(ItmError) as e:
        itm_p2p_cr_ex(*base, 0.0, 50.0)             # confidence out of range: 1005 becomes 1006
    assert e.value.code == 1006
