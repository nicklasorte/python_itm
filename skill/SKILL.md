---
name: python-itm
description: Compute radio path loss with the NTIA/ITS Irregular Terrain Model (ITM, Longley-Rice) v1.4 using the python_itm package. Use for any request to compute ITM or Longley-Rice path loss, propagation loss between two locations, loss versus distance, or interference path loss from 20 MHz to 20 GHz.
---

# Compute ITM path loss with python_itm

python_itm is a pure-Python port of NTIA's ITM v1.4. It matches NTIA's C++
bit for bit on every reference and fuzz case. It returns
**basic transmission loss** in dB: path loss between isotropic antennas,
without antenna gains or system losses.

## Install

```bash
pip install "git+https://github.com/nicklasorte/python_itm"
```

The ITU maps ship with the package. `pathloss` downloads terrain tiles from
the USGS and Copernicus buckets on Amazon S3; without that access, use
`p2p` or `area` with your own inputs.

To confirm the install works, run `python -m python_itm selftest` (add
`--offline` without network access). Exit code 0 means every check passed
or skipped.

## Pick the call

| The person gives you | Call |
| --- | --- |
| Two locations: latitude, longitude, antenna height | `python_itm.pathloss([lat, lon, h_m], [lat, lon, h_m], f_mhz, reliability)` |
| A terrain profile or evenly spaced elevations | `python_itm.p2p(h_tx_m, h_rx_m, python_itm.make_pfl(elevations_m, spacing_m), f_mhz, reliability)` |
| A distance and a terrain type, no locations | `python_itm.area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability)` |

`pathloss` reads USGS 3DEP terrain (Copernicus outside the U.S.) and looks
up the ITU-R radio climate and N₀ at the path midpoint. Tiles download once
(about 45 MB per 1° × 1° tile) into `~/.python_itm`.

## Rules

- **Units:** heights in meters above ground, frequency in MHz, distance in
  km. Percentages are 0 to 100, exclusive, not fractions.
- **Percentages:** `reliability` is the time percentage; the loss is at or
  below the returned value that percent of the time, so higher reliability
  gives higher loss. For interference allowed p % of the time, use
  `reliability=p`. `confidence` (situation) defaults to 50.
- **Defaults** (`p2p`, `area`): climate 5 and N₀ 301 aren't tied to a place.
  For a real path, pass the values from `python_itm.lookups.radio_climate`
  and `surface_refractivity` at the midpoint, or use `pathloss`.
- **Never make up terrain.** Without locations or a profile, use `area` and
  state `delta_h_m`: 0 water, 30 smooth plains, 90 average terrain, 200
  hills, 500 mountains, 700 rugged mountains.
- **Sanity check:** a clear path lands near free-space loss
  (`info["A_fs_db"]` from `pathloss`, `info["intermediate"].A_fs__db` from
  `p2p` and `area`); obstructed paths are higher.
- **Errors:** NTIA errors raise `python_itm.ItmError` with NTIA's code.
  Paths under 1 km or over 2000 km raise `itm:validity:Distance`. Report
  errors; don't hide them with `validity="off"`.
- **Report** the loss, the mode (`return_info=True`: `info["mode"]` 1 line
  of sight, 2 diffraction, 3 troposcatter), warnings
  (`python_itm.constants.describe_warnings`), the climate and N₀ used, and
  any default you relied on.
- **Known sensitivity:** on about 7 % of terrain paths (a horizon exactly a
  multiple of 10 profile points away), ITM's own algorithm can move a few
  hundredths of a dB with last-bit changes in the profile spacing. This is
  in NTIA's C++ and in MATLAB too. Don't report more than 0.1 dB precision
  for terrain paths.

## Example

```python
import python_itm

loss, info = python_itm.pathloss([38.8895, -77.0353, 30], [39.0458, -76.6413, 10], 2700,
                                 [1, 10, 50, 90, 99], return_info=True)
# loss: 178.61 181.90 184.56 186.89 188.79 dB (Washington, DC to Baltimore, 38 km)
# info["mode"], info["climate"], info["N_0"], info["elevation_deg"], info["A_fs_db"]
```

Command line: `python -m python_itm pathloss --tx 38.8895,-77.0353,30 --rx 39.0458,-76.6413,10 --f 2700 --rel 1 50 99`.
Full documentation: https://github.com/nicklasorte/python_itm
