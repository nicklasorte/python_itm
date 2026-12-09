"""S7: automatic path loss from latitude and longitude (PLAN.md, S7)."""

import numpy as np
import pytest

from conftest import FIX

README_TX = [38.8895, -77.0353, 30]
README_RX = [39.0458, -76.6413, 10]
REL7 = [0.1, 1, 10, 50, 90, 99, 99.9]


def test_pathloss_with_supplied_profile_uses_lookups():
    """With pfl= given, only climate and N0 come from the lookups (midpoint rule)."""
    import python_itm
    from python_itm import lookups

    pfl = python_itm.make_pfl([100.0] * 201, 50.0)
    L, info = python_itm.pathloss([38.8895, -77.0353, 30], [38.95, -76.95, 10], 2700, [10, 50, 90], pfl=pfl,
                                  return_info=True)
    assert info["climate"] == 6 and info["climate_source"].startswith("ITU-R P.617")
    lat_m, lon_m = info["midpoint_deg"]
    assert info["N_0"] == float(lookups.surface_refractivity(lat_m, lon_m))
    A = python_itm.p2p(30, 10, pfl, 2700, [10, 50, 90], climate=6, N_0=info["N_0"], validity="off")
    assert np.array_equal(L, A)


def test_sea_midpoint_uses_lower_terminal_climate():
    """Midpoint over sea (7) -> the lower of the two terminal climates (WInnForum rule)."""
    import python_itm
    from python_itm import lookups

    tx, rx = [41.30, -72.90, 30], [40.90, -72.60, 30]          # across Long Island Sound
    pfl = python_itm.make_pfl([0.0] * 101, 500.0)
    _, info = python_itm.pathloss(tx, rx, 900, 50, pfl=pfl, return_info=True)
    mid = lookups.radio_climate(*info["midpoint_deg"])
    if int(mid) == 7:
        ends = min(int(lookups.radio_climate(tx[0], tx[1])), int(lookups.radio_climate(rx[0], rx[1])))
        assert info["climate"] == ends


@pytest.mark.online
def test_readme_example():
    import python_itm

    L = python_itm.pathloss(README_TX, README_RX, 2700, [1, 10, 50, 90, 99])
    # matlab_itm README: 178.61 181.90 184.56 186.89 188.79
    assert [round(float(v), 2) for v in L] == [178.61, 181.90, 184.56, 186.89, 188.79]


@pytest.mark.online
@pytest.mark.matlab
def test_links_match_matlab():
    """README example and 250 transmitters vs. MATLAB itm_pathloss_rev1: within 1e-6 dB."""
    import python_itm

    path = FIX / "matlab" / "links.csv"
    lines = path.read_text().splitlines()
    assert "matlab_itm=a59880a" in lines[0]
    rows = [l.split(",") for l in lines[2:]]
    by_link = {}
    for r in rows:
        key = (r[0],) + tuple(float(v) for v in r[1:8])
        by_link.setdefault(key, []).append((float(r[8]), float(r[9])))
    assert len(by_link) >= 251
    worst = 0.0
    for key, vals in by_link.items():
        label, tla, tlo, th, rla, rlo, rh, f = key
        rel = [v[0] for v in vals]
        L = python_itm.pathloss([tla, tlo, th], [rla, rlo, rh], f, rel)
        d = np.abs(np.asarray(L) - np.array([v[1] for v in vals])).max()
        worst = max(worst, d)
        assert d <= 1e-6, f"{label}: max difference {d:.3g} dB"
    print(f"\nlinks vs MATLAB: {len(by_link)} links, worst {worst:.3g} dB")
