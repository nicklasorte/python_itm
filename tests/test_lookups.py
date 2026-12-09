"""S5: ITU-R P.617 radio climate and ITU-R P.452 N0 (PLAN.md, S5)."""

import numpy as np

from conftest import REF, read_csv


def test_lookups_match_309_reference_points():
    from python_itm import lookups

    rows = read_csv(REF / "itu_lookup_expected.csv")
    assert len(rows) == 309
    lat = np.array([r["lat"] for r in rows])
    lon = np.array([r["lon"] for r in rows])
    clim = lookups.radio_climate(lat, lon)
    n0 = lookups.surface_refractivity(lat, lon)
    for k, r in enumerate(rows):
        assert int(clim[k]) == int(r["climate"]), f"row {k} ({r['lat']}, {r['lon']}): climate {clim[k]}"
        assert abs(n0[k] - r["N_0"]) <= 1e-12, f"row {k}: N_0 {n0[k]!r} vs {r['N_0']!r}"


def test_map_files_are_hash_checked():
    from python_itm import lookups

    assert set(lookups.MAP_SHA256) == {"TropoClim.txt", "N050.TXT"}
    lookups.load_maps()  # raises if a hash differs
