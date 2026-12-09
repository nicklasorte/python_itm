"""Drop-in replacement for SEADLib ITMP2P_mechanism_rev4_embed_height
(port of matlab_itm itm_p2p_mechanism_rev1).

Same inputs, without the app handle and the parallel flag; same outputs:
loss (N-by-numel(reliability)), the ITM 1.2.2 propagation mode codes, and
the elevation angles. Defaults match the SEADLib mechanism: epsilon 25,
sigma 0.02 S/m, mdvar 13, the lower of the two terminal climates, and N0 at
the path midpoint. Failures raise ItmError, or with on_error="nan" give NaN
and a message, instead of SEADLib's silent 1000 dB.
"""

from __future__ import annotations

import warnings as _warnings

import numpy as np

from .errors import ItmError
from .pathloss import pathloss


def itm_p2p_mechanism(sim_array_list_bs, sim_pt, reliability, confidence, freq_mhz, tpol, *, on_error="raise",
                      climate_rule="endpoints", validity="error", terrain_source="auto", terrain_dir=None,
                      download=True, spacing_m=30.0):
    """Returns (dB_loss, prop_mode, elev_deg, err_msg).

    Args:
        sim_array_list_bs: N-by-3 [lat_deg, lon_deg, height_m] of each transmitter.
        sim_pt: [lat_deg, lon_deg, height_m] of the receiver.
        reliability: time percentages (percent, not fractions; SEADLib took reliability/100).
        confidence: confidence percentage. freq_mhz: MHz. tpol: 0 horizontal, 1 vertical.

    Returns:
        dB_loss: N-by-numel(reliability) basic transmission loss, dB.
        prop_mode: N codes: 0 line of sight, 5 single-horizon diffraction,
            6 single-horizon troposcatter, 9 double-horizon diffraction,
            10 double-horizon troposcatter.
        elev_deg: N-by-2 elevation angles [TX, RX], degrees, positive up.
        err_msg: N strings, empty for links that succeeded.
    """
    bs = np.atleast_2d(np.asarray(sim_array_list_bs, float))
    n = bs.shape[0]
    rel = np.asarray(reliability, float).ravel()
    kw = dict(confidence=float(confidence), polarization=int(tpol), epsilon=25.0, sigma=0.02, mdvar=13,
              climate_rule=climate_rule, validity=validity, terrain_source=terrain_source, terrain_dir=terrain_dir,
              download=download, spacing_m=spacing_m, return_info=True)
    loss = np.full((n, rel.size), np.nan)
    mode = np.full(n, np.nan)
    elev = np.full((n, 2), np.nan)
    err = [""] * n
    for k in range(n):
        try:
            L, info = pathloss(bs[k], sim_pt, freq_mhz, rel, **kw)
            loss[k] = L
            mode[k] = info["mode_code"]
            elev[k] = info["elevation_deg"]
        except ItmError as e:
            if on_error == "raise":
                raise ItmError(e.code, str(e).split(": ", 1)[-1], warnings=e.warnings, link=k) from e
            err[k] = f"{e.code}: {e}"
    if any(err):
        bad = [k for k, e in enumerate(err) if e]
        _warnings.warn(f"{len(bad)} of {n} links failed and are NaN; see err_msg. First: {err[bad[0]]}",
                       stacklevel=2)
    return loss, mode, elev, err
