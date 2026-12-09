# python_itm

A pure-Python port of the NTIA/ITS Irregular Terrain Model (ITM,
Longley-Rice) version 1.4, point-to-point and area mode. It matches NTIA's
C++ bit for bit on every reference and fuzz case run so far (see
[Verification](#verification)). It needs only Python and numpy, so it runs
anywhere, including inside Claude's own sandbox.

**Status:** the model (point-to-point and area mode), arrays of
reliability and confidence, and the ITU climate and refractivity lookups
are built and verified (stages S0 to S5). Automatic terrain from latitude
and longitude (S6 and S7) isn't built yet: you supply the terrain profile.
See [Stage status](#stage-status).

## Use it

### Install

```bash
pip install "git+https://github.com/nicklasorte/python_itm"
```

Python 3.10 or later; the only dependency is numpy.

### Choose the function

| You have | Call | Returns |
| --- | --- | --- |
| A terrain profile between the two antennas | `python_itm.p2p(h_tx_m, h_rx_m, pfl, f_mhz, reliability)` | Loss in dB |
| Only a distance and a terrain type (no profile) | `python_itm.area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability)` | Loss in dB |
| Evenly spaced elevations, not yet in PFL format | `python_itm.make_pfl(elevations_m, spacing_m)` | A PFL list for `p2p` |
| Latitude and longitude, need climate and N₀ | `python_itm.lookups.radio_climate(lat, lon)`, `python_itm.lookups.surface_refractivity(lat, lon)` | Climate code, N-units |
| Two latitudes and longitudes, no profile | Not built yet (S7). Get a profile from your own terrain data, or use `area`. | — |
| NTIA's exact C entry points | `python_itm.p2p.itm_p2p_tls_ex`, `itm_p2p_cr_ex`; `python_itm.area.itm_area_tls_ex`, `itm_area_cr_ex` | `ItmResult` |

All losses are **basic transmission loss** in dB: path loss between
isotropic antennas, without antenna gains or cable losses.

### Point-to-point mode

A terrain profile (PFL) is a list: `[np, xi_m, z_0, z_1, ..., z_np]`, where
`np` is the number of **intervals** (one less than the number of
elevations), `xi_m` is the spacing in meters, and `z_k` are terrain
elevations in meters from the transmitter to the receiver. `make_pfl`
builds it for you.

```python
>>> import numpy as np
>>> import python_itm
>>> z = [200 + 15 * np.sin(k / 9) + 8 * np.sin(k / 3.1) for k in range(201)]  # 201 elevations
>>> pfl = python_itm.make_pfl(z, 100.0)        # 200 intervals x 100 m = 20 km
>>> pfl[:2]
[200.0, 100.0]
>>> loss = python_itm.p2p(30, 10, pfl, 2700, 50)   # TX 30 m, RX 10 m, 2700 MHz, 50 % of time
>>> round(float(loss), 2)
161.69

```

Many reliabilities cost about the same as one. A column of reliabilities
and a row of confidences gives a reliability-by-confidence table:

```python
>>> print(np.round(python_itm.p2p(30, 10, pfl, 2700, [1, 10, 50, 90, 99]), 2))
[157.64 159.66 161.69 162.93 163.94]
>>> print(np.round(python_itm.p2p(30, 10, pfl, 2700, [[10], [50], [90]], confidence=[10, 50, 90]), 2))
[[150.71 159.66 168.62]
 [152.78 161.69 170.61]
 [154.   162.93 171.86]]

```

### Area mode

Use area mode when you don't have a terrain profile. `delta_h_m` is the
terrain irregularity: about 0 m for water or very smooth plains, 30 m for
smooth plains, 90 m for average terrain, 200 m for hills, 500 m for
mountains, and 700 m for rugged mountains (NTIA Report 82-100).

```python
>>> print(np.round(python_itm.area(30, 10, 50, 90, 2700, [10, 50, 90]), 2))
[163.28 172.22 177.94]
>>> [round(float(python_itm.area(30, 10, d, 90, 2700, 50)), 2) for d in (10, 50, 100)]
[131.92, 172.22, 198.12]

```

### Climate and refractivity

`p2p` and `area` default to climate 5 (continental temperate) and N₀ = 301
N-units. To use the ITU-R values for a location, look them up and pass
them. The first lookup downloads two small ITU files (about 0.8 MB) and
caches them in `~/.python_itm/itu_maps`.

```python
>>> from python_itm import lookups
>>> int(lookups.radio_climate(38.8895, -77.0353))       # Washington, DC
6
>>> round(float(lookups.surface_refractivity(38.8895, -77.0353)), 3)
324.472
>>> round(float(python_itm.p2p(30, 10, pfl, 2700, 50, climate=6, N_0=324.472)), 2)
161.52

```

For a path, matlab_itm uses the values at the path midpoint (and the lower
of the two terminal climates if the midpoint is over sea, code 7).

### Inputs, units, and defaults

| Argument | Meaning | Units and range | Default |
| --- | --- | --- | --- |
| `h_tx_m`, `h_rx_m` | Antenna height above ground | m, 0.5 to 3000 | required |
| `pfl` | Terrain profile, TX to RX | `[np, xi_m, z_0..z_np]`, m | required (`p2p`) |
| `d_km` | Path distance | km, > 0 (1 to 2000 without an error) | required (`area`) |
| `delta_h_m` | Terrain irregularity | m, ≥ 0 | required (`area`) |
| `f_mhz` | Frequency | MHz, 20 to 20000 | required |
| `reliability` | Time percentage | %, 0 < p < 100; scalar or array | required |
| `confidence` | Situation percentage | %, 0 < p < 100; broadcasts with `reliability` | 50 |
| `location` | Location percentage | %, 0 < p < 100 | 50 |
| `climate` | Radio climate | 1 equatorial, 2 continental subtropical, 3 maritime subtropical, 4 desert, 5 continental temperate, 6 maritime temperate over land, 7 maritime temperate over sea | 5 |
| `N_0` | Sea-level surface refractivity | N-units, 250 to 400 | 301 |
| `polarization` | Polarization | 0 horizontal, 1 vertical | 1 |
| `epsilon` | Ground relative permittivity | ≥ 1 | 25 |
| `sigma` | Ground conductivity | S/m, > 0 | 0.02 |
| `mdvar` | Mode of variability | 0 single message, 1 accidental, 2 mobile, 3 broadcast; +10 removes location variability; +20 removes situation variability | `p2p` 13, `area` 3 |
| `tx_siting`, `rx_siting` | Siting (`area` only) | 0 random, 1 careful, 2 very careful | 0 |
| `validity` | Range checks beyond NTIA's | `"error"`, `"warn"`, `"off"` | `"error"` |
| `return_info` | Also return intermediate values and warnings | bool | False |

`p2p` and `area` return a numpy array with the broadcast shape of
`reliability`, `confidence`, and `location`; for scalar inputs it's a 0-d
array, so use `float()`. With `return_info=True` they return
`(loss, info)`, where `info["mode"]` is 1 line of sight, 2 diffraction, or
3 troposcatter, `info["warnings"]` holds NTIA's warning bits, and
`info["intermediate"]` holds NTIA's intermediate values.

### Errors and warnings

Every NTIA error raises `python_itm.ItmError`, with NTIA's code in `.code`.
Nothing returns a silent default.

```python
>>> try:
...     python_itm.p2p(30, 10, pfl, 25000, 50)
... except python_itm.ItmError as e:
...     print(e.code, e)
1009 ITM error 1009: frequency must be 20 to 20000 MHz

```

With `validity="error"` (the default), a path shorter than 1 km or longer
than 2000 km raises `ItmError` with code `"itm:validity:Distance"`. Inputs
near a limit issue a `python_itm.ItmCaution` warning. NTIA's
horizon-geometry flags stay in the warning bits only; decode them with
`python_itm.constants.describe_warnings(bits)`. Pass `validity="off"` to
reproduce NTIA's C++ exactly.

### NTIA's entry points

`itm_p2p_tls_ex`, `itm_p2p_cr_ex`, `itm_area_tls_ex`, and `itm_area_cr_ex`
take NTIA's arguments in NTIA's order and return an `ItmResult` with
`A_db`, `warnings`, `rtn`, and `intermediate`. This reproduces NTIA's
published example (`p2p.csv`, row 1: 207.65 dB):

```python
>>> from python_itm.p2p import itm_p2p_tls_ex
>>> ntia_pfl = [float(v) for v in open("tests/fixtures/ntia/pfls.csv").readline().split(",") if v.strip()]
>>> r = itm_p2p_tls_ex(10, 1, ntia_pfl, 5, 301, 230, 1, 15, 0.008, 12, 50, 17, 23)
>>> round(r.A_db, 2), r.intermediate.mode
(207.65, 3)

```

## Verification

Run on x86-64 Linux, Python 3.13, numpy 2.5.3:

| Check | Result |
| --- | --- |
| 855 point-to-point reference cases (NTIA C++) | 841 bit-exact on loss and every intermediate value; 14 raise the matching error code |
| 2,143 area reference cases | 1,980 bit-exact; 163 raise the matching error code |
| 100,000 + 20,000 fuzzed cases against the compiled C++ | All match; every successful point-to-point loss is bit-exact |
| NTIA's published `p2p.csv` and `area.csv` | Within half the last printed digit |
| ITU-R climate and N₀ at 309 points | Climate exact; N₀ within 3.3 × 10⁻¹⁰ N-units |
| Three-way, all 2,821 successful reference cases | Python vs. C++ 0 dB; Python vs. MATLAB and C++ vs. MATLAB 1.8 × 10⁻¹² dB; MATLAB errors on exactly the 177 C++ error cases |

To rerun: `bash tests/oracle/build.sh ../ntia_itm && pytest -m "not online"`.
The full fuzz is `pytest -m slow`.

## Build it with Claude

The plan in [PLAN.md](PLAN.md) is written so that anyone can build the
rest of the package by pointing Claude at this repository.

1. Open Claude Code, or a Claude chat that can run a shell, with this
   repository attached or cloned.
1. Paste this prompt, with the next stage that isn't done:

   ```text
   Read CLAUDE.md and PLAN.md in this repository, then do stage S6.
   ```

1. When the stage's check passes, Claude commits and updates the table
   below. S0b needs a person with MATLAB; S4, S6, and S7 can't be marked
   done until it's done.

## Stage status

| Stage | What it builds | Status | Commit |
| --- | --- | --- | --- |
| S0 | Scaffold, reference data, C++ oracle, failing tests | Done: oracle reproduces all 4 reference files exactly | `099eb20` |
| S0b | MATLAB exports (run on Nick's Mac, MATLAB R2025b, matlab_itm `a59880a`) | Done except the five fidelity links, which still need coordinates | `S0B_COMMIT` |
| S1 | Point-to-point core | Done: 855/855 | `17960ef` |
| S2 | Area mode | Done: 2,143/2,143 | `cfead84` |
| S3 | Fuzz against the C++ | Done: 120,000/120,000 | `2247399` |
| S4 | Vectorized reliability and confidence | Done: matches the scalar port and MATLAB (1,050 grid points) | `S0B_COMMIT` |
| S5 | Radio climate and N₀ lookups | Done: 309/309 | `593326c` |
| S6 | Geodesic profile and terrain | Not started | |
| S7 | Automatic path loss | Not started | |
| S8 | CLI and Claude skill | Not started | |
| S9 | Independent review | Not started | |

## Credits and changes from NTIA's code

The model is NTIA/ITS's: this port follows the C++ reference implementation
at [NTIA/itm](https://github.com/NTIA/itm) (commit `62168e6`), a work of the
U.S. Government. The reference cases, ITU map handling, and terrain rules
come from [matlab_itm](https://github.com/nicklasorte/matlab_itm).

Changes from the C++, besides the translation to Python:

- Errors raise `ItmError` instead of returning a code.
- Non-finite inputs (NaN or infinity) raise `ItmError` with code
  `"python:NonFiniteInput"`; the C++ doesn't check them.
- A malformed profile raises `ItmError` with code `"python:BadProfile"`.
- `p2p` and `area` add matlab_itm's validity checks and array inputs.
