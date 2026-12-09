"""ITM area mode (itm_area.cpp), and the array-friendly ``area`` call."""

from __future__ import annotations

import numpy as np

from . import core
from .constants import (
    ERROR__DELTA_H,
    ERROR__INVALID_CONFIDENCE,
    ERROR__INVALID_RELIABILITY,
    ERROR__INVALID_SITUATION,
    ERROR__INVALID_TIME,
    ERROR__PATH_DISTANCE,
    ERROR__RX_SITING_CRITERIA,
    ERROR__TX_SITING_CRITERIA,
    MODE__AREA,
    SUCCESS,
    SUCCESS_WITH_WARNINGS,
    WARN__EXTREME_VARIABILITIES,
)
from .errors import ItmError
from .p2p import IntermediateValues, ItmResult, _check_finite
from .validity import check as validity_check
from .variability import variability, variability_array


def _area_geometry(h_tx, h_rx, tx_site, rx_site, d_km, delta_h, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar,
                   time, location, situation):
    _check_finite(h_tx__meter=h_tx, h_rx__meter=h_rx, d__km=d_km, delta_h__meter=delta_h, N_0=N_0, f__mhz=f_mhz,
                  epsilon=epsilon, sigma=sigma)
    rtn, warnings = core.validate_inputs(h_tx, h_rx, climate, time, location, situation, N_0, f_mhz, pol,
                                         epsilon, sigma, mdvar)
    if rtn != SUCCESS:
        raise ItmError(rtn, warnings=warnings)
    if d_km <= 0:
        raise ItmError(ERROR__PATH_DISTANCE, warnings=warnings)
    if delta_h < 0:
        raise ItmError(ERROR__DELTA_H, warnings=warnings)
    if tx_site not in (0, 1, 2):
        raise ItmError(ERROR__TX_SITING_CRITERIA, warnings=warnings)
    if rx_site not in (0, 1, 2):
        raise ItmError(ERROR__RX_SITING_CRITERIA, warnings=warnings)
    h = (h_tx, h_rx)
    Z_g, gamma_e, N_s = core.initialize_point_to_point(f_mhz, 0.0, N_0, pol, epsilon, sigma)
    h_e, d_hzn, theta_hzn = core.initialize_area((tx_site, rx_site), gamma_e, delta_h, h)
    d = d_km * 1000
    rtn, A_ref, w, propmode = core.longley_rice(theta_hzn, f_mhz, Z_g, d_hzn, h_e, gamma_e, N_s, delta_h, h, d,
                                                MODE__AREA)
    warnings |= w
    if rtn != SUCCESS:
        raise ItmError(rtn, warnings=warnings)
    A_fs = core.free_space_loss(d, f_mhz)
    iv = IntermediateValues(tuple(theta_hzn), tuple(d_hzn), tuple(h_e), N_s, delta_h, A_ref, A_fs, d_km, propmode)
    return iv, h_e, d, warnings


def itm_area_tls_ex(h_tx__meter, h_rx__meter, tx_site_criteria, rx_site_criteria, d__km, delta_h__meter, climate,
                    N_0, f__mhz, pol, epsilon, sigma, mdvar, time, location, situation) -> ItmResult:
    """NTIA ITM_AREA_TLS_Ex: area mode, time/location/situation percentages.

    Siting criteria: 0 random, 1 careful, 2 very careful. d__km > 0.
    delta_h__meter: terrain irregularity (interdecile range of heights), m.
    Other arguments as in python_itm.p2p.itm_p2p_tls_ex.
    """
    _check_finite(time=time, location=location, situation=situation)
    iv, h_e, d, warnings = _area_geometry(h_tx__meter, h_rx__meter, int(tx_site_criteria), int(rx_site_criteria),
                                          d__km, delta_h__meter, int(climate), N_0, f__mhz, int(pol), epsilon,
                                          sigma, int(mdvar), time, location, situation)
    V, w = variability(time, location, situation, h_e, delta_h__meter, f__mhz, d, iv.A_ref__db, int(climate),
                       int(mdvar))
    warnings |= w
    return ItmResult(V + iv.A_fs__db, warnings, SUCCESS_WITH_WARNINGS if warnings else SUCCESS, iv)


def itm_area_tls(*args) -> ItmResult:
    """NTIA ITM_AREA_TLS (same as itm_area_tls_ex)."""
    return itm_area_tls_ex(*args)


def itm_area_cr_ex(h_tx__meter, h_rx__meter, tx_site_criteria, rx_site_criteria, d__km, delta_h__meter, climate,
                   N_0, f__mhz, pol, epsilon, sigma, mdvar, confidence, reliability) -> ItmResult:
    """NTIA ITM_AREA_CR_Ex: TLS with time = reliability, location = 50, situation = confidence."""
    try:
        return itm_area_tls_ex(h_tx__meter, h_rx__meter, tx_site_criteria, rx_site_criteria, d__km,
                               delta_h__meter, climate, N_0, f__mhz, pol, epsilon, sigma, mdvar, reliability, 50,
                               confidence)
    except ItmError as e:
        remap = {ERROR__INVALID_TIME: ERROR__INVALID_RELIABILITY, ERROR__INVALID_SITUATION: ERROR__INVALID_CONFIDENCE}
        if e.code in remap:
            raise ItmError(remap[e.code], warnings=e.warnings) from None
        raise


def itm_area_cr(*args) -> ItmResult:
    """NTIA ITM_AREA_CR (same as itm_area_cr_ex)."""
    return itm_area_cr_ex(*args)


def area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability, *, confidence=50.0, location=50.0, tx_siting=0,
         rx_siting=0, climate=5, N_0=301.0, polarization=1, epsilon=25.0, sigma=0.02, mdvar=3, validity="error",
         return_info=False):
    """Area-mode loss for one distance and terrain irregularity, for arrays of percentages.

    Defaults follow matlab_itm itm_area_rev1: mdvar 3 (broadcast, keeping
    location variability) and random siting at both ends.

    Args:
        h_tx_m, h_rx_m: antenna heights above ground, m (0.5 to 3000).
        d_km: path distance, km (> 0; 1 to 2000 for validity="error").
        delta_h_m: terrain irregularity, m. Typical: 0 water or very smooth
            plains, 30 smooth plains, 90 average terrain, 200 hills,
            500 mountains, 700 rugged mountains (NTIA Report 82-100).
        f_mhz: frequency, MHz. reliability: time percentage(s).
        confidence, location: percentages; broadcast with reliability.
        tx_siting, rx_siting: 0 random, 1 careful, 2 very careful.
        Other options as in python_itm.p2p.

    Returns:
        Loss in dB, numpy array with the broadcast shape. With return_info,
        ``(loss, info)``.
    """
    rel, conf, loc = np.broadcast_arrays(np.asarray(reliability, float), np.asarray(confidence, float),
                                         np.asarray(location, float))
    for name, arr, code in (("reliability", rel, ERROR__INVALID_RELIABILITY),
                            ("confidence", conf, ERROR__INVALID_CONFIDENCE), ("location", loc, 1004)):
        if not np.all(np.isfinite(arr)):
            raise ItmError("python:NonFiniteInput", f"{name} holds a NaN or infinite value")
        if np.any((arr <= 0) | (arr >= 100)):
            raise ItmError(code)
    iv, h_e, d, warnings = _area_geometry(float(h_tx_m), float(h_rx_m), int(tx_siting), int(rx_siting),
                                          float(d_km), float(delta_h_m), int(climate), float(N_0), float(f_mhz),
                                          int(polarization), float(epsilon), float(sigma), int(mdvar), 50.0, 50.0,
                                          50.0)
    V, extreme = variability_array(rel, loc, conf, h_e, float(delta_h_m), float(f_mhz), d, iv.A_ref__db,
                                   int(climate), int(mdvar))
    loss = V + iv.A_fs__db
    wb = np.where(extreme, warnings | WARN__EXTREME_VARIABILITIES, warnings)
    validity_check(wb, d_km, validity)
    if not return_info:
        return loss
    return loss, {"intermediate": iv, "warnings": wb, "mode": iv.mode}
