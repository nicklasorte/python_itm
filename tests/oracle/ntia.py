"""ctypes wrapper for the NTIA/ITS C++ ITM, used only as a test oracle.

Build the library first with ``tests/oracle/build.sh``. Each function returns
``(rtn, A_db, warnings, iv)`` exactly as the C++ does, where ``iv`` is a dict
of the IntermediateValues struct. Nothing here raises on an ITM error code.
"""

from __future__ import annotations

import ctypes
import platform
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"


class IntermediateValues(ctypes.Structure):
    _fields_ = [
        ("theta_hzn", ctypes.c_double * 2),
        ("d_hzn__meter", ctypes.c_double * 2),
        ("h_e__meter", ctypes.c_double * 2),
        ("N_s", ctypes.c_double),
        ("delta_h__meter", ctypes.c_double),
        ("A_ref__db", ctypes.c_double),
        ("A_fs__db", ctypes.c_double),
        ("d__km", ctypes.c_double),
        ("mode", ctypes.c_int),
    ]


def library_path() -> Path:
    name = {"Darwin": "libitm.dylib", "Windows": "itm.dll"}.get(platform.system(), "libitm.so")
    return BUILD / name


_lib = None


def load():
    """Load the compiled library, or raise FileNotFoundError."""
    global _lib
    if _lib is None:
        path = library_path()
        if not path.exists():
            raise FileNotFoundError(f"{path} not found; run tests/oracle/build.sh")
        lib = ctypes.CDLL(str(path))
        d, i, pd, pl = ctypes.c_double, ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_long)
        piv = ctypes.POINTER(IntermediateValues)
        lib.ITM_P2P_TLS_Ex.argtypes = [d, d, pd, i, d, d, i, d, d, i, d, d, d, pd, pl, piv]
        lib.ITM_P2P_CR_Ex.argtypes = [d, d, pd, i, d, d, i, d, d, i, d, d, pd, pl, piv]
        lib.ITM_AREA_TLS_Ex.argtypes = [d, d, i, i, d, d, i, d, d, i, d, d, i, d, d, d, pd, pl, piv]
        lib.ITM_AREA_CR_Ex.argtypes = [d, d, i, i, d, d, i, d, d, i, d, d, i, d, d, pd, pl, piv]
        for f in (lib.ITM_P2P_TLS_Ex, lib.ITM_P2P_CR_Ex, lib.ITM_AREA_TLS_Ex, lib.ITM_AREA_CR_Ex):
            f.restype = ctypes.c_int
        _lib = lib
    return _lib


def _iv_dict(iv: IntermediateValues) -> dict:
    return {
        "theta_hzn": (iv.theta_hzn[0], iv.theta_hzn[1]),
        "d_hzn__meter": (iv.d_hzn__meter[0], iv.d_hzn__meter[1]),
        "h_e__meter": (iv.h_e__meter[0], iv.h_e__meter[1]),
        "N_s": iv.N_s,
        "delta_h__meter": iv.delta_h__meter,
        "A_ref__db": iv.A_ref__db,
        "A_fs__db": iv.A_fs__db,
        "d__km": iv.d__km,
        "mode": iv.mode,
    }


def _call(fn, *args):
    A = ctypes.c_double(0.0)
    w = ctypes.c_long(0)
    iv = IntermediateValues()
    rtn = fn(*args, ctypes.byref(A), ctypes.byref(w), ctypes.byref(iv))
    return rtn, A.value, w.value, _iv_dict(iv)


def _pfl(pfl):
    arr = (ctypes.c_double * len(pfl))(*[float(v) for v in pfl])
    return arr


def p2p_tls_ex(h_tx, h_rx, pfl, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar, time, location, situation):
    lib = load()
    return _call(lib.ITM_P2P_TLS_Ex, h_tx, h_rx, _pfl(pfl), int(climate), N_0, f_mhz, int(pol), epsilon,
                 sigma, int(mdvar), time, location, situation)


def p2p_cr_ex(h_tx, h_rx, pfl, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar, confidence, reliability):
    lib = load()
    return _call(lib.ITM_P2P_CR_Ex, h_tx, h_rx, _pfl(pfl), int(climate), N_0, f_mhz, int(pol), epsilon,
                 sigma, int(mdvar), confidence, reliability)


def area_tls_ex(h_tx, h_rx, tx_site, rx_site, d_km, delta_h, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar,
                time, location, situation):
    lib = load()
    return _call(lib.ITM_AREA_TLS_Ex, h_tx, h_rx, int(tx_site), int(rx_site), d_km, delta_h, int(climate), N_0,
                 f_mhz, int(pol), epsilon, sigma, int(mdvar), time, location, situation)


def area_cr_ex(h_tx, h_rx, tx_site, rx_site, d_km, delta_h, climate, N_0, f_mhz, pol, epsilon, sigma, mdvar,
               confidence, reliability):
    lib = load()
    return _call(lib.ITM_AREA_CR_Ex, h_tx, h_rx, int(tx_site), int(rx_site), d_km, delta_h, int(climate), N_0,
                 f_mhz, int(pol), epsilon, sigma, int(mdvar), confidence, reliability)
