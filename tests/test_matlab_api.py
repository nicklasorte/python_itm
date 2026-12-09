"""The MATLAB-named wrappers take matlab_itm's inputs and return its outputs.

Each python_itm function named itm_*_rev1 must have the same positional
inputs, accept every name-value option of the matlab_itm function of the same
name (as a keyword argument, same name), and return the same outputs in the
same order and shape, with the same info field names. The signature test reads
matlab_itm's own .m files (../matlab_itm, pinned a59880a).
"""

import inspect
import re

import numpy as np
import pytest

from conftest import FIX, REPO

MATLAB = REPO.parent / "matlab_itm"
WRAPPERS = ["itm_pathloss_rev1", "itm_p2p_rev1", "itm_area_rev1", "itm_p2p_mechanism_rev1",
            "itm_terrain_profile_rev1", "itm_terrain_elevation_rev1", "itm_radio_climate_rev1",
            "itm_surface_refractivity_rev1", "itm_setup_rev1"]
P2P_INFO = {"A_fs_db", "A_ref_db", "d_km", "delta_h_m", "d_hzn_m", "h_e_m", "theta_hzn_rad", "elevation_deg", "N_s",
            "mode", "mode_name", "mode_code", "warnings", "warning_messages", "A_ref_undefined"}
PATHLOSS_INFO = P2P_INFO | {"climate", "climate_source", "N_0", "N_0_source", "midpoint_deg", "pfl", "profile"}
PROFILE_INFO = {"distance_m", "azimuth_deg", "midpoint_deg", "spacing_m", "lat_deg", "lon_deg", "elevation_m",
                "source_code", "source_names", "tiles"}


def _matlab_signature(name):
    text = (MATLAB / f"{name}.m").read_text()
    m = re.search(r"^function\s+(?:\[([^\]]*)\]|(\w+))\s*=\s*\w+\(([^)]*)\)", text, re.M)
    outs = [o.strip() for o in (m.group(1) or m.group(2)).split(",")]
    args = [a.strip() for a in m.group(3).split(",") if a.strip() and a.strip() != "options"]
    opts = sorted(set(re.findall(r"^\s*options\.(\w+)\b", text, re.M)))
    return outs, args, opts


@pytest.mark.skipif(not MATLAB.exists(), reason="needs ../matlab_itm (see CLAUDE.md)")
@pytest.mark.parametrize("name", WRAPPERS)
def test_signature_matches_matlab(name):
    import python_itm

    outs, args, opts = _matlab_signature(name)
    fn = getattr(python_itm, name)
    params = inspect.signature(fn).parameters
    pos = [p for p, v in params.items() if v.kind in (v.POSITIONAL_ONLY, v.POSITIONAL_OR_KEYWORD)]
    kw = [p for p, v in params.items() if v.kind == v.KEYWORD_ONLY]
    assert pos == args, f"{name}: positional {pos} vs MATLAB {args}"
    assert set(opts) <= set(kw), f"{name}: missing options {sorted(set(opts) - set(kw))}"
    assert f"Returns ({', '.join(outs)})" in (fn.__doc__ or ""), f"{name}: docstring must say Returns ({', '.join(outs)})"


def test_p2p_rev1_outputs():
    import python_itm

    pfl = [100.0, 100.0] + [0.0] * 101                       # matlab_itm's docstring example: 10 km flat
    A, info = python_itm.itm_p2p_rev1(30, 10, pfl, 2700, [1, 10, 50, 90, 99])
    assert A.shape == (5,) and set(info) == P2P_INFO
    assert np.array_equal(A, python_itm.p2p(30, 10, pfl, 2700, [1, 10, 50, 90, 99]))
    assert info["mode_name"] == "Line of Sight" and len(info["elevation_deg"]) == 2
    T, _ = python_itm.itm_p2p_rev1(30, 10, pfl, 2700, np.array([[10.0], [50.0], [90.0]]),
                                   confidence=np.array([[10.0, 50.0, 90.0]]))
    assert T.shape == (3, 3)                                  # reliability-by-confidence table


@pytest.mark.matlab
def test_p2p_rev1_matches_matlab_grid():
    """itm_p2p_rev1 on the S0b grid (MATLAB's itm_p2p_rev1 outputs) to 1e-9 dB."""
    import python_itm
    from conftest import REF, read_csv, read_pfls

    cases = read_csv(REF / "rand_cases.csv")
    pfls = read_pfls(REF / "rand_pfls.csv")
    lines = (FIX / "matlab" / "core_grid.csv").read_text().splitlines()[2:]
    for line in lines[:210]:
        k, rel, conf, a = line.split(",")
        c = cases[int(k)]
        A, _ = python_itm.itm_p2p_rev1(c["h_tx"], c["h_rx"], pfls[int(c["pfl"])], c["f"], float(rel),
                                       confidence=float(conf), climate=c["climate"], N_0=c["N_0"],
                                       polarization=c["pol"], epsilon=c["eps"], sigma=c["sigma"], mdvar=c["mdvar"],
                                       validity="off")
        assert abs(float(A) - float(a)) <= 1e-9


def test_area_rev1_outputs():
    """matlab_itm README: d = (1:200)'; L = itm_area_rev1(30, 10, d, 90, 2700, [10 50 90], tx_siting=1) is 200-by-3."""
    import python_itm

    d = np.arange(1, 201, dtype=float)
    L, info = python_itm.itm_area_rev1(30, 10, d, 90, 2700, [10, 50, 90], tx_siting=1)
    assert L.shape == (200, 3) and len(info) == 200 and set(info[0]) == P2P_INFO
    for k in (0, 49, 199):
        assert np.array_equal(L[k], python_itm.area(30, 10, d[k], 90, 2700, [10, 50, 90], tx_siting=1))
    one, info1 = python_itm.itm_area_rev1(30, 10, 50, 90, 2700, [10, 50, 90])
    assert one.shape == (3,) and isinstance(info1, dict)       # scalar distance: shape of reliability


def test_pathloss_rev1_shapes_with_profiles():
    import python_itm

    pfl = [200.0, 50.0] + [100.0] * 201
    L, info, elev, mode = python_itm.itm_pathloss_rev1([38.9, -77.0, 30], [38.99, -77.0, 10], 2700, [10, 50, 90],
                                                       pfl=pfl)
    assert L.shape == (3,) and elev.shape == (1, 2) and mode.shape == (1,) and set(info) == PATHLOSS_INFO
    tx = np.array([[38.9, -77.0, 30], [38.95, -77.0, 20]])
    L2, info2, elev2, mode2 = python_itm.itm_pathloss_rev1(tx, [38.99, -77.0, 10], 2700, [10, 50, 90],
                                                           pfl=[pfl, pfl])
    assert L2.shape == (2, 3) and elev2.shape == (2, 2) and mode2.shape == (2,) and len(info2) == 2
    T, *_ = python_itm.itm_pathloss_rev1(tx, [38.99, -77.0, 10], 2700, [[10], [90]], confidence=[[10, 50, 90]],
                                         pfl=[pfl, pfl])
    assert T.shape == (2, 6)                                  # N-by-numel(reliability .* confidence), as MATLAB


@pytest.mark.online
def test_pathloss_rev1_readme_and_mechanism():
    import python_itm

    L, info, elev, mode = python_itm.itm_pathloss_rev1([38.8895, -77.0353, 30], [39.0458, -76.6413, 10], 2700,
                                                       [1, 10, 50, 90, 99])
    assert [round(float(v), 2) for v in L] == [178.61, 181.90, 184.56, 186.89, 188.79]   # matlab_itm README
    assert set(info["profile"]) == PROFILE_INFO
    dB, pm, el, err = python_itm.itm_p2p_mechanism_rev1([[38.8895, -77.0353, 30]], [39.0458, -76.6413, 10],
                                                        [1, 50], 50, 2700, 1)
    assert dB.shape == (1, 2) and pm.shape == (1,) and el.shape == (1, 2) and err == [""]


@pytest.mark.online
@pytest.mark.matlab
def test_terrain_profile_rev1_matches_matlab():
    import python_itm

    M = np.loadtxt(FIX / "matlab" / "profile_dc_baltimore.csv", delimiter=",", skiprows=2)
    pfl, info = python_itm.itm_terrain_profile_rev1(38.8895, -77.0353, 39.0458, -76.6413)
    assert set(info) == PROFILE_INFO and pfl[0] == 1277 and len(pfl) == 1280
    assert np.abs(np.array(pfl[2:]) - M[:, 3]).max() <= 1e-5
    pfls, infos = python_itm.itm_terrain_profile_rev1([38.8895, 38.9], [-77.0353, -77.03], 39.0458, -76.6413)
    assert len(pfls) == 2 and len(infos) == 2                 # a list per path when there are several


def test_lookups_rev1_keep_shape():
    import python_itm
    from python_itm import lookups

    lat = np.array([[38.8895, 40.0], [45.0, -33.9]])
    lon = np.array([[-77.0353, -105.0], [7.0, 151.2]])
    c = python_itm.itm_radio_climate_rev1(lat, lon)
    n = python_itm.itm_surface_refractivity_rev1(lat, lon)
    assert c.shape == n.shape == (2, 2)
    assert np.array_equal(c, lookups.radio_climate(lat, lon)) and np.array_equal(n, lookups.surface_refractivity(lat, lon))


@pytest.mark.online
def test_elevation_and_setup_rev1(tmp_path):
    import python_itm

    z, info = python_itm.itm_terrain_elevation_rev1(np.array([[38.9, 38.95]]), np.array([[-77.0, -77.05]]))
    assert z.shape == (1, 2) and set(info) == {"source_code", "source_names", "tiles"}
    # MATLAB: lats floor(38.2):min(ceil(38.8)-1, 89) = 38:38; lons floor(-77.8):ceil(-77.2)-1 = -78:-78 -> one tile.
    summary = python_itm.itm_setup_rev1(region=[38.2, 38.8, -77.8, -77.2])
    assert [(r["south_lat"], r["west_lon"]) for r in summary] == [(38, -78)]
    # Across the meridian of tile -77: lons -78:-77 -> two tiles.
    summary = python_itm.itm_setup_rev1(region=[38.2, 38.8, -77.8, -76.5])
    assert [(r["south_lat"], r["west_lon"]) for r in summary] == [(38, -78), (38, -77)]
    assert all(r["usgs3dep_file"].endswith(".tif") for r in summary)


@pytest.mark.matlab
def test_area_rev1_matches_matlab():
    """itm_area_rev1 on all 2,143 area cases vs. MATLAB's itm_area_rev1 (S0b core_cases.csv): 1e-9 dB."""
    import math as _m

    import python_itm
    from conftest import REF, read_csv

    m = {}
    for line in (FIX / "matlab" / "core_cases.csv").read_text().splitlines()[2:]:
        s, k, a = line.split(",")
        if s == "area":
            m[int(k)] = float(a)
    n = 0
    for k, c in enumerate(read_csv(REF / "area_cases.csv")):
        if _m.isnan(m[k]):
            with pytest.raises(python_itm.ItmError):
                python_itm.itm_area_rev1(c["h_tx"], c["h_rx"], c["d_km"], c["delta_h"], c["f"], c["time"],
                                         tx_siting=c["tx_siting"], rx_siting=c["rx_siting"], confidence=c["situation"],
                                         location=c["location"], climate=c["climate"], N_0=c["N_0"],
                                         polarization=c["pol"], epsilon=c["eps"], sigma=c["sigma"], mdvar=c["mdvar"],
                                         validity="off")
            continue
        A, _ = python_itm.itm_area_rev1(c["h_tx"], c["h_rx"], c["d_km"], c["delta_h"], c["f"], c["time"],
                                        tx_siting=c["tx_siting"], rx_siting=c["rx_siting"], confidence=c["situation"],
                                        location=c["location"], climate=c["climate"], N_0=c["N_0"],
                                        polarization=c["pol"], epsilon=c["eps"], sigma=c["sigma"], mdvar=c["mdvar"],
                                        validity="off")
        assert abs(float(A) - m[k]) <= 1e-9, k
        n += 1
    assert n == 1980
