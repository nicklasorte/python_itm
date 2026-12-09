"""matlab_itm's public functions, with the same names, inputs, and outputs.

Each function here takes the positional inputs of the matlab_itm function of
the same name (commit a59880a), accepts its name-value options as keyword
arguments with the same names and defaults, and returns its outputs in the
same order and shape, with the same info field names. Code written against
matlab_itm translates line for line:

    MATLAB:  [loss_db, info, elev_deg, mode_code] = itm_pathloss_rev1(tx, rx, 2700, [1 50 99]);
    Python:  loss_db, info, elev_deg, mode_code = python_itm.itm_pathloss_rev1(tx, rx, 2700, [1, 50, 99])

Differences, all from the language:
- A struct is a dict; a struct array is a list of dicts; a cell array of
  profiles is a list; a MATLAB table (itm_setup_rev1) is a list of dicts.
- Where MATLAB writes an N-by-k array from A(:).' (several links, or several
  distances in itm_area_rev1), the k columns follow MATLAB's column-major
  order of the reliability-by-confidence grid.
- Errors raise python_itm.ItmError (code in .code), not MATLAB error IDs.
- info.lines (a diagnostic) isn't provided.
itm_selftest_rev1, itm_app_rev1, itm_cli_rev1, and itm_dted_tiles_rev1 are
in selftest.py and apps.py. Three matlab_itm functions have no counterpart
because they exist only for MATLAB itself: build_itm_app_rev1 (compiles the
MATLAB Runtime app; pip install replaces it), itm_matlab_lr_rev1 (calls the
Antenna Toolbox longley-rice model), and itm_matlab_terrain_rev1 (registers
tiles with MATLAB addCustomTerrain).
"""

from __future__ import annotations

import math
import os
from contextlib import contextmanager

import numpy as np

from . import geodesic, lookups, terrain
from .area import _area_geometry
from .constants import WARN__A_REF_UNDEFINED, WARN__EXTREME_VARIABILITIES, WARN__TERRAIN_HEIGHTS, describe_warnings
from .errors import ItmError
from .mechanism import itm_p2p_mechanism
from .p2p import _check_percentages, _extra_bits, _p2p_geometry
from .pathloss import MODE_NAMES, mode_code_122, pathloss
from .variability import variability_array


def _pol(p) -> int:
    if isinstance(p, str):
        return {"vertical": 1, "v": 1, "horizontal": 0, "h": 0}[p.lower()]
    return int(p)


# matlab_itm itm_p2p_core: 0x10000 and 0x20000 are "MATLAB-only" flags. They feed
# warning_messages, A_ref_undefined, and the validity check, but info.warnings
# stays the C++ bitmask (plus 0x2000 for extreme variabilities).
_EXTRA = WARN__A_REF_UNDEFINED | WARN__TERRAIN_HEIGHTS


def _info(iv, theta_geo, d_m, warnings_arr, extra=0):
    """The info struct of matlab_itm itm_p2p_core. warnings_arr excludes the
    0x10000 and 0x20000 flags; extra holds them."""
    bits = int(np.bitwise_or.reduce(np.ravel(warnings_arr).astype(np.int64))) | int(extra)
    return {
        "A_fs_db": iv.A_fs__db, "A_ref_db": iv.A_ref__db, "d_km": iv.d__km, "delta_h_m": iv.delta_h__meter,
        "d_hzn_m": list(iv.d_hzn__meter), "h_e_m": list(iv.h_e__meter), "theta_hzn_rad": list(iv.theta_hzn),
        "elevation_deg": [math.degrees(t) for t in theta_geo], "N_s": iv.N_s, "mode": iv.mode,
        "mode_name": MODE_NAMES.get(iv.mode, ""), "mode_code": mode_code_122(d_m, iv.d_hzn__meter, iv.mode),
        "warnings": warnings_arr, "warning_messages": describe_warnings(bits),
        "A_ref_undefined": bool(bits & WARN__A_REF_UNDEFINED),
    }


def _finite(L):
    if not np.all(np.isfinite(L)):
        raise ItmError("itm:NonFiniteLoss", "ITM returned a non-finite loss; check the inputs and profile")


def itm_p2p_rev1(h_tx_m, h_rx_m, pfl, f_mhz, reliability, *, confidence=50, location=50, climate=5, N_0=301,
                 polarization=1, epsilon=25, sigma=0.02, mdvar=13, validity="error"):
    """ITM point-to-point mode for a terrain profile you supply (matlab_itm itm_p2p_rev1).

    Returns (A_db, info): A_db has the broadcast shape of reliability,
    confidence, and location (a column of reliabilities and a row of
    confidences gives a table); info has A_fs_db, A_ref_db, d_km, delta_h_m,
    d_hzn_m, h_e_m, theta_hzn_rad, elevation_deg, N_s, mode, mode_name,
    mode_code, warnings, warning_messages, and A_ref_undefined.
    """
    from .validity import check

    rel, conf, loc = np.broadcast_arrays(np.asarray(reliability, float), np.asarray(confidence, float),
                                         np.asarray(location, float))
    g = _p2p_geometry(float(h_tx_m), float(h_rx_m), pfl, int(climate), float(N_0), float(f_mhz), _pol(polarization),
                      float(epsilon), float(sigma), int(mdvar), 50.0, 50.0, 50.0,
                      after_validate=lambda: _check_percentages(rel, conf, loc))
    V, extreme = variability_array(rel, loc, conf, g.h_e, g.delta_h, float(f_mhz), g.d, g.A_ref, int(climate),
                                   int(mdvar))
    A = V + g.A_fs
    _finite(A)
    w = np.where(extreme, g.warnings | WARN__EXTREME_VARIABILITIES, g.warnings).astype(np.uint32)
    check(w | np.uint32(g.extra_bits), g.iv.d__km, validity)
    return A, _info(g.iv, g.theta_geo, g.d, w, g.extra_bits)


def itm_area_rev1(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability, *, tx_siting=0, rx_siting=0, confidence=50,
                  location=50, climate=5, N_0=301, polarization=1, epsilon=25, sigma=0.02, mdvar=3, validity="error"):
    """ITM area mode, for one distance or a vector of distances (matlab_itm itm_area_rev1).

    Returns (A_db, info): for a scalar d_km, A_db has the broadcast shape of
    reliability and confidence and info is a dict; for a vector of distances,
    A_db is numel(d_km)-by-k (k = elements of the reliability-confidence
    grid, MATLAB column-major order) and info is a list, one dict per distance.
    """
    from .validity import check

    rel, conf, loc = np.broadcast_arrays(np.asarray(reliability, float), np.asarray(confidence, float),
                                         np.asarray(location, float))
    d = np.atleast_1d(np.asarray(d_km, float))
    rows, infos = [], []
    for dk in d.ravel():
        iv, h_e, dm, warnings, extra = _area_geometry(
            float(h_tx_m), float(h_rx_m), int(tx_siting), int(rx_siting), float(dk), float(delta_h_m), int(climate),
            float(N_0), float(f_mhz), _pol(polarization), float(epsilon), float(sigma), int(mdvar), 50.0, 50.0, 50.0,
            after_validate=lambda: _check_percentages(rel, conf, loc))
        V, extreme = variability_array(rel, loc, conf, h_e, float(delta_h_m), float(f_mhz), dm, iv.A_ref__db,
                                       int(climate), int(mdvar))
        A = V + iv.A_fs__db
        _finite(A)
        w = np.where(extreme, warnings | WARN__EXTREME_VARIABILITIES, warnings).astype(np.uint32)
        check(w | np.uint32(extra), float(dk), validity)
        rows.append(A)
        infos.append(_info(iv, iv.theta_hzn, dm, w, extra))         # no profile: theta_geo is the estimated horizon
    if np.ndim(d_km) == 0:
        return rows[0], infos[0]
    return np.stack([np.ravel(r, order="F") for r in rows]), infos


def itm_pathloss_rev1(tx, rx, f_mhz, reliability, *, confidence=50, polarization="vertical", epsilon=25, sigma=0.02,
                      mdvar=13, climate=None, climate_rule="midpoint", N_0=None, pfl=None, spacing_m=30,
                      max_points=math.inf, terrain_source="auto", terrain_dir=None, download=True, validity="error"):
    """Path loss between locations, everything automatic (matlab_itm itm_pathloss_rev1).

    tx, rx: [lat_deg, lon_deg, height_m] or N-by-3 arrays (one row broadcasts).

    Returns (loss_db, info, elev_deg, mode_code): loss_db has the shape of
    the reliability-confidence grid for one link, or is N-by-k for N links
    (MATLAB column-major order of the grid); info is a dict (one link) or a
    list of dicts with the itm_p2p_rev1 fields plus climate, climate_source,
    N_0, N_0_source, midpoint_deg, pfl, and profile; elev_deg is N-by-2
    [TX, RX] degrees; mode_code has N ITM 1.2.2 codes (0, 5, 6, 9, 10).
    """
    kw = dict(confidence=confidence, polarization=polarization, epsilon=epsilon, sigma=sigma, mdvar=mdvar,
              climate=climate, climate_rule=climate_rule, N_0=N_0, pfl=pfl, spacing_m=spacing_m,
              max_points=max_points, terrain_source=terrain_source, terrain_dir=terrain_dir, download=download,
              validity=validity, return_info=True)
    L, raw = pathloss(tx, rx, f_mhz, reliability, **kw)
    links = [raw] if isinstance(raw, dict) and "links" not in raw else raw["links"]
    infos = []
    for r in links:
        _finite(r.get("_loss", np.asarray(L)))
        prof = r["profile"]
        if prof is None:
            prof = {"distance_m": r["d_km"] * 1000, "source_code": [], "tiles": []}
        else:
            prof = dict(prof, midpoint_deg=list(r["midpoint_deg"]))
        w_all = np.asarray(r["warnings"]).astype(np.uint32)
        bits = int(np.bitwise_or.reduce(np.ravel(w_all).astype(np.int64)))
        w = w_all & np.uint32(~_EXTRA & 0xFFFFFFFF)          # info.warnings: the C++ bitmask, as in MATLAB
        infos.append({
            "A_fs_db": r["A_fs_db"], "A_ref_db": r["A_ref_db"], "d_km": r["d_km"], "delta_h_m": r["delta_h_m"],
            "d_hzn_m": list(r["d_hzn_m"]), "h_e_m": list(r["h_e_m"]), "theta_hzn_rad": list(r["theta_hzn_rad"]),
            "elevation_deg": list(r["elevation_deg"]), "N_s": r["N_s"], "mode": r["mode"],
            "mode_name": r["mode_name"], "mode_code": r["mode_code"], "warnings": w,
            "warning_messages": describe_warnings(bits), "A_ref_undefined": r["A_ref_undefined"],
            "climate": r["climate"], "climate_source": r["climate_source"], "N_0": r["N_0"],
            "N_0_source": r["N_0_source"], "midpoint_deg": list(r["midpoint_deg"]), "pfl": r["pfl"], "profile": prof,
        })
    elev = np.array([i["elevation_deg"] for i in infos], dtype=float).reshape(-1, 2)
    mode = np.array([i["mode_code"] for i in infos], dtype=float)
    if len(infos) == 1:
        return np.asarray(L), infos[0], elev, mode
    return np.stack([np.ravel(row, order="F") for row in np.asarray(L)]), infos, elev, mode


def itm_p2p_mechanism_rev1(sim_array_list_bs, sim_pt, reliability, confidence, FreqMHz, Tpol, *, OnError="error",
                           climate_rule="endpoints", validity="error", terrain_source="auto", terrain_dir=None,
                           download=True, spacing_m=30):
    """Drop-in replacement for SEADLib ITMP2P_mechanism_rev4_embed_height (matlab_itm itm_p2p_mechanism_rev1).

    Returns (dBloss, prop_mode, elev_deg, err_msg): dBloss is
    N-by-numel(reliability); prop_mode has N ITM 1.2.2 codes; elev_deg is
    N-by-2; err_msg has N strings, empty for links that succeeded.
    """
    if OnError not in ("error", "nan"):
        raise ValueError('OnError must be "error" or "nan"')
    return itm_p2p_mechanism(sim_array_list_bs, sim_pt, reliability, confidence, FreqMHz, Tpol,
                             on_error="raise" if OnError == "error" else "nan", climate_rule=climate_rule,
                             validity=validity, terrain_source=terrain_source, terrain_dir=terrain_dir,
                             download=download, spacing_m=spacing_m)


@contextmanager
def _cache_gb(gb):
    old = os.environ.get("PYTHON_ITM_TILE_CACHE_GB")
    if gb is not None:
        os.environ["PYTHON_ITM_TILE_CACHE_GB"] = str(gb)
    try:
        yield
    finally:
        if gb is not None:
            if old is None:
                os.environ.pop("PYTHON_ITM_TILE_CACHE_GB", None)
            else:
                os.environ["PYTHON_ITM_TILE_CACHE_GB"] = old


def itm_terrain_profile_rev1(lat1_deg, lon1_deg, lat2_deg, lon2_deg, *, spacing_m=30, max_points=math.inf,
                             source="auto", terrain_dir=None, download=True, cache_gb=None):
    """ITM PFL profile(s) along the WGS84 geodesic (matlab_itm itm_terrain_profile_rev1).

    Returns (pfl, info): one path gives a PFL list and an info dict with
    distance_m, azimuth_deg, midpoint_deg, spacing_m, lat_deg, lon_deg,
    elevation_m, source_code, source_names, and tiles; several paths (vector
    inputs; scalars expand) give a list of PFLs and a list of dicts.
    """
    a = [np.atleast_1d(np.asarray(v, float)).ravel() for v in (lat1_deg, lon1_deg, lat2_deg, lon2_deg)]
    n = max(len(v) for v in a)
    a = [np.broadcast_to(v, (n,)) if len(v) == 1 else v for v in a]
    if any(len(v) != n for v in a):
        raise ItmError("itm:SizeMismatch", "inputs must be scalars or have one value per path")
    pfls, infos = [], []
    with _cache_gb(cache_gb):
        for k in range(n):
            pp = geodesic.profile_points(float(a[0][k]), float(a[1][k]), float(a[2][k]), float(a[3][k]),
                                         spacing_m=spacing_m, max_points=max_points)
            z, zi = terrain.elevation(pp.lat, pp.lon, source=source, terrain_dir=terrain_dir, download=download,
                                      return_info=True)
            m = len(z) - 1
            pfls.append([float(m), pp.distance_m / m] + [float(v) for v in z])
            infos.append({"distance_m": pp.distance_m, "azimuth_deg": pp.azimuth_deg,
                          "midpoint_deg": list(pp.midpoint_deg), "spacing_m": pp.distance_m / m, "lat_deg": pp.lat,
                          "lon_deg": pp.lon, "elevation_m": z, "source_code": zi["source_code"],
                          "source_names": zi["source_names"], "tiles": zi["tiles"]})
    if n == 1:
        return pfls[0], infos[0]
    return pfls, infos


def itm_terrain_elevation_rev1(lat_deg, lon_deg, *, source="auto", terrain_dir=None, download=True, cache_gb=None):
    """Terrain elevation at points (matlab_itm itm_terrain_elevation_rev1).

    Returns (z_m, info): z_m has the shape of lat_deg; info has
    source_code (same shape), source_names, and tiles.
    """
    lat = np.asarray(lat_deg, float)
    lon = np.asarray(lon_deg, float)
    if lat.shape != lon.shape:
        raise ItmError("itm:terrain:SizeMismatch", "lat_deg and lon_deg must be the same size")
    with _cache_gb(cache_gb):
        z, info = terrain.elevation(lat.ravel(), lon.ravel(), source=source, terrain_dir=terrain_dir,
                                    download=download, return_info=True)
    return z.reshape(lat.shape), {"source_code": info["source_code"].reshape(lat.shape),
                                  "source_names": info["source_names"], "tiles": info["tiles"]}


def itm_radio_climate_rev1(lat_deg, lon_deg):
    """ITU-R P.617 radio climate code (1-7) at points (matlab_itm itm_radio_climate_rev1).

    Returns (climate): same shape as the inputs.
    """
    return lookups.radio_climate(lat_deg, lon_deg)


def itm_surface_refractivity_rev1(lat_deg, lon_deg):
    """ITU-R P.452 sea-level refractivity N0 at points (matlab_itm itm_surface_refractivity_rev1).

    Returns (N_0): same shape as the inputs.
    """
    return lookups.surface_refractivity(lat_deg, lon_deg)


def itm_setup_rev1(*, cache_dir="", region=None, source="auto"):
    """Cache the ITU maps and the terrain tiles for an area (matlab_itm itm_setup_rev1).

    region: [lat_min, lat_max, lon_min, lon_max] in degrees.
    Returns (summary): a list of dicts, one per 1-degree tile, with south_lat,
    west_lon, usgs3dep_file, copernicus_file, copernicus90_file, and
    usgs3dep13_file ("" where not cached), like matlab_itm's table.
    """
    if cache_dir:
        os.environ["PYTHON_ITM_CACHE"] = str(cache_dir)
    lookups.load_maps()
    tdir = terrain.default_terrain_dir()
    print(f"ITU maps ready. Terrain cache: {tdir}")
    if region is None or len(region) == 0:
        return []
    r = [float(v) for v in region]
    if len(r) != 4 or r[0] >= r[1] or r[2] >= r[3] or r[0] < -90 or r[1] > 90:
        raise ItmError("itm:setup:Region", "region must be [lat_min lat_max lon_min lon_max] with min < max")
    lats = range(math.floor(r[0]), min(math.ceil(r[1]) - 1, 89) + 1)
    lons = sorted({(lo + 180) % 360 - 180 for lo in range(math.floor(r[2]), math.ceil(r[3]))})
    names = ["usgs3dep", "copernicus", "copernicus90", "usgs3dep13"]
    out = []
    for la in lats:
        for lo in lons:
            files = {n: "" for n in names}

            def get(s):
                p = terrain.get_tile(s, la, lo, tdir, True)
                files[s] = "" if p is None else str(p)
                return p

            if source != "auto":
                get(source)
            else:
                p = get("usgs3dep")
                if p is None or np.isnan(terrain._cache.get(p, tdir / "usgs3dep").z).any():
                    if get("copernicus") is None:
                        get("copernicus90")
            print(f"Tile ({la}, {lo}): {' + '.join(n for n in names if files[n]) or 'none'}")
            out.append({"south_lat": la, "west_lon": lo, "usgs3dep_file": files["usgs3dep"],
                        "copernicus_file": files["copernicus"], "copernicus90_file": files["copernicus90"],
                        "usgs3dep13_file": files["usgs3dep13"]})
    return out
