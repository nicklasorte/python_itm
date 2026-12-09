"""ITM point-to-point mode (itm_p2p.cpp), and the array-friendly ``p2p`` call.

The four NTIA entry points keep NTIA's names and argument order. They return
an ``ItmResult`` and raise ``ItmError`` for every NTIA error return.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import core
from .constants import (
    ERROR__INVALID_CONFIDENCE,
    ERROR__INVALID_RELIABILITY,
    ERROR__INVALID_SITUATION,
    ERROR__INVALID_TIME,
    MODE__P2P,
    SUCCESS,
    SUCCESS_WITH_WARNINGS,
    WARN__A_REF_UNDEFINED,
    WARN__EXTREME_VARIABILITIES,
    WARN__TERRAIN_HEIGHTS,
)
from .errors import ItmError
from .validity import check as validity_check
from .variability import variability, variability_array


@dataclass
class IntermediateValues:
    """NTIA IntermediateValues (itm.h)."""

    theta_hzn: tuple            # terminal horizon angles, radians
    d_hzn__meter: tuple         # terminal horizon distances, m
    h_e__meter: tuple           # terminal effective heights, m
    N_s: float                  # surface refractivity, N-units
    delta_h__meter: float       # terrain irregularity parameter, m
    A_ref__db: float            # reference attenuation, dB
    A_fs__db: float             # free-space basic transmission loss, dB
    d__km: float                # path distance, km
    mode: int                   # 1 line of sight, 2 diffraction, 3 troposcatter


@dataclass
class ItmResult:
    """Result of one NTIA entry-point call."""

    A_db: float                 # basic transmission loss, dB
    warnings: int               # NTIA warning bits (see constants.describe_warnings)
    rtn: int                    # 0 SUCCESS or 1 SUCCESS_WITH_WARNINGS
    intermediate: IntermediateValues


def _check_finite(**values):
    for name, v in values.items():
        if not math.isfinite(v):
            raise ItmError("python:NonFiniteInput", f"{name} must be finite, got {v!r}")


def _as_pfl(pfl) -> list:
    """Check a PFL as matlab_itm validate_profile does (RT-15): integer np >= 1,
    spacing > 0, exactly np + 3 elements, all finite."""
    try:
        arr = np.asarray(pfl, dtype=float).ravel()
    except (TypeError, ValueError) as e:
        raise ItmError("python:BadProfile", f"pfl must be numbers: {e}") from None
    if arr.size < 3:
        raise ItmError("python:BadProfile", "pfl must be [np, xi_m, z_0, ..., z_np]")
    if not np.isfinite(arr).all():
        raise ItmError("python:NonFiniteInput", "pfl holds a NaN or infinite value")
    p = arr.tolist()
    if p[0] != int(p[0]) or p[0] < 1:
        raise ItmError("python:BadProfile", f"pfl[0] (the number of intervals) must be a whole number >= 1, got {p[0]!r}")
    if not p[1] > 0:
        raise ItmError("python:BadProfile", f"pfl[1] (the spacing, m) must be greater than 0, got {p[1]!r}")
    np_ = int(p[0])
    if len(p) != np_ + 3:
        raise ItmError("python:BadProfile", f"pfl declares {np_} intervals ({np_ + 1} elevations) but holds "
                       f"{len(p) - 2} elevations; use python_itm.make_pfl")
    return p


def _check_percentages(rel, conf, loc):
    """Percentage checks in NTIA's order (ValidateInputs: situation, time, location)."""
    for name, arr, code in (("confidence", conf, ERROR__INVALID_CONFIDENCE),
                            ("reliability", rel, ERROR__INVALID_RELIABILITY), ("location", loc, 1004)):
        if not np.all(np.isfinite(arr)):
            raise ItmError("python:NonFiniteInput", f"{name} holds a NaN or infinite value")
        if np.any((arr <= 0) | (arr >= 100)):
            raise ItmError(code)


def _extra_bits(undefined: bool, pfl=None) -> int:
    """matlab_itm's two extra flags (RT-21); not NTIA bits."""
    bits = WARN__A_REF_UNDEFINED if undefined else 0
    if pfl is not None:
        z = np.asarray(pfl[2:], dtype=float)
        if z.size and (z.min() < -500 or z.max() > 9000):
            bits |= WARN__TERRAIN_HEIGHTS
    return bits


@dataclass
class _Geometry:
    A_ref: float
    A_fs: float
    warnings: int
    h_e: list
    delta_h: float
    d: float
    iv: IntermediateValues
    theta_geo: list = None
    extra_bits: int = 0


def _p2p_geometry(h_tx, h_rx, pfl, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar, time, location, situation,
                  after_validate=None):
    """itm_p2p.cpp up to the Variability call. Raises ItmError on an error return.

    after_validate: called right after ValidateInputs passes, so array
    percentage checks keep NTIA's error order (RT-22)."""
    _check_finite(h_tx__meter=h_tx, h_rx__meter=h_rx, N_0=N_0, f__mhz=f_mhz, epsilon=epsilon, sigma=sigma)
    p = _as_pfl(pfl)
    rtn, warnings = core.validate_inputs(h_tx, h_rx, climate, time, location, situation, N_0, f_mhz, pol,
                                         epsilon, sigma, mdvar)
    if rtn != SUCCESS:
        raise ItmError(rtn, warnings=warnings)
    if after_validate is not None:
        after_validate()
    d__km = (p[0] * p[1]) / 1000
    np_ = int(p[0])
    p10 = int(0.1 * np_)
    # C++: h_sys = 0; for (i = p10; i <= np - p10; i++) h_sys += pfl[i + 2]; in that order.
    h_sys = float(np.add.accumulate(np.asarray(p[p10 + 2:np_ - p10 + 3], dtype=float))[-1])
    h_sys = h_sys / (np_ - 2 * p10 + 1)
    Z_g, gamma_e, N_s = core.initialize_point_to_point(f_mhz, h_sys, N_0, pol, epsilon, sigma)
    h = (h_tx, h_rx)
    theta_hzn, d_hzn, h_e, delta_h, d, theta_geo = core.quick_pfl_ex(p, gamma_e, h)
    rtn, A_ref, w, propmode, undefined = core.longley_rice_ex(theta_hzn, f_mhz, Z_g, d_hzn, h_e, gamma_e, N_s,
                                                              delta_h, h, d, MODE__P2P)
    warnings |= w
    if rtn != SUCCESS:
        raise ItmError(rtn, warnings=warnings)
    A_fs = core.free_space_loss(d, f_mhz)
    iv = IntermediateValues(tuple(theta_hzn), tuple(d_hzn), tuple(h_e), N_s, delta_h, A_ref, A_fs, d__km,
                            propmode)
    return _Geometry(A_ref, A_fs, warnings, h_e, delta_h, d, iv, theta_geo, _extra_bits(undefined, p))


def itm_p2p_tls_ex(h_tx__meter, h_rx__meter, pfl, climate, N_0, f__mhz, pol, epsilon, sigma, mdvar, time,
                   location, situation) -> ItmResult:
    """NTIA ITM_P2P_TLS_Ex: point-to-point mode, time/location/situation percentages.

    Args:
        h_tx__meter, h_rx__meter: structural antenna heights above ground, m (0.5 to 3000).
        pfl: terrain profile [np, xi_m, z_0, ..., z_np] from TX to RX, elevations in m.
        climate: radio climate 1-7. N_0: sea-level refractivity, N-units (250-400).
        f__mhz: frequency, MHz (20-20000). pol: 0 horizontal, 1 vertical.
        epsilon: relative permittivity. sigma: conductivity, S/m.
        mdvar: mode of variability (0-3, plus 10 and/or 20).
        time, location, situation: percentages, 0 < p < 100.
    """
    _check_finite(time=time, location=location, situation=situation)
    g = _p2p_geometry(h_tx__meter, h_rx__meter, pfl, int(climate), N_0, f__mhz, int(pol), epsilon, sigma,
                      int(mdvar), time, location, situation)
    V, w = variability(time, location, situation, g.h_e, g.delta_h, f__mhz, g.d, g.A_ref, int(climate),
                       int(mdvar))
    warnings = g.warnings | w
    return ItmResult(V + g.A_fs, warnings, SUCCESS_WITH_WARNINGS if warnings else SUCCESS, g.iv)


def itm_p2p_tls(*args) -> ItmResult:
    """NTIA ITM_P2P_TLS (same as itm_p2p_tls_ex; the result carries the intermediate values)."""
    return itm_p2p_tls_ex(*args)


def itm_p2p_cr_ex(h_tx__meter, h_rx__meter, pfl, climate, N_0, f__mhz, pol, epsilon, sigma, mdvar, confidence,
                  reliability) -> ItmResult:
    """NTIA ITM_P2P_CR_Ex: TLS with time = reliability, location = 50, situation = confidence."""
    try:
        return itm_p2p_tls_ex(h_tx__meter, h_rx__meter, pfl, climate, N_0, f__mhz, pol, epsilon, sigma, mdvar,
                              reliability, 50, confidence)
    except ItmError as e:
        remap = {ERROR__INVALID_TIME: ERROR__INVALID_RELIABILITY, ERROR__INVALID_SITUATION: ERROR__INVALID_CONFIDENCE}
        if e.code in remap:
            raise ItmError(remap[e.code], warnings=e.warnings) from None
        raise


def itm_p2p_cr(*args) -> ItmResult:
    """NTIA ITM_P2P_CR (same as itm_p2p_cr_ex)."""
    return itm_p2p_cr_ex(*args)


def make_pfl(elevations_m, spacing_m) -> list:
    """Build an ITM PFL profile from evenly spaced terrain elevations.

    Args:
        elevations_m: terrain elevations in meters, from the TX end to the RX
            end, evenly spaced, including both end points (at least 2).
        spacing_m: distance between neighboring points, meters.

    Returns:
        [np, spacing_m, z_0, ..., z_np], where np = len(elevations_m) - 1 is
        the number of intervals. The path length is np * spacing_m.
    """
    z = [float(v) for v in elevations_m]
    if len(z) < 2:
        raise ItmError("python:BadProfile", "a profile needs at least 2 elevations")
    if not spacing_m > 0:
        raise ItmError("python:BadProfile", "spacing_m must be greater than 0")
    return [float(len(z) - 1), float(spacing_m)] + z


def p2p(h_tx_m, h_rx_m, pfl, f_mhz, reliability, *, confidence=50.0, location=50.0, climate=5, N_0=301.0,
        polarization=1, epsilon=25.0, sigma=0.02, mdvar=13, validity="error", return_info=False):
    """Basic transmission loss for one terrain profile, for arrays of percentages.

    The link geometry is computed once; only the variability step runs per
    percentage. ``reliability`` (time %), ``confidence`` (situation %), and
    ``location`` broadcast together with numpy rules: a column of
    reliabilities and a row of confidences gives a reliability-by-confidence
    table.

    Args:
        h_tx_m, h_rx_m: antenna heights above ground, m (0.5 to 3000).
        pfl: terrain profile [np, xi_m, z_0, ..., z_np] from TX to RX, m.
        f_mhz: frequency, MHz (20 to 20000).
        reliability: time percentage(s), 0 < p < 100.
        confidence: situation percentage(s), 0 < p < 100. Default 50.
        location: location percentage(s). Default 50 (NTIA CR mode).
        climate: radio climate 1-7. Default 5, continental temperate.
        N_0: sea-level refractivity, N-units. Default 301.
        polarization: 0 horizontal, 1 vertical. Default 1.
        epsilon: relative permittivity. Default 25.
        sigma: conductivity, S/m. Default 0.02.
        mdvar: mode of variability. Default 13 (broadcast, no location variability).
        validity: "error" (default), "warn", or "off"; see python_itm.validity.
        return_info: also return a dict with the intermediate values and warnings.

    Returns:
        Loss in dB as a numpy array with the broadcast shape (a 0-d array for
        scalar inputs; use float() on it). With return_info, ``(loss, info)``.

    Raises:
        ItmError: for any NTIA error return, with the NTIA code.
    """
    rel, conf, loc = np.broadcast_arrays(np.asarray(reliability, float), np.asarray(confidence, float),
                                         np.asarray(location, float))
    g = _p2p_geometry(float(h_tx_m), float(h_rx_m), pfl, int(climate), float(N_0), float(f_mhz),
                      int(polarization), float(epsilon), float(sigma), int(mdvar), 50.0, 50.0, 50.0,
                      after_validate=lambda: _check_percentages(rel, conf, loc))
    V, extreme = variability_array(rel, loc, conf, g.h_e, g.delta_h, float(f_mhz), g.d, g.A_ref, int(climate),
                                   int(mdvar))
    loss = V + g.A_fs
    base = g.warnings | g.extra_bits
    warnings = np.where(extreme, base | WARN__EXTREME_VARIABILITIES, base)
    validity_check(warnings, g.iv.d__km, validity)
    if not return_info:
        return loss
    return loss, {"intermediate": g.iv, "warnings": warnings, "mode": g.iv.mode,
                  "A_ref_undefined": bool(g.extra_bits & WARN__A_REF_UNDEFINED)}
