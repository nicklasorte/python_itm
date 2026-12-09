"""Diagnose a Python-vs-C++ difference on this machine (informational).

Prints the CPU, whether Python's math functions give the same bits as libm
called through ctypes, and, for fuzz p2p case 22 and area case 736, every
intermediate value from both sides. Run from a clone after build.sh:
    python tests/oracle/diag.py
"""
import ctypes
import math
import platform
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests"), str(REPO / "tests" / "oracle")]

print("machine", platform.machine(), platform.python_version(), "numpy", np.__version__)
try:
    print([l for l in open("/proc/cpuinfo") if l.startswith("model name")][0].strip())
    flags = [l for l in open("/proc/cpuinfo") if l.startswith("flags")][0].split()
    print("fma", "fma" in flags, "avx2", "avx2" in flags, "avx512f", "avx512f" in flags)
except OSError:
    pass
libm = ctypes.CDLL("libm.so.6")
for f, n in (("exp", 1), ("log", 1), ("log10", 1), ("pow", 2), ("sin", 1), ("cos", 1), ("sqrt", 1)):
    getattr(libm, f).restype = ctypes.c_double
    getattr(libm, f).argtypes = [ctypes.c_double] * n
x = 0.5
diff = {}
for _ in range(20000):
    x = (x * 3.9 * (1.0 - x)) % 1.0 or 0.5
    a, b = x * 60.0 - 30.0, x * 1e5 + 1e-6
    for name, py, c in (("exp", math.exp(a), libm.exp(a)), ("log", math.log(b), libm.log(b)),
                        ("log10", math.log10(b), libm.log10(b)), ("pow", math.pow(b, 0.37), libm.pow(b, 0.37)),
                        ("sin", math.sin(a), libm.sin(a)), ("cos", math.cos(a), libm.cos(a))):
        diff[name] = diff.get(name, 0) + (py != c)
print("math vs ctypes libm, values that differ of 20000:", diff)

import ntia  # noqa: E402
import test_fuzz  # noqa: E402
from conftest import REF, intermediate_tuple, read_pfls  # noqa: E402
from python_itm.area import itm_area_tls_ex  # noqa: E402
from python_itm.p2p import itm_p2p_tls_ex  # noqa: E402

pfls = read_pfls(REF / "rand_pfls.csv")
c = test_fuzz.p2p_cases()
for k in (22,):
    args = (float(c["h_tx"][k]), float(c["h_rx"][k]), pfls[int(c["pfl"][k])], int(c["climate"][k]),
            float(c["N_0"][k]), float(c["f"][k]), int(c["pol"][k]), float(c["eps"][k]), float(c["sigma"][k]),
            int(c["mdvar"][k]), float(c["time"][k]), float(c["location"][k]), float(c["situation"][k]))
    print(f"p2p case {k} inputs", [a for i, a in enumerate(args) if i != 2], "pfl", int(c["pfl"][k]))
    rtn, A, w, iv = ntia.p2p_tls_ex(*args)
    r = itm_p2p_tls_ex(*args)
    print("  A_db  py", repr(r.A_db), "cpp", repr(A))
    got = intermediate_tuple(r.intermediate)
    for key, cv in (("A_ref", iv["A_ref__db"]), ("A_fs", iv["A_fs__db"]), ("d_km", iv["d__km"]),
                    ("delta_h", iv["delta_h__meter"]), ("he0", iv["h_e__meter"][0]), ("he1", iv["h_e__meter"][1]),
                    ("N_s", iv["N_s"])):
        print(f"  {key:8s} py {got[key]!r} cpp {cv!r} {'' if got[key] == cv else '<-- differs'}")
c = test_fuzz.area_cases()
for k in (736,):
    args = (float(c["h_tx"][k]), float(c["h_rx"][k]), int(c["tx_site"][k]), int(c["rx_site"][k]), float(c["d_km"][k]),
            float(c["delta_h"][k]), int(c["climate"][k]), float(c["N_0"][k]), float(c["f"][k]), int(c["pol"][k]),
            float(c["eps"][k]), float(c["sigma"][k]), int(c["mdvar"][k]), float(c["time"][k]),
            float(c["location"][k]), float(c["situation"][k]))
    print(f"area case {k} inputs", args)
    rtn, A, w, iv = ntia.area_tls_ex(*args)
    r = itm_area_tls_ex(*args)
    got = intermediate_tuple(r.intermediate)
    print("  A_db  py", repr(r.A_db), "cpp", repr(A), "mode", iv["mode"])
    for key, cv in (("A_ref", iv["A_ref__db"]), ("A_fs", iv["A_fs__db"]), ("dh0", iv["d_hzn__meter"][0]),
                    ("dh1", iv["d_hzn__meter"][1]), ("he0", iv["h_e__meter"][0]), ("he1", iv["h_e__meter"][1]),
                    ("th0", iv["theta_hzn"][0]), ("th1", iv["theta_hzn"][1]), ("N_s", iv["N_s"])):
        print(f"  {key:8s} py {got[key]!r} cpp {cv!r} {'' if got[key] == cv else '<-- differs'}")
