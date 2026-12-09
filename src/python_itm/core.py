"""Scalar port of the NTIA/ITS ITM v1.4 C++ (NTIA/itm, commit 62168e6).

One function per NTIA function, in the C++ order of operations. Follow the
floating-point rules in PLAN.md when editing: math (not numpy) for
elementary functions, ``x*x`` for C++ ``pow(x, 2)``, explicit loops for
sums, and C semantics for MIN, MAX, DIM, and fdim.

The helpers below give IEEE results where Python's math module would raise
(log of 0, division by 0, overflow), as the C++ does.
"""

from __future__ import annotations

import cmath
import math

import numpy as np

from .constants import (
    ERROR__EFFECTIVE_EARTH,
    ERROR__EPSILON,
    ERROR__FREQUENCY,
    ERROR__GROUND_IMPEDANCE,
    ERROR__INVALID_LOCATION,
    ERROR__INVALID_RADIO_CLIMATE,
    ERROR__INVALID_SITUATION,
    ERROR__INVALID_TIME,
    ERROR__MDVAR,
    ERROR__POLARIZATION,
    ERROR__REFRACTIVITY,
    ERROR__RX_TERMINAL_HEIGHT,
    ERROR__SIGMA,
    ERROR__SURFACE_REFRACTIVITY_LARGE,
    ERROR__SURFACE_REFRACTIVITY_SMALL,
    ERROR__TX_TERMINAL_HEIGHT,
    MODE__DIFFRACTION,
    MODE__LINE_OF_SIGHT,
    MODE__P2P,
    MODE__TROPOSCATTER,
    POLARIZATION__HORIZONTAL,
    POLARIZATION__VERTICAL,
    SITING_CRITERIA__CAREFUL,
    SITING_CRITERIA__RANDOM,
    SUCCESS,
    WARN__FREQUENCY,
    WARN__PATH_DISTANCE_TOO_BIG_1,
    WARN__PATH_DISTANCE_TOO_BIG_2,
    WARN__PATH_DISTANCE_TOO_SMALL_1,
    WARN__PATH_DISTANCE_TOO_SMALL_2,
    WARN__RX_HORIZON_ANGLE,
    WARN__RX_HORIZON_DISTANCE_1,
    WARN__RX_HORIZON_DISTANCE_2,
    WARN__RX_TERMINAL_HEIGHT,
    WARN__SURFACE_REFRACTIVITY,
    WARN__TX_HORIZON_ANGLE,
    WARN__TX_HORIZON_DISTANCE_1,
    WARN__TX_HORIZON_DISTANCE_2,
    WARN__TX_TERMINAL_HEIGHT,
)

PI = 3.1415926535897932384          # itm.h
SQRT2 = math.sqrt(2)                 # itm.h: sqrt(2)
A_0__METER = 6370e3                  # itm.h
A_9000__METER = 9000e3               # itm.h
THIRD = 1.0 / 3.0                    # itm.h

_INF = math.inf
_NAN = math.nan


# --- C semantics ----------------------------------------------------------

def MAX(x, y):
    """itm.h MAX macro: ((x) > (y)) ? (x) : (y)."""
    return x if x > y else y


def MIN(x, y):
    """itm.h MIN macro: ((x) < (y)) ? (x) : (y)."""
    return x if x < y else y


def DIM(x, y):
    """itm.h DIM macro: ((x) > (y)) ? (x - y) : (0). NaN in gives 0."""
    return x - y if x > y else 0.0


def fdim(x, y):
    """std::fdim: NaN in gives NaN out; otherwise max(x - y, +0)."""
    if x != x or y != y:
        return _NAN
    return x - y if x > y else 0.0


def div(a, b):
    """IEEE division: a / 0 gives +-inf or NaN, as in C."""
    try:
        return a / b
    except ZeroDivisionError:
        if a != a or a == 0.0:
            return _NAN
        return math.copysign(_INF, a) * math.copysign(1.0, b)


def log(x):
    try:
        return math.log(x)
    except ValueError:
        return -_INF if x == 0.0 else _NAN


def log10(x):
    try:
        return math.log10(x)
    except ValueError:
        return -_INF if x == 0.0 else _NAN


def sqrt(x):
    try:
        return math.sqrt(x)
    except ValueError:
        return _NAN


def exp(x):
    try:
        return math.exp(x)
    except OverflowError:
        return _INF


def pow_(x, p):
    """C pow for exponents other than 2 (translate pow(x, 2) as x*x)."""
    try:
        return math.pow(x, p)
    except OverflowError:
        return _INF
    except ValueError:
        return _INF if x == 0.0 else _NAN


def cdiv(a: complex, b: complex) -> complex:
    """complex<double> division (libgcc __divdc3 for finite inputs)."""
    return a / b


# --- ValidateInputs.cpp ---------------------------------------------------

def validate_inputs(h_tx__meter, h_rx__meter, climate, time, location, situation, N_0, f__mhz, pol, epsilon,
                    sigma, mdvar):
    """ValidateInputs.cpp. Returns (rtn, warnings)."""
    warnings = 0
    if h_tx__meter < 1.0 or h_tx__meter > 1000.0:
        warnings |= WARN__TX_TERMINAL_HEIGHT
    if h_tx__meter < 0.5 or h_tx__meter > 3000.0:
        return ERROR__TX_TERMINAL_HEIGHT, warnings
    if h_rx__meter < 1.0 or h_rx__meter > 1000.0:
        warnings |= WARN__RX_TERMINAL_HEIGHT
    if h_rx__meter < 0.5 or h_rx__meter > 3000.0:
        return ERROR__RX_TERMINAL_HEIGHT, warnings
    if climate not in (1, 2, 3, 4, 5, 6, 7):
        return ERROR__INVALID_RADIO_CLIMATE, warnings
    if N_0 < 250 or N_0 > 400:
        return ERROR__REFRACTIVITY, warnings
    if f__mhz < 40.0 or f__mhz > 10000.0:
        warnings |= WARN__FREQUENCY
    if f__mhz < 20 or f__mhz > 20000:
        return ERROR__FREQUENCY, warnings
    if pol != POLARIZATION__HORIZONTAL and pol != POLARIZATION__VERTICAL:
        return ERROR__POLARIZATION, warnings
    if epsilon < 1:
        return ERROR__EPSILON, warnings
    if sigma <= 0:
        return ERROR__SIGMA, warnings
    if (mdvar < 0) or (3 < mdvar < 10) or (13 < mdvar < 20) or (23 < mdvar < 30) or (mdvar > 33):
        return ERROR__MDVAR, warnings
    if situation <= 0 or situation >= 100:
        return ERROR__INVALID_SITUATION, warnings
    if time <= 0 or time >= 100:
        return ERROR__INVALID_TIME, warnings
    if location <= 0 or location >= 100:
        return ERROR__INVALID_LOCATION, warnings
    return SUCCESS, warnings


# --- InitializePointToPoint.cpp, InitializeArea.cpp ------------------------

def initialize_point_to_point(f__mhz, h_sys__meter, N_0, pol, epsilon, sigma):
    """InitializePointToPoint.cpp. Returns (Z_g, gamma_e, N_s)."""
    gamma_a = 157e-9
    if h_sys__meter == 0.0:
        N_s = N_0
    else:
        N_s = N_0 * exp(-h_sys__meter / 9460.0)
    gamma_e = gamma_a * (1.0 - 0.04665 * exp(N_s / 179.3))
    ep_r = complex(epsilon, div(18000 * sigma, f__mhz))
    Z_g = cmath.sqrt(complex(ep_r.real - 1.0, ep_r.imag))
    if pol == POLARIZATION__VERTICAL:
        Z_g = cdiv(Z_g, ep_r)
    return Z_g, gamma_e, N_s


def initialize_area(site_criteria, gamma_e, delta_h__meter, h__meter):
    """InitializeArea.cpp. Returns (h_e__meter, d_hzn__meter, theta_hzn)."""
    h_e = [0.0, 0.0]
    d_hzn = [0.0, 0.0]
    theta = [0.0, 0.0]
    for i in range(2):
        if site_criteria[i] == SITING_CRITERIA__RANDOM:
            h_e[i] = h__meter[i]
        else:
            B = 4.0 if site_criteria[i] == SITING_CRITERIA__CAREFUL else 9.0
            if h__meter[i] < 5.0:
                B = B * math.sin(0.1 * PI * h__meter[i])
            h_e[i] = h__meter[i] + (1.0 + B) * exp(-MIN(20.0, div(2.0 * h__meter[i], MAX(1e-3, delta_h__meter))))
        d_Ls__meter = sqrt(div(2.0 * h_e[i], gamma_e))
        H_3__meter = 5
        d_hzn[i] = d_Ls__meter * exp(-0.07 * sqrt(div(delta_h__meter, MAX(h_e[i], H_3__meter))))
        theta[i] = div(0.65 * delta_h__meter * (div(d_Ls__meter, d_hzn[i]) - 1.0) - 2.0 * h_e[i], d_Ls__meter)
    return h_e, d_hzn, theta


# --- Terrain: FindHorizons, ComputeDeltaH, LinearLeastSquaresFit, QuickPfl --

def find_horizons(pfl, a_e__meter, h__meter):
    """FindHorizons.cpp. Returns (theta_hzn, d_hzn__meter).

    Vectorized without changing a bit: d_tx and d_rx are running sums in
    the C++ order (np.add.accumulate adds strictly in sequence), every
    angle is the same IEEE expression elementwise, and the C++ loop's
    strict ">" keeps the first maximum, which np.argmax returns.
    pfl may be a list or a float64 numpy array (profile points finite,
    spacing > 0, as p2p's checks guarantee).
    """
    np_ = int(pfl[0])
    xi = float(pfl[1])
    d__meter = float(pfl[0]) * xi
    z_tx = float(pfl[2]) + h__meter[0]
    z_rx = float(pfl[np_ + 2]) + h__meter[1]
    two_ae = 2 * a_e__meter
    theta0 = div(z_rx - z_tx, d__meter) - div(d__meter, two_ae)
    theta1 = -div(z_rx - z_tx, d__meter) - div(d__meter, two_ae)
    d0 = d__meter
    d1 = d__meter
    if np_ > 1:
        steps = np.full(np_ - 1, xi)
        d_tx = np.add.accumulate(steps)                              # 0.0 + xi + xi + ...
        d_rx = np.add.accumulate(np.concatenate(([d__meter], -steps)))[1:]   # d - xi - xi ...
        z = np.asarray(pfl[3:np_ + 2], dtype=float)
        theta_tx = (z - z_tx) / d_tx - d_tx / two_ae
        theta_rx = -((z_rx - z) / d_rx) - d_rx / two_ae
        k = int(np.argmax(theta_tx))
        if theta_tx[k] > theta0:
            theta0 = float(theta_tx[k])
            d0 = float(d_tx[k])
        k = int(np.argmax(theta_rx))
        if theta_rx[k] > theta1:
            theta1 = float(theta_rx[k])
            d1 = float(d_rx[k])
    return [theta0, theta1], [d0, d1]


def linear_least_squares_fit(pfl, d_start, d_end):
    """LinearLeastSquaresFit.cpp. Returns (fit_y1, fit_y2)."""
    np_ = int(pfl[0])
    i_start = int(fdim(div(d_start, pfl[1]), 0.0))
    i_end = np_ - int(fdim(np_, div(d_end, pfl[1])))
    if i_end <= i_start:
        i_start = int(fdim(i_start, 1.0))
        i_end = np_ - int(fdim(np_, i_end + 1.0))
    x_length = float(i_end - i_start)
    mid_shifted_index = -0.5 * x_length
    mid_shifted_end = i_end + mid_shifted_index
    sum_y = 0.5 * (pfl[i_start + 2] + pfl[i_end + 2])
    scaled_sum_y = 0.5 * (pfl[i_start + 2] - pfl[i_end + 2]) * mid_shifted_index
    # C++: for (i = 2; i <= x_length; i++) { i_start++; mid++; sum += y; scaled += y * mid; }
    count = int(x_length) - 1 if x_length >= 2 else 0
    if count > 0:
        y = np.asarray(pfl[i_start + 3:i_start + 3 + count], dtype=float)
        # mid takes the values mid0 + 1, mid0 + 2, ...: half-integers, so mid0 + k is exact,
        # the same as repeated increments.
        mids = mid_shifted_index + np.arange(1, count + 1, dtype=float)
        sum_y = float(np.add.accumulate(np.concatenate(([sum_y], y)))[-1])
        scaled_sum_y = float(np.add.accumulate(np.concatenate(([scaled_sum_y], y * mids)))[-1])
    sum_y = div(sum_y, x_length)
    scaled_sum_y = div(scaled_sum_y * 12.0, (x_length * x_length + 2.0) * x_length)
    fit_y1 = sum_y - scaled_sum_y * mid_shifted_end
    fit_y2 = sum_y + scaled_sum_y * (np_ - mid_shifted_end)
    return fit_y1, fit_y2


def compute_delta_h(pfl, d_start__meter, d_end__meter):
    """ComputeDeltaH.cpp: terrain irregularity parameter, in meters."""
    np_ = int(pfl[0])
    x_start = div(d_start__meter, pfl[1])
    x_end = div(d_end__meter, pfl[1])
    if x_end - x_start < 2.0:
        return 0.0
    p10 = int(0.1 * (x_end - x_start + 8.0))
    p10 = MIN(MAX(4, p10), 25)
    n = 10 * p10 - 5
    p90 = n - p10
    np_s = float(n - 1)
    s = [0.0] * 247
    s[0] = np_s
    s[1] = 1.0
    x_end = (x_end - x_start) / np_s
    i = int(x_start)
    # C++: x_start -= float(i + 1.0). The cast to float is exact for i < 2**24,
    # so translate it without numpy.float32 (PLAN.md rule 3, RT-05).
    x_start -= float(i + 1)
    for j in range(n):
        while x_start > 0.0 and (i + 1) < np_:
            x_start -= 1.0
            i += 1
        s[j + 2] = pfl[i + 3] + (pfl[i + 3] - pfl[i + 2]) * x_start
        x_start += x_end
    fit_y1, fit_y2 = linear_least_squares_fit(s, 0.0, np_s)
    fit_y2 = (fit_y2 - fit_y1) / np_s
    # C++: for (j = 0; j < n; j++) { diffs[j] = s[j + 2] - fit_y1; fit_y1 += fit_y2; }
    # The line values are a running sum, so np.add.accumulate (strictly sequential)
    # gives the same bits.
    line = np.add.accumulate(np.concatenate(([fit_y1], np.full(n - 1, fit_y2))))
    diffs = np.asarray(s[2:n + 2]) - line
    # std::nth_element with std::greater gives the k-th largest value.
    asc = np.sort(diffs)
    q10 = float(asc[n - p10])
    q90 = float(asc[n - 1 - p90])
    delta_h_d__meter = q10 - q90
    return div(delta_h_d__meter, 1.0 - 0.8 * exp(-(d_end__meter - d_start__meter) / 50e3))


def quick_pfl(pfl, gamma_e, h__meter):
    """QuickPfl.cpp. Returns (theta_hzn, d_hzn__meter, h_e__meter, delta_h__meter, d__meter)."""
    return quick_pfl_ex(pfl, gamma_e, h__meter)[:5]


def quick_pfl_ex(pfl, gamma_e, h__meter):
    """QuickPfl.cpp, plus theta_geo: the horizon angles from the profile, before the
    smooth-earth replacement for paths well within line of sight (matlab_itm's
    elevation angles). Returns (theta_hzn, d_hzn, h_e, delta_h, d, theta_geo)."""
    d__meter = pfl[0] * pfl[1]
    np_ = int(pfl[0])
    a_e__meter = 1 / gamma_e
    theta_hzn, d_hzn = find_horizons(pfl, a_e__meter, h__meter)
    theta_geo = list(theta_hzn)
    d_start__meter = MIN(15.0 * h__meter[0], 0.1 * d_hzn[0])
    d_end__meter = d__meter - MIN(15.0 * h__meter[1], 0.1 * d_hzn[1])
    delta_h = compute_delta_h(pfl, d_start__meter, d_end__meter)
    h_e = [0.0, 0.0]
    if d_hzn[0] + d_hzn[1] > 1.5 * d__meter:
        fit_tx, fit_rx = linear_least_squares_fit(pfl, d_start__meter, d_end__meter)
        h_e[0] = h__meter[0] + fdim(pfl[2], fit_tx)
        h_e[1] = h__meter[1] + fdim(pfl[np_ + 2], fit_rx)
        for i in range(2):
            d_hzn[i] = sqrt(2.0 * h_e[i] * a_e__meter) * exp(-0.07 * sqrt(div(delta_h, MAX(h_e[i], 5.0))))
        combined = d_hzn[0] + d_hzn[1]
        if combined <= d__meter:
            t = div(d__meter, combined)
            q = t * t
            for i in range(2):
                h_e[i] = h_e[i] * q
                d_hzn[i] = sqrt(2.0 * h_e[i] * a_e__meter) * exp(-0.07 * sqrt(div(delta_h, MAX(h_e[i], 5.0))))
        for i in range(2):
            q = sqrt(2.0 * h_e[i] * a_e__meter)
            theta_hzn[i] = div(0.65 * delta_h * (div(q, d_hzn[i]) - 1.0) - 2.0 * h_e[i], q)
    else:
        fit_tx, _ = linear_least_squares_fit(pfl, d_start__meter, 0.9 * d_hzn[0])
        h_e[0] = h__meter[0] + fdim(pfl[2], fit_tx)
        _, fit_rx = linear_least_squares_fit(pfl, d__meter - 0.9 * d_hzn[1], d_end__meter)
        h_e[1] = h__meter[1] + fdim(pfl[np_ + 2], fit_rx)
    return theta_hzn, d_hzn, h_e, delta_h, d__meter, theta_geo


# --- Loss components ----------------------------------------------------------

def free_space_loss(d__meter, f__mhz):
    """FreeSpaceLoss.cpp."""
    return 32.45 + 20.0 * log10(f__mhz) + 20.0 * log10(d__meter / 1000.0)


def terrain_roughness(d__meter, delta_h__meter):
    """TerrainRoughness.cpp."""
    return delta_h__meter * (1.0 - 0.8 * exp(-d__meter / 50e3))


def sigma_h_function(delta_h__meter):
    """SigmaHFunction.cpp."""
    return 0.78 * delta_h__meter * exp(-0.5 * pow_(delta_h__meter, 0.25))


def fresnel_integral(v2):
    """FresnelIntegral.cpp."""
    if v2 < 5.76:
        return 6.02 + 9.11 * sqrt(v2) - 1.27 * v2
    return 12.953 + 10 * log10(v2)


def knife_edge_diffraction(d__meter, f__mhz, a_e__meter, theta_los, d_hzn__meter):
    """KnifeEdgeDiffraction.cpp."""
    d_ML = d_hzn__meter[0] + d_hzn__meter[1]
    theta_nlos = d__meter / a_e__meter - theta_los
    d_nlos = d__meter - d_ML
    t2 = theta_nlos * theta_nlos
    v_1 = div(0.0795775 * (f__mhz / 47.7) * t2 * d_hzn__meter[0] * d_nlos, d_nlos + d_hzn__meter[0])
    v_2 = div(0.0795775 * (f__mhz / 47.7) * t2 * d_hzn__meter[1] * d_nlos, d_nlos + d_hzn__meter[1])
    return fresnel_integral(v_1) + fresnel_integral(v_2)


def height_function(x__km, K):
    """SmoothEarthDiffraction.cpp: HeightFunction."""
    if x__km < 200.0:
        w = -log(K)
        if K < 1e-5 or x__km * pow_(w, 3) > 5495.0:
            result = -117.0
            if x__km > 1.0:
                result = 17.372 * log(x__km) + result
        else:
            result = div(2.5e-5 * (x__km * x__km), K) - 8.686 * w - 15.0
    else:
        result = 0.05751 * x__km - 4.343 * log(x__km)
        if x__km < 2000:
            w = 0.0134 * x__km * exp(-0.005 * x__km)
            result = (1.0 - w) * result + w * (17.372 * log(x__km) - 117.0)
    return result


def smooth_earth_diffraction(d__meter, f__mhz, a_e__meter, theta_los, d_hzn__meter, h_e__meter, Z_g):
    """SmoothEarthDiffraction.cpp."""
    theta_nlos = d__meter / a_e__meter - theta_los
    d_ML = d_hzn__meter[0] + d_hzn__meter[1]
    a = [div(d__meter - d_ML, d__meter / a_e__meter - theta_los),
         div(0.5 * (d_hzn__meter[0] * d_hzn__meter[0]), h_e__meter[0]),
         div(0.5 * (d_hzn__meter[1] * d_hzn__meter[1]), h_e__meter[1])]
    d_km = [(a[0] * theta_nlos) / 1000.0, d_hzn__meter[0] / 1000.0, d_hzn__meter[1] / 1000.0]
    absZ = abs(Z_g)
    f_m_third = pow_(f__mhz, -1.0 / 3.0)     # C++: pow(f__mhz, -THIRD), which expands to -1.0 / 3.0
    f_third = pow_(f__mhz, THIRD)
    C_0 = [0.0] * 3
    K = [0.0] * 3
    B_0 = [0.0] * 3
    for i in range(3):
        C_0[i] = pow_(div((4.0 / 3.0) * A_0__METER, a[i]), THIRD)
        K[i] = div(0.017778 * C_0[i] * f_m_third, absZ)
        B_0[i] = 1.607 - K[i]
    x1 = B_0[1] * (C_0[1] * C_0[1]) * f_third * d_km[1]
    x2 = B_0[2] * (C_0[2] * C_0[2]) * f_third * d_km[2]
    x0 = B_0[0] * (C_0[0] * C_0[0]) * f_third * d_km[0] + x1 + x2
    F0 = height_function(x1, K[1])
    F1 = height_function(x2, K[2])
    G_x = 0.05751 * x0 - 10.0 * log10(x0)
    return G_x - F0 - F1 - 20


def diffraction_loss(d__meter, d_hzn__meter, h_e__meter, Z_g, a_e__meter, delta_h__meter, h__meter, mode,
                     theta_los, d_sML__meter, f__mhz):
    """DiffractionLoss.cpp."""
    A_k = knife_edge_diffraction(d__meter, f__mhz, a_e__meter, theta_los, d_hzn__meter)
    A_se = smooth_earth_diffraction(d__meter, f__mhz, a_e__meter, theta_los, d_hzn__meter, h_e__meter, Z_g)
    delta_h_dsML = terrain_roughness(d_sML__meter, delta_h__meter)
    sigma_h_d = sigma_h_function(delta_h_dsML)
    A_fo = MIN(15.0, 5 * log10(1.0 + 1e-5 * h__meter[0] * h__meter[1] * f__mhz * sigma_h_d))
    delta_h_d = terrain_roughness(d__meter, delta_h__meter)
    q = h__meter[0] * h__meter[1]
    qk = h_e__meter[0] * h_e__meter[1] - q
    if mode == MODE__P2P:
        q += 10.0
    term1 = sqrt(1.0 + div(qk, q))
    d_ML = d_hzn__meter[0] + d_hzn__meter[1]
    q = (term1 + div(-theta_los * a_e__meter + d_ML, d__meter)) * MIN(delta_h_d * f__mhz / 47.7, 6283.2)
    w = div(25.1, 25.1 + sqrt(q))
    return w * A_se + (1.0 - w) * A_k + A_fo


def line_of_sight_loss(d__meter, h_e__meter, Z_g, delta_h__meter, M_d, A_d0, d_sML__meter, f__mhz):
    """LineOfSightLoss.cpp."""
    delta_h_d = terrain_roughness(d__meter, delta_h__meter)
    sigma_h_d = sigma_h_function(delta_h_d)
    wn = f__mhz / 47.7
    hsum = h_e__meter[0] + h_e__meter[1]
    sin_psi = div(hsum, sqrt(d__meter * d__meter + hsum * hsum))
    # complex<double>: (sin_psi - Z_g) / (sin_psi + Z_g) * exp(-MIN(...))
    num = complex(sin_psi - Z_g.real, 0.0 - Z_g.imag)
    den = complex(sin_psi + Z_g.real, 0.0 + Z_g.imag)
    R = cdiv(num, den)
    e = exp(-MIN(10.0, wn * sigma_h_d * sin_psi))
    R = complex(R.real * e, R.imag * e)
    q = R.real * R.real + R.imag * R.imag
    if q < 0.25 or q < sin_psi:
        s = sqrt(div(sin_psi, q))
        R = complex(R.real * s, R.imag * s)
    delta_phi = div(wn * 2.0 * h_e__meter[0] * h_e__meter[1], d__meter)
    if delta_phi > PI / 2.0:
        t = PI / 2.0
        delta_phi = PI - div(t * t, delta_phi)
    rr = complex(math.cos(delta_phi) + R.real, -math.sin(delta_phi) + R.imag)
    A_t = -10 * log10(rr.real * rr.real + rr.imag * rr.imag)
    A_d = M_d * d__meter + A_d0
    w = div(1, 1 + div(f__mhz * delta_h__meter, MAX(10e3, d_sML__meter)))
    return w * A_t + (1 - w) * A_d


def f_function(td):
    """TroposcatterLoss.cpp: FFunction."""
    a = (133.4, 104.6, 71.8)
    b = (0.332e-3, 0.212e-3, 0.157e-3)
    c = (-10, -2.5, 5)
    if td <= 10e3:
        i = 0
    elif td <= 70e3:
        i = 1
    else:
        i = 2
    return a[i] + b[i] * td + c[i] * log10(td)


def h0_curve(j, r):
    """H0Function.cpp: H0Curve."""
    a = (25.0, 80.0, 177.0, 395.0, 705.0)
    b = (24.0, 45.0, 68.0, 80.0, 105.0)
    inv = div(1.0, r)
    return 10 * log10(1 + a[j] * pow_(div(1, r), 4) + b[j] * (inv * inv))


def h0_function(r, eta_s):
    """H0Function.cpp."""
    eta_s = MIN(MAX(eta_s, 1), 5)
    i = int(eta_s)
    q = eta_s - i
    result = h0_curve(i - 1, r)
    if q != 0.0:
        result = (1.0 - q) * result + q * h0_curve(i, r)
    return result


def troposcatter_loss(d__meter, theta_hzn, d_hzn__meter, h_e__meter, a_e__meter, N_s, f__mhz, theta_los, h0):
    """TroposcatterLoss.cpp. Returns (A_scat__db, h0)."""
    wn = f__mhz / 47.7
    if h0 > 15.0:
        H_0 = h0
    else:
        ad = d_hzn__meter[0] - d_hzn__meter[1]
        rr = div(h_e__meter[1], h_e__meter[0])
        if ad < 0.0:
            ad = -ad
            rr = div(1.0, rr)
        theta = theta_hzn[0] + theta_hzn[1] + d__meter / a_e__meter
        r_1 = 2.0 * wn * theta * h_e__meter[0]
        r_2 = 2.0 * wn * theta * h_e__meter[1]
        if r_1 < 0.2 and r_2 < 0.2:
            return 1001, h0
        s = div(d__meter - ad, d__meter + ad)
        q = MIN(MAX(0.1, div(rr, s)), 10.0)
        s = MAX(0.1, s)
        h_0__meter = div((d__meter - ad) * (d__meter + ad) * theta * 0.25, d__meter)
        Z_0__meter = 1.7556e3
        Z_1__meter = 8.0e3
        eta_s = (h_0__meter / Z_0__meter) * (1.0 + (0.031 - N_s * 2.32e-3 + (N_s * N_s) * 5.67e-6)
                                             * exp(-pow_(MIN(1.7, h_0__meter / Z_1__meter), 6)))
        H_00 = (h0_function(r_1, eta_s) + h0_function(r_2, eta_s)) / 2
        Delta_H_0 = MIN(H_00, 6.0 * (0.6 - log10(MAX(eta_s, 1.0))) * log10(s) * log10(q))
        H_0 = H_00 + Delta_H_0
        H_0 = MAX(H_0, 0.0)
        if eta_s < 1.0:
            t = (1.0 + div(SQRT2, r_1)) * (1.0 + div(SQRT2, r_2))
            H_0 = eta_s * H_0 + (1.0 - eta_s) * 10 * log10(div(t * t * (r_1 + r_2), r_1 + r_2 + 2 * SQRT2))
        if H_0 > 15.0 and h0 >= 0.0:
            H_0 = h0
    h0 = H_0
    th = d__meter / a_e__meter - theta_los
    D_0__meter = 40e3
    H__meter = 47.7
    A = (f_function(th * d__meter) + 10 * log10(wn * H__meter * pow_(th, 4))
         - 0.1 * (N_s - 301.0) * exp(-th * d__meter / D_0__meter) + H_0)
    return A, h0


# --- LongleyRice.cpp ----------------------------------------------------------

def longley_rice(theta_hzn, f__mhz, Z_g, d_hzn__meter, h_e__meter, gamma_e, N_s, delta_h__meter, h__meter,
                 d__meter, mode):
    """LongleyRice.cpp. Returns (rtn, A_ref__db, warnings, propmode)."""
    return longley_rice_ex(theta_hzn, f__mhz, Z_g, d_hzn__meter, h_e__meter, gamma_e, N_s, delta_h__meter,
                           h__meter, d__meter, mode)[:4]


def longley_rice_ex(theta_hzn, f__mhz, Z_g, d_hzn__meter, h_e__meter, gamma_e, N_s, delta_h__meter, h__meter,
                    d__meter, mode):
    """LongleyRice.cpp, plus a flag: True when the reference attenuation is NaN
    before the final MAX (an out-of-domain smooth-earth term), which the C++
    MAX macro turns into 0 (matlab_itm's A_ref_undefined).
    Returns (rtn, A_ref__db, warnings, propmode, A_ref_undefined)."""
    warnings = 0
    a_e = 1 / gamma_e
    d_hzn_s = [sqrt(2.0 * h_e__meter[0] * a_e), sqrt(2.0 * h_e__meter[1] * a_e)]
    d_sML = d_hzn_s[0] + d_hzn_s[1]
    d_ML = d_hzn__meter[0] + d_hzn__meter[1]
    theta_los = -MAX(theta_hzn[0] + theta_hzn[1], -d_ML / a_e)

    if abs(theta_hzn[0]) > 200e-3:
        warnings |= WARN__TX_HORIZON_ANGLE
    if abs(theta_hzn[1]) > 200e-3:
        warnings |= WARN__RX_HORIZON_ANGLE
    if d_hzn__meter[0] < 0.1 * d_hzn_s[0]:
        warnings |= WARN__TX_HORIZON_DISTANCE_1
    if d_hzn__meter[1] < 0.1 * d_hzn_s[1]:
        warnings |= WARN__RX_HORIZON_DISTANCE_1
    if d_hzn__meter[0] > 3.0 * d_hzn_s[0]:
        warnings |= WARN__TX_HORIZON_DISTANCE_2
    if d_hzn__meter[1] > 3.0 * d_hzn_s[1]:
        warnings |= WARN__RX_HORIZON_DISTANCE_2

    if N_s < 150:
        return ERROR__SURFACE_REFRACTIVITY_SMALL, 0.0, warnings, 0, False
    if N_s > 400:
        return ERROR__SURFACE_REFRACTIVITY_LARGE, 0.0, warnings, 0, False
    if N_s < 250:
        warnings |= WARN__SURFACE_REFRACTIVITY
    if a_e < 4000000 or a_e > 13333333:
        return ERROR__EFFECTIVE_EARTH, 0.0, warnings, 0, False
    if Z_g.real <= abs(Z_g.imag):
        return ERROR__GROUND_IMPEDANCE, 0.0, warnings, 0, False

    ae2f = pow_(a_e * a_e / f__mhz, 1.0 / 3.0)
    d_3 = MAX(d_sML, d_ML + 5.0 * ae2f)
    d_4 = d_3 + 10.0 * ae2f
    A_3 = diffraction_loss(d_3, d_hzn__meter, h_e__meter, Z_g, a_e, delta_h__meter, h__meter, mode, theta_los,
                           d_sML, f__mhz)
    A_4 = diffraction_loss(d_4, d_hzn__meter, h_e__meter, Z_g, a_e, delta_h__meter, h__meter, mode, theta_los,
                           d_sML, f__mhz)
    M_d = div(A_4 - A_3, d_4 - d_3)
    A_d0 = A_3 - M_d * d_3

    d_min = abs(h_e__meter[0] - h_e__meter[1]) / 200e-3
    if d__meter < d_min:
        warnings |= WARN__PATH_DISTANCE_TOO_SMALL_1
    if d__meter < 1e3:
        warnings |= WARN__PATH_DISTANCE_TOO_SMALL_2
    if d__meter > 1000e3:
        warnings |= WARN__PATH_DISTANCE_TOO_BIG_1
    if d__meter > 2000e3:
        warnings |= WARN__PATH_DISTANCE_TOO_BIG_2

    if d__meter < d_sML:
        A_sML = d_sML * M_d + A_d0
        d_0 = 0.04 * f__mhz * h_e__meter[0] * h_e__meter[1]
        if A_d0 >= 0.0:
            d_0 = MIN(d_0, 0.5 * d_ML)
            d_1 = d_0 + 0.25 * (d_ML - d_0)
        else:
            d_1 = MAX(div(-A_d0, M_d), 0.25 * d_ML)
        A_1 = line_of_sight_loss(d_1, h_e__meter, Z_g, delta_h__meter, M_d, A_d0, d_sML, f__mhz)
        flag = False
        kHat_1 = 0.0
        kHat_2 = 0.0
        if d_0 < d_1:
            A_0 = line_of_sight_loss(d_0, h_e__meter, Z_g, delta_h__meter, M_d, A_d0, d_sML, f__mhz)
            q = log(div(d_sML, d_0))
            kHat_2 = MAX(0.0, div((d_sML - d_0) * (A_1 - A_0) - (d_1 - d_0) * (A_sML - A_0),
                                  (d_sML - d_0) * log(div(d_1, d_0)) - (d_1 - d_0) * q))
            flag = A_d0 > 0.0 or kHat_2 > 0.0
            if flag:
                kHat_1 = div(A_sML - A_0 - kHat_2 * q, d_sML - d_0)
                if kHat_1 < 0.0:
                    kHat_1 = 0.0
                    kHat_2 = div(DIM(A_sML, A_0), q)
                    if kHat_2 == 0.0:
                        kHat_1 = M_d
        if not flag:
            kHat_1 = div(DIM(A_sML, A_1), d_sML - d_1)
            kHat_2 = 0.0
            if kHat_1 == 0.0:
                kHat_1 = M_d
        A_o = A_sML - kHat_1 * d_sML - kHat_2 * log(d_sML)
        A_ref = A_o + kHat_1 * d__meter + kHat_2 * log(d__meter)
        propmode = MODE__LINE_OF_SIGHT
    else:
        d_5 = d_ML + 200e3
        d_6 = d_ML + 400e3
        h0 = -1
        A_6, h0 = troposcatter_loss(d_6, theta_hzn, d_hzn__meter, h_e__meter, a_e, N_s, f__mhz, theta_los, h0)
        A_5, h0 = troposcatter_loss(d_5, theta_hzn, d_hzn__meter, h_e__meter, a_e, N_s, f__mhz, theta_los, h0)
        if A_5 < 1000.0:
            M_s = (A_6 - A_5) / 200e3
            d_x = MAX(MAX(d_sML, d_ML + 1.088 * ae2f * log(f__mhz)), div(A_5 - A_d0 - M_s * d_5, M_d - M_s))
            A_s0 = (M_d - M_s) * d_x + A_d0
        else:
            M_s = M_d
            A_s0 = A_d0
            d_x = 10e6
        if d__meter > d_x:
            A_ref = M_s * d__meter + A_s0
            propmode = MODE__TROPOSCATTER
        else:
            A_ref = M_d * d__meter + A_d0
            propmode = MODE__DIFFRACTION
    undefined = A_ref != A_ref
    A_ref = MAX(A_ref, 0.0)
    return SUCCESS, A_ref, warnings, propmode, undefined
