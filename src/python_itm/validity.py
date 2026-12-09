"""Validity checks on top of NTIA's hard limits (port of matlab_itm private/itm_validity.m).

``validity="error"`` (default): a path shorter than 1 km or longer than
2000 km raises ItmError("itm:validity:Distance"); other near-limit conditions
issue an ``ItmCaution`` warning. ``"warn"``: the distance check is a warning
too. ``"off"``: no checks beyond NTIA's hard limits, as in the C++.
NTIA's horizon-geometry flags (0x0080-0x1000) are common on real terrain and
stay in the returned warning bits without a Python warning.
"""

from __future__ import annotations

import warnings as _warnings

import numpy as np

from .constants import WARNING_MESSAGES
from .errors import ItmError

DIST_BITS = 0x0010 | 0x0040      # > 2000 km, < 1 km
HORIZON_BITS = 0x1F80


class ItmCaution(UserWarning):
    """An ITM input or result is near the model's limits."""


def check(wbits, d_km, mode: str = "error") -> None:
    if mode not in ("error", "warn", "off"):
        raise ValueError('validity must be "error", "warn", or "off"')
    w = np.atleast_1d(np.asarray(wbits, dtype=np.int64)).ravel()
    if mode == "off" or not w.any():
        return
    d = np.atleast_1d(np.asarray(d_km, dtype=float)).ravel()
    bad = (w & DIST_BITS) != 0
    if bad.any():
        km = d[bad] if d.size == w.size else d
        msg = f"ITM is valid for paths of 1 to 2000 km; path length is {km[0]:.3g} km."
        if mode == "error":
            raise ItmError("itm:validity:Distance", msg + ' Set validity="warn" to compute anyway.')
        _warnings.warn(msg + ' Computed anyway (validity="warn").', ItmCaution, stacklevel=3)
    rest = int(np.bitwise_or.reduce(w)) & ~DIST_BITS & ~HORIZON_BITS
    if rest:
        lines = [f"  {m}" for b, m in WARNING_MESSAGES.items() if rest & b]
        _warnings.warn("ITM result needs care:\n" + "\n".join(lines)
                       + '\nSee the warning bits, or set validity="off" to silence.', ItmCaution, stacklevel=3)
