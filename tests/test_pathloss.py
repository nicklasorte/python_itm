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


def _links():
    lines = (FIX / "matlab" / "links.csv").read_text().splitlines()
    assert "matlab_itm=a59880a" in lines[0]
    by_link = {}
    for line in lines[2:]:
        r = line.split(",")
        key = (r[0],) + tuple(float(v) for v in r[1:8])
        by_link.setdefault(key, []).append((float(r[8]), float(r[9])))
    return by_link


def _matlab_profiles():
    import gzip

    rows = gzip.open(FIX / "matlab" / "link_profiles.csv.gz", "rt").read().splitlines()
    assert "matlab_itm=a59880a" in rows[0]
    out = []
    for row in rows[1:]:
        v = row.split(",")
        out.append((int(v[1]), float(v[2]), [float(x) for x in v[3:]]))
    return out


@pytest.mark.matlab
def test_core_on_matlab_profiles():
    """S7 check 1: the model on MATLAB's own profile, climate, and N0 matches MATLAB's loss: 1e-9 dB."""
    import python_itm

    by_link, profiles = _links(), _matlab_profiles()
    assert len(by_link) == len(profiles) == 251
    for (key, vals), (clim, n0, pfl) in zip(by_link.items(), profiles):
        L = python_itm.p2p(key[3], key[6], pfl, key[7], [v[0] for v in vals], climate=clim, N_0=n0, validity="off")
        assert np.abs(L - np.array([v[1] for v in vals])).max() <= 1e-9, key[0]


@pytest.mark.online
@pytest.mark.matlab
def test_links_match_matlab(capsys):
    """S7 checks 2 and 3 (re-registered; PLAN.md, S7).

    2: profiles match MATLAB: same point count, spacing within 1e-10 relative,
       elevations within two float32 ulps (or 1e-5 m near sea level).
    3: end-to-end loss within 1e-5 dB, except links on ITM's truncation knife
       edge (0.1 * d_hzn / xi within 1e-9 of an integer, so the last bit of
       the spacing decides int() in LinearLeastSquaresFit); those are listed
       and must stay under 0.1 dB.
    """
    import python_itm

    by_link, profiles = _links(), _matlab_profiles()
    knife, worst_other = [], 0.0
    for (key, vals), (clim, n0, mp) in zip(by_link.items(), profiles):
        label, tla, tlo, th, rla, rlo, rh, f = key
        L, info = python_itm.pathloss([tla, tlo, th], [rla, rlo, rh], f, [v[0] for v in vals], return_info=True)
        pp = info["pfl"]
        assert pp[0] == mp[0], f"{label}: {pp[0]} intervals vs MATLAB {mp[0]}"
        assert abs(pp[1] - mp[1]) <= 1e-10 * mp[1], f"{label}: spacing {pp[1]!r} vs {mp[1]!r}"
        zp, zm = np.array(pp[2:]), np.array(mp[2:])
        # Two float32 ulps (MATLAB interpolates single data; a different order of
        # single-precision operations differs by up to 2 ulps: 36 of 201,323
        # points), or 1e-5 m near sea level, where rounding is set by the
        # neighboring cells, not the result.
        tol = np.maximum(2 * np.spacing(np.abs(zm).astype(np.float32)).astype(float), 1e-5)
        assert np.all(np.abs(zp - zm) <= tol), f"{label}: elevation off by {np.abs(zp - zm).max():.3g} m"
        assert info["climate"] == clim and abs(info["N_0"] - n0) <= 1e-8, label
        d = float(np.abs(L - np.array([v[1] for v in vals])).max())
        edge = min(abs(r - round(r)) for r in (0.1 * info["d_hzn_m"][0] / mp[1], 0.1 * info["d_hzn_m"][1] / mp[1]))
        if d > 1e-5:
            assert edge < 1e-9, f"{label}: {d:.3g} dB and not on a truncation knife edge ({edge:.2e})"
            assert d < 0.1, f"{label}: {d:.3g} dB on a knife edge exceeds 0.1 dB"
            knife.append((label, d))
        else:
            worst_other = max(worst_other, d)
    with capsys.disabled():
        print(f"\nlinks vs MATLAB: {len(by_link) - len(knife)} within 1e-5 dB (worst {worst_other:.3g}); "
              f"{len(knife)} on ITM's truncation knife edge, worst {max([k[1] for k in knife] or [0]):.3g} dB")
