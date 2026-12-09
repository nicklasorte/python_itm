"""NTIA ITM enums, error codes, and warning bits (include/Enums.h, Errors.h, Warnings.h)."""

# Modes of variability (mdvar base values; add 10 to remove location
# variability, 20 to remove situation variability)
MDVAR__SINGLE_MESSAGE_MODE = 0
MDVAR__ACCIDENTAL_MODE = 1
MDVAR__MOBILE_MODE = 2
MDVAR__BROADCAST_MODE = 3

POLARIZATION__HORIZONTAL = 0
POLARIZATION__VERTICAL = 1

SITING_CRITERIA__RANDOM = 0
SITING_CRITERIA__CAREFUL = 1
SITING_CRITERIA__VERY_CAREFUL = 2

CLIMATE__EQUATORIAL = 1
CLIMATE__CONTINENTAL_SUBTROPICAL = 2
CLIMATE__MARITIME_SUBTROPICAL = 3
CLIMATE__DESERT = 4
CLIMATE__CONTINENTAL_TEMPERATE = 5
CLIMATE__MARITIME_TEMPERATE_OVER_LAND = 6
CLIMATE__MARITIME_TEMPERATE_OVER_SEA = 7

MODE__NOT_SET = 0
MODE__LINE_OF_SIGHT = 1
MODE__DIFFRACTION = 2
MODE__TROPOSCATTER = 3

MODE__P2P = 0
MODE__AREA = 1

# Return codes
SUCCESS = 0
SUCCESS_WITH_WARNINGS = 1
ERROR__TX_TERMINAL_HEIGHT = 1000
ERROR__RX_TERMINAL_HEIGHT = 1001
ERROR__INVALID_RADIO_CLIMATE = 1002
ERROR__INVALID_TIME = 1003
ERROR__INVALID_LOCATION = 1004
ERROR__INVALID_SITUATION = 1005
ERROR__INVALID_CONFIDENCE = 1006
ERROR__INVALID_RELIABILITY = 1007
ERROR__REFRACTIVITY = 1008
ERROR__FREQUENCY = 1009
ERROR__POLARIZATION = 1010
ERROR__EPSILON = 1011
ERROR__SIGMA = 1012
ERROR__GROUND_IMPEDANCE = 1013
ERROR__MDVAR = 1014
ERROR__EFFECTIVE_EARTH = 1016
ERROR__PATH_DISTANCE = 1017
ERROR__DELTA_H = 1018
ERROR__TX_SITING_CRITERIA = 1019
ERROR__RX_SITING_CRITERIA = 1020
ERROR__SURFACE_REFRACTIVITY_SMALL = 1021
ERROR__SURFACE_REFRACTIVITY_LARGE = 1022

ERROR_MESSAGES = {
    1000: "TX terminal height must be 0.5 to 3000 m",
    1001: "RX terminal height must be 0.5 to 3000 m",
    1002: "radio climate must be an integer 1 to 7",
    1003: "time percentage must be between 0 and 100, exclusive",
    1004: "location percentage must be between 0 and 100, exclusive",
    1005: "situation percentage must be between 0 and 100, exclusive",
    1006: "confidence percentage must be between 0 and 100, exclusive",
    1007: "reliability percentage must be between 0 and 100, exclusive",
    1008: "sea-level refractivity N_0 must be 250 to 400 N-units",
    1009: "frequency must be 20 to 20000 MHz",
    1010: "polarization must be 0 (horizontal) or 1 (vertical)",
    1011: "relative permittivity epsilon must be at least 1",
    1012: "conductivity sigma must be greater than 0 S/m",
    1013: "ground impedance: the imaginary part is larger than the real part",
    1014: "mdvar must be 0-3, 10-13, 20-23, or 30-33",
    1016: "internally computed effective earth radius is out of range",
    1017: "path distance must be greater than 0 km",
    1018: "terrain irregularity delta_h must be 0 m or more",
    1019: "TX siting criteria must be 0, 1, or 2",
    1020: "RX siting criteria must be 0, 1, or 2",
    1021: "internally computed surface refractivity is below 150 N-units",
    1022: "internally computed surface refractivity is above 400 N-units",
}

# Warning bits
WARN__TX_TERMINAL_HEIGHT = 0x0001
WARN__RX_TERMINAL_HEIGHT = 0x0002
WARN__FREQUENCY = 0x0004
WARN__PATH_DISTANCE_TOO_BIG_1 = 0x0008
WARN__PATH_DISTANCE_TOO_BIG_2 = 0x0010
WARN__PATH_DISTANCE_TOO_SMALL_1 = 0x0020
WARN__PATH_DISTANCE_TOO_SMALL_2 = 0x0040
WARN__TX_HORIZON_ANGLE = 0x0080
WARN__RX_HORIZON_ANGLE = 0x0100
WARN__TX_HORIZON_DISTANCE_1 = 0x0200
WARN__RX_HORIZON_DISTANCE_1 = 0x0400
WARN__TX_HORIZON_DISTANCE_2 = 0x0800
WARN__RX_HORIZON_DISTANCE_2 = 0x1000
WARN__EXTREME_VARIABILITIES = 0x2000
WARN__SURFACE_REFRACTIVITY = 0x4000
# matlab_itm additions (not NTIA bits; never set by the NTIA entry points)
WARN__A_REF_UNDEFINED = 0x10000
WARN__TERRAIN_HEIGHTS = 0x20000

WARNING_MESSAGES = {
    0x0001: "TX terminal height is near its limits (outside 1-1000 m)",
    0x0002: "RX terminal height is near its limits (outside 1-1000 m)",
    0x0004: "frequency is near its limits (outside 40-10000 MHz)",
    0x0008: "path distance is near its upper limit (over 1000 km)",
    0x0010: "path distance is large (over 2000 km); use the result with care",
    0x0020: "path distance is near its lower limit",
    0x0040: "path distance is small (under 1 km); use the result with care",
    0x0080: "TX horizon angle is large; small-angle approximations may break down",
    0x0100: "RX horizon angle is large; small-angle approximations may break down",
    0x0200: "TX horizon distance is under 1/10 of the smooth-earth horizon distance",
    0x0400: "RX horizon distance is under 1/10 of the smooth-earth horizon distance",
    0x0800: "TX horizon distance is over 3 times the smooth-earth horizon distance",
    0x1000: "RX horizon distance is over 3 times the smooth-earth horizon distance",
    0x2000: "a variability percentage is far in the tail of its distribution",
    0x4000: "internally computed surface refractivity is small; use the result with care",
    0x10000: ("Reference attenuation is undefined for this path, so the loss is free space plus "
              "variability, as in the NTIA C++"),
    0x20000: ("Terrain profile has heights below -500 m or above 9000 m, outside any terrain on Earth; "
              "check the profile units and source"),
}


def describe_warnings(bits: int) -> list[str]:
    """List the NTIA warning messages set in a warning bit field."""
    return [msg for bit, msg in WARNING_MESSAGES.items() if bits & bit]
