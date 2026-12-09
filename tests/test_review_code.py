"""Failing tests for the confirmed findings of reviews/red-team/2026-12-08-code.md (RT-13 to RT-23).

Each test fails on e3af45b because of the finding it names. Expected values
are worked out by hand or come from an independent source (the MATLAB
diagnostic export), as noted beside each assertion.
"""

import io
import math
import os
import subprocess
import sys
import threading
import urllib.error
import warnings

import numpy as np
import pytest

from conftest import REF, REPO, read_pfls

FLAT10K = [200.0, 50.0] + [100.0] * 201          # 10 km flat at 100 m


# --- RT-13: a 403 is not a missing tile ----------------------------------------

def test_403_is_not_a_missing_tile(tmp_path, monkeypatch):
    from python_itm import terrain
    from python_itm.errors import ItmError

    def refuse(*a, **k):
        raise urllib.error.HTTPError("https://x", 403, "Forbidden", {}, io.BytesIO())

    monkeypatch.delenv("PYTHON_ITM_OFFLINE", raising=False)
    monkeypatch.setattr(terrain.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(terrain, "_foreign_candidates", lambda *a: [])
    terrain._resolved.clear()
    with pytest.raises(ItmError) as e:
        terrain.get_tile("usgs3dep", 38, -78, tmp_path, download=True)
    assert e.value.code == "terrain:DownloadFailed"            # retryable, not "no tile"
    assert not (tmp_path / "usgs3dep" / "USGS_1_n39w078.tif.404").exists()   # no permanent marker


# --- RT-14: pathloss and mechanism outputs ------------------------------------

def test_sea_midpoint_rule():
    """Bass Strait: ends are climate 4 (Victoria coast) and 6, midpoint is sea (7).
    WInnForum rule: the lower terminal climate, min(4, 6) = 4 (max would give 6)."""
    import python_itm
    from python_itm import lookups

    tx, rx = [-39.0, 146.0, 30], [-39.0, 147.0, 30]
    assert int(lookups.radio_climate(-39.0, 146.0)) == 4 and int(lookups.radio_climate(-39.0, 147.0)) == 6
    pfl = python_itm.make_pfl([0.0] * 301, 289.0)
    _, info = python_itm.pathloss(tx, rx, 900, 50, pfl=pfl, validity="off", return_info=True)
    assert int(lookups.radio_climate(*info["midpoint_deg"])) == 7
    assert info["climate"] == 4
    _, info = python_itm.pathloss(tx, rx, 900, 50, pfl=pfl, validity="off", climate_rule="endpoints",
                                  return_info=True)
    assert info["climate"] == 4


def test_midpoint_matches_matlab():
    """Midpoints from MATLAB itm_pathloss_rev1 (S0b diagnostic export, links grid250:3 and :52)."""
    from python_itm import geodesic

    lat, lon = geodesic.midpoint(38.5895, -77.2153, 38.8895, -77.0353)
    assert abs(lat - 38.739536573499265) <= 1e-9 and abs(lon - (-77.125488262284648)) <= 1e-9
    lat, lon = geodesic.midpoint(38.7095, -77.1753, 38.8895, -77.0353)
    assert abs(lat - 38.799521661962423) <= 1e-9 and abs(lon - (-77.105388044823698)) <= 1e-9


def test_mode_code_122():
    """ITM 1.2.2 codes (itm_p2p_core.m): q = fix(d - dh0 - dh1); q < 0 -> 0;
    else 4 + 4*(q > 0) + 1 + (mode == 3)."""
    from python_itm.pathloss import mode_code_122

    assert mode_code_122(10000.0, (3000.0, 4000.0), 2) == 9       # q = 3000 > 0: double horizon, diffraction
    assert mode_code_122(10000.0, (3000.0, 4000.0), 3) == 10      # troposcatter
    assert mode_code_122(10000.0, (6000.0, 4000.0), 2) == 5       # q = 0: single horizon
    assert mode_code_122(10000.0, (6000.0, 4000.4), 2) == 5       # q = fix(-0.4) = 0
    assert mode_code_122(10000.0, (6000.0, 5000.0), 1) == 0       # q = -1000 < 0: line of sight


def test_elevation_is_geometric_horizon():
    """elevation_deg uses FindHorizons' angles, not QuickPfl's smooth-earth replacement."""
    import python_itm
    from python_itm import core

    _, info = python_itm.pathloss([38.9, -77.0, 30], [38.99, -77.0, 10], 2700, 50, pfl=FLAT10K, return_info=True)
    h_sys = sum(FLAT10K[22:203 - 20]) / 161      # p10 = 20: points 20..180, all 100 m
    assert h_sys == 100.0
    _, gamma_e, _ = core.initialize_point_to_point(2700, 100.0, info["N_0"], 1, 25.0, 0.02)
    theta, _ = core.find_horizons(FLAT10K, 1 / gamma_e, (30, 10))
    expect = [math.degrees(t) for t in theta]
    assert list(info["elevation_deg"]) == expect
    replaced = [math.degrees(t) for t in info["theta_hzn_rad"]]
    assert replaced != expect                         # this path takes the smooth-earth branch


def test_n_links_broadcast_and_on_error():
    import python_itm

    tx = np.array([[38.90, -77.00, 30], [38.95, -77.00, 5000]])  # second TX height is invalid
    with pytest.warns(UserWarning):
        L, info = python_itm.pathloss(tx, [38.99, -77.0, 10], 2700, [10, 50], pfl=[FLAT10K, FLAT10K],
                                      on_error="nan", return_info=True)
    assert L.shape == (2, 2) and np.all(np.isfinite(L[0])) and np.all(np.isnan(L[1]))
    assert info["errors"][0] is None and info["errors"][1].startswith("1000")
    one = python_itm.pathloss(tx[0], [38.99, -77.0, 10], 2700, [10, 50], pfl=FLAT10K)
    assert np.array_equal(L[0], one)


@pytest.mark.online
def test_mechanism_matches_pathloss():
    import python_itm
    from python_itm.mechanism import itm_p2p_mechanism

    bs = [[38.80, -77.10, 30], [38.95, -76.95, 25]]
    pt = [38.8895, -77.0353, 10]
    L, mode, elev, err = itm_p2p_mechanism(bs, pt, [10, 50, 90], 50, 2700, 1)
    assert L.shape == (2, 3) and err == ["", ""]
    for k in range(2):
        Lk, info = python_itm.pathloss(bs[k], pt, 2700, [10, 50, 90], climate_rule="endpoints", return_info=True)
        assert np.array_equal(L[k], Lk) and mode[k] == info["mode_code"] and list(elev[k]) == list(info["elevation_deg"])
        assert mode[k] in (0, 5, 6, 9, 10)


# --- RT-15: malformed profiles --------------------------------------------------

@pytest.mark.parametrize("pfl", [
    [10, 100.0] + [100.0] * 11 + [5000.0] * 3,      # 3 extra elevations
    [10, 100.0] + [100.0] * 10,                     # one elevation short
    [10, 0.0] + [100.0] * 11,                       # spacing 0
    [10, -50.0] + [100.0] * 11,                     # negative spacing
    [10.5, 100.0] + [100.0] * 11,                   # non-integer np
])
def test_malformed_profiles_raise(pfl):
    import python_itm
    from python_itm.errors import ItmError

    with pytest.raises(ItmError) as e:
        python_itm.p2p(10, 10, pfl, 2700, 50, validity="off")
    assert e.value.code == "python:BadProfile"


# --- RT-16: tile cache thread safety -------------------------------------------

def test_tile_cache_thread_safe(monkeypatch):
    import time

    from python_itm import terrain

    monkeypatch.setenv("PYTHON_ITM_TILE_CACHE_GB", "1e-12")           # forces eviction on every load

    def fake_load(path, sidecar):
        time.sleep(0.0005)
        return terrain.Tile(np.zeros((2, 2), np.float32), (0, 1), (0, 1), 0.5, 0.5, False, str(path))

    monkeypatch.setattr(terrain, "_load_with_sidecar", fake_load)
    cache = terrain._TileCache()
    errors = []

    def worker(i):
        try:
            for k in range(200):
                cache.get(terrain.Path(f"/t/{(i + k) % 4}.tif"), terrain.Path("/t"))
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert cache.bytes == sum(t.z.nbytes for t in cache.items.values())   # 16 bytes per held tile


# --- RT-17: bad tiles -----------------------------------------------------------------

def test_bad_tile_raises_itm_error(tmp_path, monkeypatch):
    from python_itm import terrain
    from python_itm.errors import ItmError

    monkeypatch.setenv("PYTHON_ITM_OFFLINE", "1")
    d = tmp_path / "usgs3dep"
    d.mkdir()
    (d / "USGS_1_n39w078.tif").write_text("<html>captive portal</html>")
    terrain._resolved.clear()
    with pytest.raises(ItmError) as e:
        terrain.elevation([38.5], [-77.5], source="usgs3dep", terrain_dir=tmp_path)
    assert e.value.code == "terrain:BadTile"


def test_bad_download_is_not_published(tmp_path, monkeypatch):
    from python_itm import terrain
    from python_itm.errors import ItmError

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.delenv("PYTHON_ITM_OFFLINE", raising=False)
    monkeypatch.setattr(terrain.urllib.request, "urlopen", lambda *a, **k: Resp(b"<html>proxy</html>"))
    monkeypatch.setattr(terrain, "_foreign_candidates", lambda *a: [])
    terrain._resolved.clear()
    with pytest.raises(ItmError) as e:
        terrain.get_tile("usgs3dep", 38, -78, tmp_path, download=True)
    assert e.value.code in ("terrain:BadTile", "terrain:DownloadFailed")
    assert not (tmp_path / "usgs3dep" / "USGS_1_n39w078.tif").exists()


# --- RT-18: offline tests have the ITU maps --------------------------------------

def test_offline_tests_have_maps(tmp_path):
    """With an empty cache and downloads forbidden, the lookup tests still pass."""
    env = dict(os.environ, HOME=str(tmp_path), PYTHON_ITM_CACHE=str(tmp_path / "cache"), PYTHON_ITM_OFFLINE="1")
    env.pop("PYTHON_ITM_MAPS_DIR", None)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_lookups.py"],
                       cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:]


# --- RT-20: the parity table ------------------------------------------------------------

def test_parity_table():
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    r = subprocess.run([sys.executable, "-m", "python_itm.parity"], cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    for row in ("C++ vs. Python", "MATLAB vs. Python, core", "C++ vs. MATLAB"):
        assert row in r.stdout


# --- RT-21: matlab_itm's extra validity flags ------------------------------------------------

def test_matlab_validity_flags():
    import python_itm
    from python_itm import ItmCaution

    # Fuzz case 6343: the smooth-earth term leaves its domain, A_ref is NaN before MAX -> 0.
    pfl = read_pfls(REF / "rand_pfls.csv")[138]
    kw = dict(climate=1, N_0=351.39042405122524, polarization=1, epsilon=6.429539267765332,
              sigma=4.700938398805436, mdvar=23, return_info=True)
    _, info = python_itm.p2p(7.142124940848028, 5.270494449116833, pfl, 38.67958128258892, 50, validity="off", **kw)
    assert int(info["warnings"]) & 0x10000
    with pytest.warns(ItmCaution, match="Reference attenuation is undefined"):
        python_itm.p2p(7.142124940848028, 5.270494449116833, pfl, 38.67958128258892, 50, validity="warn", **kw)
    # Terrain below -500 m: a units or no-data error, flagged 0x20000. (Terrain above
    # 9000 m drives N_s = N_0 exp(-h/9460) below 150, which is NTIA error 1021 first.)
    deep = [200.0, 50.0] + [-600.0] * 201
    _, info = python_itm.p2p(30, 10, deep, 2700, 50, validity="off", return_info=True)
    assert int(info["warnings"]) & 0x20000


# --- RT-22: NTIA error precedence ----------------------------------------------------------------

def test_error_precedence_matches_ntia():
    """TX height 0.1 m and reliability 0: NTIA returns 1000 (heights are checked first)."""
    import python_itm
    from python_itm.errors import ItmError

    pfl = [10, 100.0] + [100.0] * 11
    for call in (lambda: python_itm.p2p(0.1, 10, pfl, 2700, 0),
                 lambda: python_itm.area(0.1, 10, 50, 90, 2700, 0),
                 lambda: python_itm.pathloss([38.9, -77.0, 0.1], [38.99, -77.0, 10], 2700, 0, pfl=FLAT10K)):
        with pytest.raises(ItmError) as e:
            call()
        assert e.value.code == 1000


# --- RT-23: per-link climate and N0 ----------------------------------------------------------------

def test_per_link_climate():
    import python_itm

    tx = [[38.90, -77.00, 30], [38.95, -77.00, 30]]
    L = python_itm.pathloss(tx, [38.99, -77.0, 10], 2700, 50, pfl=[FLAT10K, FLAT10K], climate=[5, 6],
                            N_0=[301.0, 320.0])
    for k, (c, n0) in enumerate(((5, 301.0), (6, 320.0))):
        assert L[k] == float(python_itm.p2p(30, 10, FLAT10K, 2700, 50, climate=c, N_0=n0))
