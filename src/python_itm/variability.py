"""Variability.cpp and InverseComplementaryCumulativeDistributionFunction.cpp.

``variability`` is the scalar port, in the C++ order of operations.
``variability_array`` is the same computation over numpy arrays of time,
location, and situation percentages (broadcast together), so that many
reliabilities and confidences cost about one geometry pass. The array form
matches the scalar form to about 1e-12 dB (numpy's exp, log, and sqrt can
differ from the C library in the last bit).
"""

from __future__ import annotations

import math

import numpy as np

from .constants import (
    MDVAR__ACCIDENTAL_MODE,
    MDVAR__MOBILE_MODE,
    MDVAR__SINGLE_MESSAGE_MODE,
    WARN__EXTREME_VARIABILITIES,
)
from .core import A_9000__METER, THIRD, div, exp, log, pow_, sqrt, terrain_roughness

ALL_YEAR = (
    (-9.67, -0.62, 1.26, -9.21, -0.62, -0.39, 3.15),
    (12.7, 9.19, 15.5, 9.05, 9.19, 2.86, 857.9),
    (144.9e3, 228.9e3, 262.6e3, 84.1e3, 228.9e3, 141.7e3, 2222.e3),
    (190.3e3, 205.2e3, 185.2e3, 101.1e3, 205.2e3, 315.9e3, 164.8e3),
    (133.8e3, 143.6e3, 99.8e3, 98.6e3, 143.6e3, 167.4e3, 116.3e3),
)
BSM1 = (2.13, 2.66, 6.11, 1.98, 2.68, 6.86, 8.51)
BSM2 = (159.5, 7.67, 6.65, 13.11, 7.16, 10.38, 169.8)
XSM1 = (762.2e3, 100.4e3, 138.2e3, 139.1e3, 93.7e3, 187.8e3, 609.8e3)
XSM2 = (123.6e3, 172.5e3, 242.2e3, 132.7e3, 186.8e3, 169.6e3, 119.9e3)
XSM3 = (94.5e3, 136.4e3, 178.6e3, 193.5e3, 133.5e3, 108.9e3, 106.6e3)
BSP1 = (2.11, 6.87, 10.08, 3.68, 4.75, 8.58, 8.43)
BSP2 = (102.3, 15.53, 9.60, 159.3, 8.12, 13.97, 8.19)
XSP1 = (636.9e3, 138.7e3, 165.3e3, 464.4e3, 93.2e3, 216.0e3, 136.2e3)
XSP2 = (134.8e3, 143.7e3, 225.7e3, 93.1e3, 135.9e3, 152.0e3, 188.5e3)
XSP3 = (95.6e3, 98.6e3, 129.7e3, 94.2e3, 113.4e3, 122.7e3, 122.9e3)
C_D = (1.224, 0.801, 1.380, 1.000, 1.224, 1.518, 1.518)
Z_D = (1.282, 2.161, 1.282, 20.0, 1.282, 1.282, 1.282)
BFM1 = (1.0, 1.0, 1.0, 1.0, 0.92, 1.0, 1.0)
BFM2 = (0.0, 0.0, 0.0, 0.0, 0.25, 0.0, 0.0)
BFM3 = (0.0, 0.0, 0.0, 0.0, 1.77, 0.0, 0.0)
BFP1 = (1.0, 0.93, 1.0, 0.93, 0.93, 1.0, 1.0)
BFP2 = (0.0, 0.31, 0.0, 0.19, 0.31, 0.0, 0.0)
BFP3 = (0.0, 2.00, 0.0, 1.79, 2.00, 0.0, 0.0)

_C0, _C1, _C2 = 2.515516, 0.802853, 0.010328
_D1, _D2, _D3 = 1.432788, 0.189269, 0.001308


def inv_ccdf(q):
    """InverseComplementaryCumulativeDistributionFunction.cpp (scalar)."""
    x = q
    if q > 0.5:
        x = 1.0 - x
    T_x = sqrt(-2.0 * log(x))
    zeta_x = div((_C2 * T_x + _C1) * T_x + _C0, ((_D3 * T_x + _D2) * T_x + _D1) * T_x + 1.0)
    Q_q = T_x - zeta_x
    if q > 0.5:
        Q_q = -Q_q
    return Q_q


def curve(c1, c2, x1, x2, x3, d_e__meter):
    """Variability.cpp: Curve."""
    t = (d_e__meter - x2) / x3
    u = d_e__meter / x1
    return (c1 + c2 / (1.0 + t * t)) * (u * u) / (1.0 + (u * u))


def _geometry_terms(h_e, delta_h, f_mhz, d_m, climate, mdvar):
    """The parts of Variability that don't depend on the percentages."""
    ci = climate - 1
    wn = f_mhz / 47.7
    d_ex = (sqrt(2 * A_9000__METER * h_e[0]) + sqrt(2 * A_9000__METER * h_e[1])
            + pow_(div(575.7e12, wn), THIRD))
    if d_m < d_ex:
        d_e = div(130e3 * d_m, d_ex)
    else:
        d_e = 130e3 + d_m - d_ex
    mdv = mdvar
    plus20 = mdv >= 20
    if plus20:
        mdv -= 20
    sigma_S = 0.0 if plus20 else 5.0 + 3.0 * exp(-d_e / 100e3)
    plus10 = mdv >= 10
    if plus10:
        mdv -= 10
    V_med = curve(ALL_YEAR[0][ci], ALL_YEAR[1][ci], ALL_YEAR[2][ci], ALL_YEAR[3][ci], ALL_YEAR[4][ci], d_e)
    if plus10:
        sigma_L = 0.0
    else:
        dhd = terrain_roughness(d_m, delta_h)
        sigma_L = div(10.0 * wn * dhd, wn * dhd + 13.0)
    q = log(0.133 * wn)
    tm = BFM3[ci] * q
    tp = BFP3[ci] * q
    g_minus = BFM1[ci] + BFM2[ci] / (tm * tm + 1.0)
    g_plus = BFP1[ci] + BFP2[ci] / (tp * tp + 1.0)
    sT_minus = curve(BSM1[ci], BSM2[ci], XSM1[ci], XSM2[ci], XSM3[ci], d_e) * g_minus
    sT_plus = curve(BSP1[ci], BSP2[ci], XSP1[ci], XSP2[ci], XSP3[ci], d_e) * g_plus
    sigma_TD = C_D[ci] * sT_plus
    tgtd = (sT_plus - sigma_TD) * Z_D[ci]
    return dict(ci=ci, mdv=mdv, sigma_S=sigma_S, V_med=V_med, sigma_L=sigma_L, sT_minus=sT_minus,
                sT_plus=sT_plus, sigma_TD=sigma_TD, tgtd=tgtd)


def variability(time, location, situation, h_e, delta_h, f_mhz, d_m, A_ref, climate, mdvar):
    """Variability.cpp (scalar). Returns (loss_db_minus_free_space, warnings)."""
    warnings = 0
    z_T = inv_ccdf(time / 100)
    z_L = inv_ccdf(location / 100)
    z_S = inv_ccdf(situation / 100)
    g = _geometry_terms(h_e, delta_h, f_mhz, d_m, climate, mdvar)
    mdv = g["mdv"]
    if mdv == MDVAR__SINGLE_MESSAGE_MODE:
        z_T = z_S
        z_L = z_S
    elif mdv == MDVAR__ACCIDENTAL_MODE:
        z_L = z_S
    elif mdv == MDVAR__MOBILE_MODE:
        z_L = z_T
    if abs(z_T) > 3.10 or abs(z_L) > 3.10 or abs(z_S) > 3.10:
        warnings |= WARN__EXTREME_VARIABILITIES
    sigma_L = g["sigma_L"]
    Y_L = sigma_L * z_L
    if z_T < 0.0:
        sigma_T = g["sT_minus"]
    elif z_T <= Z_D[g["ci"]]:
        sigma_T = g["sT_plus"]
    else:
        sigma_T = g["sigma_TD"] + g["tgtd"] / z_T
    Y_T = sigma_T * z_T
    sigma_S = g["sigma_S"]
    Y_S_temp = sigma_S * sigma_S + (Y_T * Y_T) / (7.8 + z_S * z_S) + (Y_L * Y_L) / (24.0 + z_S * z_S)
    if mdv == MDVAR__SINGLE_MESSAGE_MODE:
        Y_R = 0.0
        Y_S = sqrt(sigma_T * sigma_T + sigma_L * sigma_L + Y_S_temp) * z_S
    elif mdv == MDVAR__ACCIDENTAL_MODE:
        Y_R = Y_T
        Y_S = sqrt(sigma_L * sigma_L + Y_S_temp) * z_S
    elif mdv == MDVAR__MOBILE_MODE:
        Y_R = sqrt(sigma_T * sigma_T + sigma_L * sigma_L) * z_T
        Y_S = sqrt(Y_S_temp) * z_S
    else:
        Y_R = Y_T + Y_L
        Y_S = sqrt(Y_S_temp) * z_S
    result = A_ref - g["V_med"] - Y_R - Y_S
    if result < 0.0:
        result = result * (29.0 - result) / (29.0 - 10.0 * result)
    return result, warnings


def _inv_ccdf_array(q):
    q = np.asarray(q, dtype=float)
    x = np.where(q > 0.5, 1.0 - q, q)
    # libm log per element, as the C++ calls it: numpy's SIMD log differs from
    # libm in the last bit for about 1 value in 2,000 (more on AVX-512 CPUs).
    # np.sqrt is IEEE correctly rounded, so it matches std::sqrt.
    # Broadcast grids repeat values, so take the log of each distinct value once.
    u, inv = np.unique(x.ravel(), return_inverse=True)
    logu = np.array([math.log(v) if v > 0.0 else (-math.inf if v == 0.0 else math.nan) for v in u], dtype=float)
    logx = logu[np.ravel(inv)].reshape(x.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        T = np.sqrt(-2.0 * logx)
    zeta = ((_C2 * T + _C1) * T + _C0) / (((_D3 * T + _D2) * T + _D1) * T + 1.0)
    Q = T - zeta
    return np.where(q > 0.5, -Q, Q)


def variability_array(time, location, situation, h_e, delta_h, f_mhz, d_m, A_ref, climate, mdvar):
    """Variability over arrays of time, location, and situation percentages.

    The three percentage arguments broadcast together. Returns
    ``(values, extreme)``: the loss minus free-space loss for each element,
    and a boolean array, True where NTIA would set WARN__EXTREME_VARIABILITIES.
    """
    t, l, s = np.broadcast_arrays(np.asarray(time, float), np.asarray(location, float),
                                  np.asarray(situation, float))
    z_T = _inv_ccdf_array(t / 100)
    z_L = _inv_ccdf_array(l / 100)
    z_S = _inv_ccdf_array(s / 100)
    g = _geometry_terms(h_e, delta_h, f_mhz, d_m, climate, mdvar)
    mdv = g["mdv"]
    if mdv == MDVAR__SINGLE_MESSAGE_MODE:
        z_T = z_S
        z_L = z_S
    elif mdv == MDVAR__ACCIDENTAL_MODE:
        z_L = z_S
    elif mdv == MDVAR__MOBILE_MODE:
        z_L = z_T
    extreme = (np.abs(z_T) > 3.10) | (np.abs(z_L) > 3.10) | (np.abs(z_S) > 3.10)
    sigma_L = g["sigma_L"]
    Y_L = sigma_L * z_L
    with np.errstate(divide="ignore", invalid="ignore"):
        sigma_T = np.where(z_T < 0.0, g["sT_minus"],
                           np.where(z_T <= Z_D[g["ci"]], g["sT_plus"], g["sigma_TD"] + g["tgtd"] / z_T))
    Y_T = sigma_T * z_T
    sigma_S = g["sigma_S"]
    Y_S_temp = sigma_S * sigma_S + (Y_T * Y_T) / (7.8 + z_S * z_S) + (Y_L * Y_L) / (24.0 + z_S * z_S)
    if mdv == MDVAR__SINGLE_MESSAGE_MODE:
        Y_R = np.zeros_like(z_S)
        Y_S = np.sqrt(sigma_T * sigma_T + sigma_L * sigma_L + Y_S_temp) * z_S
    elif mdv == MDVAR__ACCIDENTAL_MODE:
        Y_R = Y_T
        Y_S = np.sqrt(sigma_L * sigma_L + Y_S_temp) * z_S
    elif mdv == MDVAR__MOBILE_MODE:
        Y_R = np.sqrt(sigma_T * sigma_T + sigma_L * sigma_L) * z_T
        Y_S = np.sqrt(Y_S_temp) * z_S
    else:
        Y_R = Y_T + Y_L
        Y_S = np.sqrt(Y_S_temp) * z_S
    result = A_ref - g["V_med"] - Y_R - Y_S
    result = np.where(result < 0.0, result * (29.0 - result) / (29.0 - 10.0 * result), result)
    return result, extreme
