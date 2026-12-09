"""S6: geodesic profile and terrain (PLAN.md, S6)."""

import hashlib
import math
import os
from pathlib import Path

import numpy as np
import pytest

from conftest import FIX

LINKS3 = [(38.8895, -77.0353, 39.0458, -76.6413), (38.90, -77.03, 39.0458, -76.6413),
          (39.20, -76.70, 38.8895, -77.0353)]


def _matlab(name):
    path = FIX / "matlab" / name
    assert path.exists(), "needs stage S0b"
    header = path.read_text().splitlines()[0]
    assert "matlab_itm=a59880a" in header
    return header, np.loadtxt(path, delimiter=",", skiprows=2)


@pytest.mark.matlab
def test_profile_points_match_matlab():
    """Geodesic sample points vs. MATLAB reckon/track2: within 1e-9 degrees."""
    from python_itm.geodesic import profile_points

    _, M = _matlab("profile_points.csv")
    for k, (a, b, c, d) in enumerate(LINKS3):
        p = profile_points(a, b, c, d, spacing_m=30.0)
        m = M[M[:, 0] == k]
        assert len(p.lat) == len(m), f"link {k}: {len(p.lat)} points vs MATLAB {len(m)}"
        assert np.abs(p.lat - m[:, 2]).max() <= 1e-9
        assert np.abs(p.lon - m[:, 3]).max() <= 1e-9


def test_dc_baltimore_has_1278_points():
    from python_itm.geodesic import profile_points

    p = profile_points(38.8895, -77.0353, 39.0458, -76.6413, spacing_m=30.0)
    assert len(p.lat) == 1278          # ceil(38302.05 m / 30) + 1
    assert abs(p.distance_m - 38302.05) < 0.01
    assert (p.lat[-1], p.lon[-1]) == (39.0458, -76.6413)   # ends exactly on the RX


def _write_tile(path, z, lon_w, lat_n, d, nodata=-999999.0):
    """A small uncompressed GeoTIFF (PixelIsArea, NAD83) like a USGS tile."""
    import tifffile

    tags = [(33550, "d", 3, (d, d, 0.0)), (33922, "d", 6, (0.0, 0.0, 0.0, lon_w, lat_n, 0.0)),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4269)),
            (42113, "s", 0, str(int(nodata)))]
    tifffile.imwrite(path, z.astype(np.float32), extratags=tags)


def test_synthetic_tile_bilinear(tmp_path):
    """Elevation at a point is the float32 bilinear value of the four cells around it."""
    from python_itm import terrain

    z = np.arange(16, dtype=np.float32).reshape(4, 4) * 10      # rows north to south
    f = tmp_path / "t.tif"
    _write_tile(f, z, lon_w=-78.0, lat_n=39.0, d=0.25)
    tile = terrain.read_tile(f)
    # Cell centers: lon -77.875 + 0.25 j, lat 38.875 - 0.25 i. A point at lon -77.75,
    # lat 38.75 is halfway between columns 0-1 and rows 0-1: (0 + 10 + 40 + 50) / 4 = 25.
    assert float(terrain.sample_tile(tile, np.array([38.75]), np.array([-77.75]))[0]) == 25.0
    # A NaN cell (nodata) makes the bilinear value NaN, so the next source is tried.
    z2 = z.copy(); z2[0, 0] = -999999
    _write_tile(f, z2, lon_w=-78.0, lat_n=39.0, d=0.25)
    tile = terrain.read_tile(f)
    assert math.isnan(float(terrain.sample_tile(tile, np.array([38.75]), np.array([-77.75]))[0]))


def test_missing_land_tile_raises(tmp_path, monkeypatch):
    """A land point with no tile in any source raises terrain:NoCoverage, never 0 m."""
    from python_itm import terrain
    from python_itm.errors import ItmError

    monkeypatch.setenv("PYTHON_ITM_OFFLINE", "1")
    d = tmp_path / "terrain" / "usgs3dep"
    d.mkdir(parents=True)
    (d / "USGS_1_n39w078.tif.404").touch()            # no 3DEP tile here
    with pytest.raises(ItmError) as e:
        terrain.elevation([38.5], [-77.5], source="usgs3dep", terrain_dir=tmp_path / "terrain")
    assert e.value.code == "terrain:NoCoverage"


def test_missing_sea_tile_is_zero(tmp_path, monkeypatch):
    from python_itm import terrain

    monkeypatch.setenv("PYTHON_ITM_OFFLINE", "1")
    d = tmp_path / "terrain" / "usgs3dep"
    d.mkdir(parents=True)
    (d / "USGS_1_n37w071.tif.404").touch()            # open Atlantic, east of Virginia
    z, info = terrain.elevation([36.5], [-70.5], source="usgs3dep", terrain_dir=tmp_path / "terrain",
                                return_info=True)
    assert z[0] == 0.0 and info["source_code"][0] == 0


@pytest.mark.online
@pytest.mark.matlab
def test_dc_baltimore_profile_matches_matlab():
    """Elevations along the Washington to Baltimore path vs. MATLAB: within 1e-5 m, same tiles."""
    from python_itm import terrain
    from python_itm.geodesic import profile_points

    header, M = _matlab("profile_dc_baltimore.csv")
    p = profile_points(38.8895, -77.0353, 39.0458, -76.6413, spacing_m=30.0)
    z, info = terrain.elevation(p.lat, p.lon, return_info=True)
    _check_tiles(info["tiles"])
    assert len(z) == len(M) == 1278
    assert np.abs(z - M[:, 3]).max() <= 1e-5
    assert np.array_equal(info["source_code"], M[:, 4].astype(int))
    assert abs(float(header.split("spacing_m=")[1]) - p.spacing_m) < 1e-9


def _check_tiles(files):
    want = {}
    for line in (FIX / "links" / "tiles.sha256").read_text().splitlines()[1:]:
        h, n = line.split()
        want[n] = h
    for f in files:
        name = os.path.basename(f)
        if name in want:
            assert hashlib.sha256(Path(f).read_bytes()).hexdigest() == want[name], f"{name} differs from MATLAB's"
