"""More ways python_itm must match NTIA's C++ exactly.

1. NTIA's own command-line examples (NTIA/itm cmd_examples at 62168e6): the
   published outputs, at their printed precision, and the compiled C++,
   exactly.
2. NTIA's CR entry points (ITM_P2P_CR, ITM_AREA_CR) on 20,000 fuzzed cases.
3. The array calls p2p() and area() against the C++ CR entry points.
4. Real terrain: the 251 MATLAB-exported link profiles through the C++.
"""

import gzip
import re

import numpy as np
import pytest

from conftest import EXACT, FIX, REF, read_pfls

CMD = FIX / "ntia" / "cmd_examples"
TOL = 0.0 if EXACT else 1e-9


def _inputs(name):
    out = {}
    for line in (CMD / name).read_text().splitlines():
        if "," in line:
            k, *v = line.strip().split(",")
            out[k] = [float(x) for x in v]
    return out


def _outputs(name):
    text = (CMD / name).read_text()
    vals = {}
    for key in ("Basic Transmission Loss", "Free Space", "d__km", "theta_hzn_tx", "theta_hzn_rx", "d_hzn_tx__meter",
                "d_hzn_rx__meter", "h_e_tx__meter", "h_e_rx__meter", "N_s", "delta_h__meter", "A_ref__db",
                "Mode of Propagation", "ITM Return Code"):
        m = re.search(rf"^{re.escape(key)}\s+(-?[\d.]+)", text, re.M)
        if m:
            vals[key] = m.group(1)
    m = re.search(r"^ITM Warning Flags\s+0x([0-9A-Fa-f]+)", text, re.M)
    vals["warnings"] = int(m.group(1), 16)
    return vals, text


def _half_unit(s):
    """Half of the last printed digit: '114.5' -> 0.05, '14868' -> 0.5."""
    return 0.5 * 10 ** (-(len(s.split(".")[1]) if "." in s else 0))


def _check_printed(res, vals, label):
    iv = res.intermediate
    got = {"Basic Transmission Loss": res.A_db, "Free Space": iv.A_fs__db, "d__km": iv.d__km,
           "theta_hzn_tx": iv.theta_hzn[0] * 1000, "theta_hzn_rx": iv.theta_hzn[1] * 1000,
           "d_hzn_tx__meter": iv.d_hzn__meter[0], "d_hzn_rx__meter": iv.d_hzn__meter[1],
           "h_e_tx__meter": iv.h_e__meter[0], "h_e_rx__meter": iv.h_e__meter[1], "N_s": iv.N_s,
           "delta_h__meter": iv.delta_h__meter, "A_ref__db": iv.A_ref__db}
    for k, s in vals.items():
        if k in got:
            assert abs(got[k] - float(s)) <= _half_unit(s) + 1e-12, f"{label} {k}: {got[k]!r} vs printed {s}"
    assert iv.mode == int(vals["Mode of Propagation"]), label
    assert res.rtn == int(vals["ITM Return Code"]) and res.warnings == vals["warnings"], label


def _same(res, cpp, label):
    rtn, A, w, iv = cpp
    assert (res.rtn, res.warnings, res.intermediate.mode) == (rtn, w, iv["mode"]), label
    assert abs(res.A_db - A) <= TOL, f"{label}: {res.A_db!r} vs C++ {A!r}"


@pytest.mark.parametrize("mode", ["cr", "tls"])
def test_ntia_cmd_p2p(oracle, mode):
    from python_itm.p2p import itm_p2p_cr_ex, itm_p2p_tls_ex

    i = _inputs(f"i_p2p{mode}.txt")
    pfl = read_pfls(CMD / "pfl.txt")[0]
    vals, _ = _outputs(f"o_p2p{mode}.txt")
    base = (i["h_tx__meter"][0], i["h_rx__meter"][0], pfl, int(i["climate"][0]), i["N_0"][0], i["f__mhz"][0],
            int(i["pol"][0]), i["epsilon"][0], i["sigma"][0], int(i["mdvar"][0]))
    if mode == "cr":
        args = base + (i["confidence"][0], i["reliability"][0])
        res, cpp = itm_p2p_cr_ex(*args), oracle.p2p_cr_ex(*args)
    else:
        args = base + (i["time"][0], i["location"][0], i["situation"][0])
        res, cpp = itm_p2p_tls_ex(*args), oracle.p2p_tls_ex(*args)
    _check_printed(res, vals, f"o_p2p{mode}")
    _same(res, cpp, f"o_p2p{mode}")


@pytest.mark.parametrize("mode", ["cr", "tls"])
def test_ntia_cmd_area(oracle, mode):
    from python_itm.area import itm_area_cr_ex, itm_area_tls_ex

    i = _inputs(f"i_area{mode}.txt")
    vals, _ = _outputs(f"o_area{mode}.txt")
    base = (i["h_tx__meter"][0], i["h_rx__meter"][0], int(i["tx_site_criteria"][0]), int(i["rx_site_criteria"][0]),
            i["d__km"][0], i["delta_h__meter"][0], int(i["climate"][0]), i["N_0"][0], i["f__mhz"][0],
            int(i["pol"][0]), i["epsilon"][0], i["sigma"][0], int(i["mdvar"][0]))
    if mode == "cr":
        args = base + (i["confidence"][0], i["reliability"][0])
        res, cpp = itm_area_cr_ex(*args), oracle.area_cr_ex(*args)
    else:
        args = base + (i["time"][0], i["location"][0], i["situation"][0])
        res, cpp = itm_area_tls_ex(*args), oracle.area_tls_ex(*args)
    _check_printed(res, vals, f"o_area{mode}")
    _same(res, cpp, f"o_area{mode}")


def test_ntia_cmd_p2p_table(oracle):
    import python_itm

    i = _inputs("i_p2pcr_tbl.txt")
    pfl = read_pfls(CMD / "pfl.txt")[0]
    _, text = _outputs("o_p2pcr_tbl.txt")
    rows = re.findall(r"^(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$", text.split("Reliability")[1], re.M)
    assert [int(r[0]) for r in rows] == [10, 65, 90]
    rel = np.array(i["reliability"])[:, None]
    conf = np.array(i["confidence"])[None, :]
    A = python_itm.p2p(i["h_tx__meter"][0], i["h_rx__meter"][0], pfl, i["f__mhz"][0], rel, confidence=conf,
                       climate=int(i["climate"][0]), N_0=i["N_0"][0], polarization=int(i["pol"][0]),
                       epsilon=i["epsilon"][0], sigma=i["sigma"][0], mdvar=int(i["mdvar"][0]), validity="off")
    for a, row in enumerate(rows):
        for b in range(3):
            assert abs(A[a, b] - float(row[b + 1])) <= 0.05 + 1e-12            # printed to 0.1 dB
            cpp = oracle.p2p_cr_ex(i["h_tx__meter"][0], i["h_rx__meter"][0], pfl, int(i["climate"][0]), i["N_0"][0],
                                   i["f__mhz"][0], int(i["pol"][0]), i["epsilon"][0], i["sigma"][0],
                                   int(i["mdvar"][0]), conf[0, b], rel[a, 0])
            assert abs(A[a, b] - cpp[1]) <= TOL


def test_ntia_cmd_area_table(oracle):
    import python_itm

    i = _inputs("i_areacr_tbl.txt")
    _, text = _outputs("o_areacr_tbl.txt")
    rows = re.findall(r"^(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$", text.split("(km)")[1], re.M)
    s, e1, st1, e2, st2 = i["d__km"]                                  # 10,100,10 then to 1000 by 100
    d = list(np.arange(s, e1 + st1 / 2, st1)) + list(np.arange(e1 + st2, e2 + st2 / 2, st2))
    assert [float(r[0]) for r in rows] == d and len(d) == 19
    for k, row in enumerate(rows):
        A, info = python_itm.area(i["h_tx__meter"][0], i["h_rx__meter"][0], d[k], i["delta_h__meter"][0],
                                  i["f__mhz"][0], i["reliability"][0], confidence=i["confidence"],
                                  tx_siting=int(i["tx_site_criteria"][0]), rx_siting=int(i["rx_site_criteria"][0]),
                                  climate=int(i["climate"][0]), N_0=i["N_0"][0], polarization=int(i["pol"][0]),
                                  epsilon=i["epsilon"][0], sigma=i["sigma"][0], mdvar=int(i["mdvar"][0]),
                                  validity="off", return_info=True)
        assert abs(info["intermediate"].A_fs__db - float(row[1])) <= 0.05 + 1e-12
        for b in range(3):
            assert abs(A[b] - float(row[b + 2])) <= 0.05 + 1e-12
            cpp = oracle.area_cr_ex(i["h_tx__meter"][0], i["h_rx__meter"][0], int(i["tx_site_criteria"][0]),
                                    int(i["rx_site_criteria"][0]), d[k], i["delta_h__meter"][0], int(i["climate"][0]),
                                    i["N_0"][0], i["f__mhz"][0], int(i["pol"][0]), i["epsilon"][0], i["sigma"][0],
                                    int(i["mdvar"][0]), i["confidence"][b], i["reliability"][0])
            assert abs(A[b] - cpp[1]) <= TOL


def test_cr_entry_points_fuzz(oracle):
    """ITM_P2P_CR and ITM_AREA_CR on 10,000 fuzzed cases each, codes and values exact."""
    import test_fuzz as T

    from python_itm.area import itm_area_cr_ex
    from python_itm.errors import ItmError
    from python_itm.p2p import itm_p2p_cr_ex

    c = T.p2p_cases()
    pfls = read_pfls(REF / "rand_pfls.csv")
    for k in range(10000):
        args = (float(c["h_tx"][k]), float(c["h_rx"][k]), pfls[int(c["pfl"][k])], int(c["climate"][k]),
                float(c["N_0"][k]), float(c["f"][k]), int(c["pol"][k]), float(c["eps"][k]), float(c["sigma"][k]),
                int(c["mdvar"][k]), float(c["situation"][k]), float(c["time"][k]))
        cpp = oracle.p2p_cr_ex(*args)
        if cpp[0] >= 1000:
            with pytest.raises(ItmError) as e:
                itm_p2p_cr_ex(*args)
            assert e.value.code == cpp[0], f"p2p CR case {k}"
        else:
            _same(itm_p2p_cr_ex(*args), cpp, f"p2p CR case {k}")
    a = T.area_cases()
    for k in range(10000):
        args = (float(a["h_tx"][k]), float(a["h_rx"][k]), int(a["tx_site"][k]), int(a["rx_site"][k]),
                float(a["d_km"][k]), float(a["delta_h"][k]), int(a["climate"][k]), float(a["N_0"][k]),
                float(a["f"][k]), int(a["pol"][k]), float(a["eps"][k]), float(a["sigma"][k]), int(a["mdvar"][k]),
                float(a["situation"][k]), float(a["time"][k]))
        cpp = oracle.area_cr_ex(*args)
        if cpp[0] >= 1000:
            with pytest.raises(ItmError) as e:
                itm_area_cr_ex(*args)
            assert e.value.code == cpp[0], f"area CR case {k}"
        else:
            _same(itm_area_cr_ex(*args), cpp, f"area CR case {k}")


def test_array_calls_match_cpp(oracle):
    """p2p() over reliability x confidence arrays equals the C++ CR call per element, exactly."""
    import python_itm

    pfls = read_pfls(REF / "rand_pfls.csv")
    rel = np.array([0.5, 5, 25, 50, 75, 95, 99.5])[:, None]
    conf = np.array([5.0, 50.0, 95.0])[None, :]
    n = 0
    for k, pfl in enumerate(pfls[:155:3]):
        for clim, mdvar in ((5, 13), (2, 1), (7, 22)):
            try:
                A = python_itm.p2p(20 + k % 50, 5 + k % 7, pfl, 300 + 37 * k, rel, confidence=conf, climate=clim,
                                   mdvar=mdvar, validity="off")
            except python_itm.ItmError:
                continue
            for a in range(rel.shape[0]):
                for b in range(conf.shape[1]):
                    cpp = oracle.p2p_cr_ex(20 + k % 50, 5 + k % 7, pfl, clim, 301.0, 300 + 37 * k, 1, 25.0, 0.02,
                                           mdvar, conf[0, b], rel[a, 0])
                    assert abs(A[a, b] - cpp[1]) <= TOL, (k, clim, mdvar, a, b)
                    n += 1
    assert n > 2500


def test_real_terrain_profiles_match_cpp(oracle):
    """The 251 link profiles from real 3DEP terrain (MATLAB export) through the C++ CR call."""
    import python_itm

    rows = gzip.open(FIX / "matlab" / "link_profiles.csv.gz", "rt").read().splitlines()[1:]
    assert len(rows) == 251
    for row in rows:
        v = row.split(",")
        clim, n0, pfl = int(v[1]), float(v[2]), [float(x) for x in v[3:]]
        rel = [1.0, 10.0, 50.0, 90.0, 99.0]
        A = python_itm.p2p(30, 10, pfl, 2700, rel, climate=clim, N_0=n0, validity="off")
        for r, a in zip(rel, A):
            cpp = oracle.p2p_cr_ex(30, 10, pfl, clim, n0, 2700, 1, 25.0, 0.02, 13, 50.0, r)
            assert abs(a - cpp[1]) <= TOL, v[0]
