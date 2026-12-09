"""Automatic path loss between locations (port of matlab_itm itm_pathloss_rev1).

``pathloss(tx, rx, f_mhz, reliability)`` finds the terrain profile, the radio
climate, and the surface refractivity for each link and runs ITM. Needs
pip install python_itm (pyproj, tifffile, imagecodecs).
"""

from __future__ import annotations

import math
import warnings as _warnings

import numpy as np

from . import geodesic, lookups, terrain
from .constants import WARN__A_REF_UNDEFINED, WARN__EXTREME_VARIABILITIES
from .errors import ItmError
from .p2p import _check_percentages, _p2p_geometry
from .validity import check as validity_check
from .variability import variability_array

MODE_NAMES = {1: "Line of Sight", 2: "Diffraction", 3: "Troposcatter"}


def _parse_polarization(p) -> int:
    if isinstance(p, str):
        if p.lower() in ("vertical", "v"):
            return 1
        if p.lower() in ("horizontal", "h"):
            return 0
    elif p in (0, 1):
        return int(p)
    raise ItmError("itm:InvalidPolarization", 'polarization must be "vertical", "horizontal", 1, or 0')


def _as_links(a, name):
    a = np.asarray(a, dtype=float)
    if a.ndim == 1:
        a = a[None, :]
    if a.ndim != 2 or a.shape[1] != 3 or a.shape[0] == 0:
        raise ItmError("itm:SizeMismatch", f"{name} must be [lat_deg, lon_deg, height_m] or an N-by-3 array")
    if not np.all(np.isfinite(a)):
        raise ItmError("python:NonFiniteInput", f"{name} holds a NaN or infinite value")
    if np.any(np.abs(a[:, 0]) > 90):
        raise ItmError("itm:InvalidLatitude", "latitude must be within -90 to 90 degrees")
    return a


def _per_link(v, n, name):
    """None, a scalar, or one value per link (matlab_itm expand) -> a list of n (RT-23)."""
    if v is None:
        return [None] * n
    a = np.ravel(np.asarray(v, dtype=float))
    if a.size == 1:
        return [float(a[0])] * n
    if a.size != n:
        raise ItmError("itm:SizeMismatch", f"{name} must be a scalar or have one value per link ({n})")
    return [float(x) for x in a]


def mode_code_122(d_m, d_hzn_m, propmode) -> int:
    """ITM 1.2.2 / SEADLib propagation mode code: 0 line of sight, 5 and 6 single
    horizon (diffraction, troposcatter), 9 and 10 double horizon."""
    q = math.trunc(d_m - d_hzn_m[0] - d_hzn_m[1])
    if q < 0:
        return 0
    return 4 + 4 * (q > 0) + 1 + (propmode == 3)


def pathloss(tx, rx, f_mhz, reliability, *, confidence=50.0, polarization="vertical", epsilon=25.0, sigma=0.02,
             mdvar=13, climate=None, climate_rule="midpoint", N_0=None, pfl=None, spacing_m=30.0,
             max_points=math.inf, terrain_source="auto", terrain_dir=None, download=True, validity="error",
             on_error="raise", return_info=False):
    """Basic transmission loss (dB) between locations, with terrain, climate, and N0 automatic.

    Args:
        tx, rx: [lat_deg, lon_deg, height_m] (height above ground), or N-by-3
            arrays for N links; one row broadcasts against N.
        f_mhz: frequency, MHz (20 to 20000).
        reliability: time percentage(s), 0 < p < 100, any shape.
        confidence: situation percentage(s); broadcasts with reliability.
        polarization: "vertical" (default), "horizontal", 1, or 0.
        epsilon, sigma, mdvar: ground permittivity (25), conductivity in
            S/m (0.02), mode of variability (13).
        climate: radio climate 1-7, or None to look it up (ITU-R P.617).
        climate_rule: "midpoint" (default; WInnForum: the path midpoint, or
            the lower terminal climate if the midpoint is over sea) or
            "endpoints" (the lower of the two terminal climates; SEADLib).
        N_0: sea-level refractivity, or None to look it up at the path
            midpoint (ITU-R P.452).
        pfl: supply a terrain profile (or a list of N) instead of reading tiles.
        spacing_m: profile point spacing (30 m, native 1" DEM resolution).
        terrain_source: "auto", "usgs3dep", "usgs3dep13", "copernicus", "copernicus90".
        validity: "error", "warn", or "off" (see python_itm.validity).
        on_error: "raise" (default) or "nan": a failed link becomes NaN and
            the reason is in info["errors"] (requires return_info to see it).
        return_info: also return a dict per link (one link) or a list of dicts.

    Returns:
        One link: loss with the broadcast shape of reliability and confidence.
        N links: an array of shape (N,) + that shape. With return_info,
        ``(loss, info)``. info holds the elevation angles (degrees, positive
        up, [TX, RX]), the ITM mode and the ITM 1.2.2 mode code, the warning
        bits, climate, N0, the midpoint, the profile, and its tiles.
    """
    if on_error not in ("raise", "nan"):
        raise ValueError('on_error must be "raise" or "nan"')
    if climate_rule not in ("midpoint", "endpoints"):
        raise ValueError('climate_rule must be "midpoint" or "endpoints"')
    txa, rxa = _as_links(tx, "tx"), _as_links(rx, "rx")
    n = max(len(txa), len(rxa))
    if len(txa) not in (1, n) or len(rxa) not in (1, n):
        raise ItmError("itm:SizeMismatch", "tx and rx must have the same number of rows, or one row")
    txa = np.broadcast_to(txa, (n, 3))
    rxa = np.broadcast_to(rxa, (n, 3))
    pol = _parse_polarization(polarization)
    climates = _per_link(climate, n, "climate")
    n0s = _per_link(N_0, n, "N_0")
    rel, conf = np.broadcast_arrays(np.asarray(reliability, float), np.asarray(confidence, float))
    shape = rel.shape
    if pfl is not None:
        pfls = [pfl] if (n == 1 and not isinstance(pfl[0], (list, tuple, np.ndarray))) else list(pfl)
        if len(pfls) != n:
            raise ItmError("itm:SizeMismatch", f"pfl must be one profile or a list of {n} profiles")

    loss = np.full((n,) + shape, np.nan)
    infos, errors = [], [None] * n
    wbits_all, d_all = [], []
    for k in range(n):
        try:
            info = _one_link(txa[k], rxa[k], float(f_mhz), rel, conf, pol, float(epsilon), float(sigma), int(mdvar),
                             climates[k], climate_rule, n0s[k], None if pfl is None else pfls[k], spacing_m, max_points,
                             terrain_source, terrain_dir, download)
        except ItmError as e:
            if on_error == "raise":
                if n == 1:
                    raise
                raise ItmError(e.code, str(e).split(": ", 1)[-1], warnings=e.warnings, link=k) from e
            errors[k] = f"{e.code}: {e}"
            infos.append(None)
            continue
        loss[k] = info.pop("_loss")
        wbits_all.append(info["warnings"])
        d_all.append(np.full(np.shape(info["warnings"]), info["d_km"]))
        infos.append(info)
    if wbits_all:
        validity_check(np.concatenate([np.ravel(w) for w in wbits_all]),
                       np.concatenate([np.ravel(d) for d in d_all]), validity)
    if on_error == "nan" and any(errors):
        bad = [k for k, e in enumerate(errors) if e]
        _warnings.warn(f"{len(bad)} of {n} links failed and are NaN; first: link {bad[0]}: {errors[bad[0]]}",
                       stacklevel=2)
    out = loss[0] if n == 1 else loss
    if not return_info:
        return out
    if n == 1:
        info = infos[0] if infos[0] is not None else {}
        info["error"] = errors[0]
        return out, info
    return out, {"links": infos, "errors": errors}


def _one_link(tx, rx, f_mhz, rel, conf, pol, epsilon, sigma, mdvar, climate, climate_rule, N_0, pfl, spacing_m,
              max_points, terrain_source, terrain_dir, download):
    profile = None
    if pfl is None:
        pp = geodesic.profile_points(float(tx[0]), float(tx[1]), float(rx[0]), float(rx[1]), spacing_m=spacing_m,
                                     max_points=max_points)
        z, zinfo = terrain.elevation(pp.lat, pp.lon, source=terrain_source, terrain_dir=terrain_dir,
                                     download=download, return_info=True)
        n_int = len(z) - 1
        pfl = [float(n_int), pp.distance_m / n_int] + [float(v) for v in z]
        lat_mid, lon_mid = pp.midpoint_deg
        profile = {"distance_m": pp.distance_m, "azimuth_deg": pp.azimuth_deg, "spacing_m": pp.spacing_m,
                   "lat_deg": pp.lat, "lon_deg": pp.lon, "elevation_m": z, "source_code": zinfo["source_code"],
                   "source_names": zinfo["source_names"], "tiles": zinfo["tiles"]}
    else:
        lat_mid, lon_mid = geodesic.midpoint(float(tx[0]), float(tx[1]), float(rx[0]), float(rx[1]))
    if climate is None and climate_rule == "endpoints":
        clim = min(int(lookups.radio_climate(tx[0], tx[1])), int(lookups.radio_climate(rx[0], rx[1])))
        clim_src = "ITU-R P.617 (lower terminal climate)"
    elif climate is None:
        clim = int(lookups.radio_climate(lat_mid, lon_mid))
        if clim == 7:
            clim = min(int(lookups.radio_climate(tx[0], tx[1])), int(lookups.radio_climate(rx[0], rx[1])))
        clim_src = "ITU-R P.617 (path midpoint)"
    else:
        clim, clim_src = int(climate), "user"   # per-link value from _per_link
    if N_0 is None:
        n0 = float(lookups.surface_refractivity(lat_mid, lon_mid))
        n0_src = "ITU-R P.452 N050 (path midpoint)"
    else:
        n0, n0_src = float(N_0), "user"
    g = _p2p_geometry(float(tx[2]), float(rx[2]), pfl, clim, n0, f_mhz, pol, epsilon, sigma, mdvar, 50.0, 50.0,
                      50.0, after_validate=lambda: _check_percentages(rel, conf, 50.0))
    V, extreme = variability_array(rel, 50.0, conf, g.h_e, g.delta_h, f_mhz, g.d, g.A_ref, clim, mdvar)
    L = V + g.A_fs
    if not np.all(np.isfinite(L)):
        raise ItmError("itm:NonFiniteLoss", "ITM returned a non-finite loss; check the inputs and profile")
    base = g.warnings | g.extra_bits
    wb = np.where(extreme, base | WARN__EXTREME_VARIABILITIES, base)
    iv = g.iv
    return {
        "_loss": L,
        "A_fs_db": iv.A_fs__db, "A_ref_db": iv.A_ref__db, "d_km": iv.d__km, "delta_h_m": iv.delta_h__meter,
        "d_hzn_m": iv.d_hzn__meter, "h_e_m": iv.h_e__meter, "theta_hzn_rad": iv.theta_hzn,
        "elevation_deg": tuple(math.degrees(t) for t in g.theta_geo), "N_s": iv.N_s, "mode": iv.mode,
        "mode_name": MODE_NAMES.get(iv.mode, ""), "mode_code": mode_code_122(g.d, iv.d_hzn__meter, iv.mode),
        "warnings": wb, "climate": clim, "climate_source": clim_src, "N_0": n0, "N_0_source": n0_src,
        "midpoint_deg": (lat_mid, lon_mid), "pfl": pfl, "profile": profile, "intermediate": iv,
        "A_ref_undefined": bool(g.extra_bits & WARN__A_REF_UNDEFINED),
    }
