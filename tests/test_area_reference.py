"""S2: area mode matches the NTIA C++ (PLAN.md, S2)."""

from conftest import FIX, REF, TOL_LOSS_DB, check_against_expected, read_csv

# NTIA area.csv prints A__db to 1 decimal (152.5, 133.0, ...), so the published
# check is half the last digit: 0.05 dB. (PLAN.md assumed 2 decimals; corrected.)
TOL_PUBLISHED_AREA_DB = 0.05


def test_area_matches_cpp_reference():
    from python_itm.area import itm_area_tls_ex

    cases = read_csv(REF / "area_cases.csv")
    expected = read_csv(REF / "area_expected.csv")
    assert len(cases) == len(expected) == 2143
    for k, (c, e) in enumerate(zip(cases, expected)):
        def call(c=c):
            return itm_area_tls_ex(c["h_tx"], c["h_rx"], int(c["tx_siting"]), int(c["rx_siting"]), c["d_km"],
                                   c["delta_h"], int(c["climate"]), c["N_0"], c["f"], int(c["pol"]), c["eps"],
                                   c["sigma"], int(c["mdvar"]), c["time"], c["location"], c["situation"])
        check_against_expected(call, e, f"area case {k}")


def test_ntia_published_area(oracle):
    from python_itm.area import itm_area_tls_ex

    rows = read_csv(FIX / "ntia" / "area.csv")
    assert len(rows) == 5
    for k, r in enumerate(rows):
        args = (r["h_tx__meter"], r["h_rx__meter"], int(r["tx_siting_criteria"]), int(r["rx_siting_criteria"]),
                r["d__km"], r["delta_h__meter"], int(r["climate"]), r["N_0"], r["f__mhz"], int(r["pol"]),
                r["epsilon"], r["sigma"], int(r["mdvar"]), r["time"], r["location"], r["situation"])
        got = itm_area_tls_ex(*args)
        rtn, A, w, iv = oracle.area_tls_ex(*args)
        assert got.rtn == rtn and got.warnings == w and got.intermediate.mode == iv["mode"], f"row {k}"
        assert abs(got.A_db - A) <= TOL_LOSS_DB, f"row {k}"
        assert abs(got.A_db - r["A__db"]) <= TOL_PUBLISHED_AREA_DB, f"row {k}: {got.A_db:.3f} vs {r['A__db']}"
