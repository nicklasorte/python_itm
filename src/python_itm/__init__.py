"""Pure-Python port of the NTIA/ITS Irregular Terrain Model (ITM) v1.4.

Quick use:
    import python_itm
    loss_db = python_itm.pathloss(tx, rx, f_mhz, reliability)   # tx, rx = [lat, lon, height_m]
    loss_db = python_itm.p2p(h_tx_m, h_rx_m, pfl, f_mhz, reliability)   # your terrain profile
    loss_db = python_itm.area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability)  # no terrain

NTIA's own entry points are in python_itm.p2p and python_itm.area
(itm_p2p_tls_ex, itm_p2p_cr_ex, itm_area_tls_ex, itm_area_cr_ex).
"""

from .area import area
from .errors import ItmError
from .p2p import make_pfl, p2p
from .pathloss import pathloss
from .validity import ItmCaution
from .matlab_api import (  # matlab_itm's function names, inputs, and outputs
    itm_area_rev1,
    itm_p2p_mechanism_rev1,
    itm_p2p_rev1,
    itm_pathloss_rev1,
    itm_radio_climate_rev1,
    itm_setup_rev1,
    itm_surface_refractivity_rev1,
    itm_terrain_elevation_rev1,
    itm_terrain_profile_rev1,
)
from .apps import itm_app_rev1, itm_cli_rev1, itm_dted_tiles_rev1
from .selftest import itm_selftest_rev1

__version__ = "0.0.1"
__all__ = ["pathloss", "p2p", "area", "make_pfl", "ItmError", "ItmCaution", "itm_pathloss_rev1", "itm_p2p_rev1",
           "itm_area_rev1", "itm_p2p_mechanism_rev1", "itm_terrain_profile_rev1", "itm_terrain_elevation_rev1",
           "itm_radio_climate_rev1", "itm_surface_refractivity_rev1", "itm_setup_rev1",
           "itm_selftest_rev1", "itm_app_rev1", "itm_cli_rev1", "itm_dted_tiles_rev1"]
