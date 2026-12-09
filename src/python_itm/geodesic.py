"""WGS84 geodesic profile points (port of matlab_itm itm_terrain_profile_rev1, geometry part).

Points are equally spaced along the geodesic from TX to RX, solved as the
direct problem from the TX along the initial azimuth, one path at a time,
as matlab_itm does. The last point is set exactly to the RX. Uses pyproj's
GeographicLib geodesics; they match MATLAB's distance and reckon to about
2e-12 degrees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .errors import ItmError

_GEOD = None


def _geod():
    global _GEOD
    if _GEOD is None:
        try:
            import pyproj
        except ImportError as e:  # pragma: no cover
            raise ItmError("python:MissingDependency",
                           'automatic terrain needs pyproj: pip install "python_itm[terrain]"') from e
        _GEOD = pyproj.Geod(ellps="WGS84")
    return _GEOD


@dataclass
class ProfilePoints:
    lat: np.ndarray            # degrees, TX to RX
    lon: np.ndarray            # degrees
    distance_m: float          # geodesic length
    azimuth_deg: float         # initial azimuth at the TX, degrees from north
    spacing_m: float           # distance between points
    midpoint_deg: tuple        # (lat, lon) of the geodesic midpoint


def inverse(lat1, lon1, lat2, lon2):
    """Geodesic distance (m) and initial azimuth (degrees) from point 1 to point 2."""
    az, _, d = _geod().inv(lon1, lat1, lon2, lat2)
    return float(d), float(az)


def profile_points(lat1, lon1, lat2, lon2, spacing_m=30.0, max_points=math.inf) -> ProfilePoints:
    """Equally spaced points on the geodesic, about spacing_m apart (at least 2)."""
    for v in (lat1, lat2):
        if not (math.isfinite(v) and abs(v) <= 90):
            raise ItmError("python:BadLatitude", "latitude must be -90 to 90 degrees")
    if not (math.isfinite(lon1) and math.isfinite(lon2)):
        raise ItmError("python:NonFiniteInput", "longitude must be finite")
    d, az = inverse(lat1, lon1, lat2, lon2)
    if d < 1:
        raise ItmError("terrain:ZeroDistance", f"TX and RX are {d:.3g} m apart; ITM needs distinct terminals")
    n = math.ceil(d / spacing_m) + 1
    if math.isfinite(max_points):
        n = min(n, math.floor(max_points))
    n = int(max(n, 2))
    step = d / (n - 1)
    s = np.arange(n) * step
    s = np.append(s, d / 2)
    lon, lat, _ = _geod().fwd(np.full(n + 1, float(lon1)), np.full(n + 1, float(lat1)), np.full(n + 1, az), s)
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    mid = (float(lat[-1]), float(lon[-1]))
    lat = lat[:-1]
    lon = lon[:-1]
    lat[-1] = lat2
    lon[-1] = lon2
    return ProfilePoints(lat, lon, d, az, step, mid)


def midpoint(lat1, lon1, lat2, lon2):
    """Geodesic midpoint (lat, lon) in degrees."""
    d, az = inverse(lat1, lon1, lat2, lon2)
    lon, lat, _ = _geod().fwd(lon1, lat1, az, d / 2)
    return float(lat), float(lon)
