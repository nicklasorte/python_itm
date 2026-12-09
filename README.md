# python_itm

A pure-Python port of the NTIA/ITS Irregular Terrain Model (ITM,
Longley-Rice) version 1.4, point-to-point and area mode, with automatic
terrain, radio climate, and refractivity. The model matches NTIA's C++ bit
for bit on every reference and fuzz case (see [Verification](#verification)).
It's pure Python, so it runs anywhere, including inside Claude's own sandbox.

## Quickstart

1. Install (Python 3.10 or later; every dependency is a prebuilt wheel):

   ```bash
   pip install "git+https://github.com/nicklasorte/python_itm"
   ```

1. Compute path loss between two locations. Terrain, radio climate, and
   refractivity are automatic:

   ```python
   import python_itm

   tx = [38.8895, -77.0353, 30]     # [latitude, longitude, antenna height above ground (m)]
   rx = [39.0458, -76.6413, 10]
   python_itm.pathloss(tx, rx, 2700, [1, 10, 50, 90, 99])   # MHz, % of time
   # -> 178.61 181.90 184.56 186.89 188.79 dB
   ```

   Or from a terminal:

   ```bash
   python -m python_itm pathloss --tx 38.8895,-77.0353,30 --rx 39.0458,-76.6413,10 --f 2700 --rel 50
   ```

1. Or ask Claude: point it at this repository and ask for a path loss.
   [CLAUDE.md](CLAUDE.md) tells it how.

The first `pathloss` call downloads the terrain tiles it needs (about 45 MB
per 1° × 1° tile, cached in `~/.python_itm`). The ITU climate and
refractivity maps ship with the package, so `p2p`, `area`, and the lookups
work offline.

**Status:** stages S0 to S9 are built and verified, and the independent
review's 11 findings are fixed. A tagged release waits for Nick's approval.
See [Stage status](#stage-status).

## Use it

### Choose the function

| You have | Call | Returns |
| --- | --- | --- |
| Two locations (latitude, longitude, antenna height) | `python_itm.pathloss([lat, lon, h_m], [lat, lon, h_m], f_mhz, reliability)` | Loss in dB |
| A terrain profile between the two antennas | `python_itm.p2p(h_tx_m, h_rx_m, pfl, f_mhz, reliability)` | Loss in dB |
| Only a distance and a terrain type (no profile) | `python_itm.area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability)` | Loss in dB |
| Evenly spaced elevations, not yet in PFL format | `python_itm.make_pfl(elevations_m, spacing_m)` | A PFL list for `p2p` |
| Latitude and longitude, need climate and N₀ | `python_itm.lookups.radio_climate(lat, lon)`, `python_itm.lookups.surface_refractivity(lat, lon)` | Climate code, N-units |
| Many transmitters to one receiver (SEADLib replacement) | `python_itm.mechanism.itm_p2p_mechanism(bs, sim_pt, reliability, confidence, f_mhz, pol)` | Loss, mode codes, elevation angles |
| NTIA's exact C entry points | `python_itm.p2p.itm_p2p_tls_ex`, `itm_p2p_cr_ex`; `python_itm.area.itm_area_tls_ex`, `itm_area_cr_ex` | `ItmResult` |

All losses are **basic transmission loss** in dB: path loss between
isotropic antennas, without antenna gains or cable losses.

### Path loss between two locations

`pathloss` finds the terrain profile along the WGS84 geodesic (30 m
spacing, USGS 3DEP 1 arc-second, with Copernicus GLO-30 and GLO-90 outside
the U.S.), the ITU-R P.617 radio climate and ITU-R P.452 N₀ at the path
midpoint, and runs ITM. Tiles download once (about 45 MB per 1° × 1° tile)
into `~/.python_itm/terrain`; tiles already downloaded by matlab_itm or
itu_p2001 are read in place.

```python
>>> import python_itm
>>> tx = [38.8895, -77.0353, 30]       # [lat (deg), lon (deg), height above ground (m)]
>>> rx = [39.0458, -76.6413, 10]
>>> loss, info = python_itm.pathloss(tx, rx, 2700, [1, 10, 50, 90, 99], return_info=True)
>>> [round(float(v), 2) for v in loss]
[178.61, 181.9, 184.56, 186.89, 188.79]
>>> info["mode_name"], info["climate"], round(info["N_0"], 2), round(info["d_km"], 2)
('Line of Sight', 6, 324.35, 38.3)
>>> [round(a, 3) for a in info["elevation_deg"]]     # [TX, RX], degrees, positive up
[0.064, 0.266]

```

These are the same numbers matlab_itm's README gives for this path. More
`info` keys: `A_fs_db` (free-space loss), `mode` (1 line of sight, 2
diffraction, 3 troposcatter), `mode_code` (ITM 1.2.2 codes: 0, 5, 6, 9,
10), `warnings`, `midpoint_deg`, `pfl`, and `profile` (points, elevations,
sources, and tiles). For N links, pass N-by-3 arrays; the result has one
row per link. `climate_rule="endpoints"` uses the lower of the two terminal
climates instead of the midpoint, as SEADLib did.

### Same functions as matlab_itm

Every public matlab_itm function has a Python function with the same name,
the same positional inputs, the same name-value options (as keyword
arguments with the same names and defaults), and the same outputs in the
same order and shape. MATLAB code translates line for line:

| matlab_itm | python_itm |
| --- | --- |
| `[loss_db, info, elev_deg, mode_code] = itm_pathloss_rev1(tx, rx, f_mhz, reliability, ...)` | `loss_db, info, elev_deg, mode_code = python_itm.itm_pathloss_rev1(tx, rx, f_mhz, reliability, ...)` |
| `[A_db, info] = itm_p2p_rev1(h_tx_m, h_rx_m, pfl, f_mhz, reliability, ...)` | `A_db, info = python_itm.itm_p2p_rev1(...)` |
| `[A_db, info] = itm_area_rev1(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability, ...)` | `A_db, info = python_itm.itm_area_rev1(...)` |
| `[dBloss, prop_mode, elev_deg, err_msg] = itm_p2p_mechanism_rev1(bs, sim_pt, reliability, confidence, FreqMHz, Tpol)` | `dBloss, prop_mode, elev_deg, err_msg = python_itm.itm_p2p_mechanism_rev1(...)` |
| `[pfl, info] = itm_terrain_profile_rev1(lat1, lon1, lat2, lon2, ...)` | `pfl, info = python_itm.itm_terrain_profile_rev1(...)` |
| `[z_m, info] = itm_terrain_elevation_rev1(lat, lon, ...)` | `z_m, info = python_itm.itm_terrain_elevation_rev1(...)` |
| `climate = itm_radio_climate_rev1(lat, lon)`, `N_0 = itm_surface_refractivity_rev1(lat, lon)` | same names |
| `summary = itm_setup_rev1(region=[...])` | `summary = python_itm.itm_setup_rev1(region=[...])` |
| `[passed, results] = itm_selftest_rev1(network=false)` | `passed, results = python_itm.itm_selftest_rev1(network=False)` |
| `itm_app_rev1("--selftest", "--offline")`, `itm_app_rev1()` | `python_itm.itm_app_rev1("--selftest", "--offline")`; `python_itm.itm_app_rev1()` opens a tkinter window |
| `loss_db = itm_cli_rev1("38.89", "-77.04", "30", "39.05", "-76.64", "10", "2700", "1,50,99")` | same call, `python_itm.itm_cli_rev1(...)` |
| `files = itm_dted_tiles_rev1(38, -78)` | `files = python_itm.itm_dted_tiles_rev1(38, -78)`: the same DTED level 2 bytes |

```python
>>> import numpy as np
>>> import python_itm
>>> pfl = [100, 100] + [0] * 101                  # matlab_itm's example: a 10 km flat path
>>> A_db, info = python_itm.itm_p2p_rev1(30, 10, pfl, 2700, [1, 10, 50, 90, 99])
>>> [round(float(v), 2) for v in A_db], info["mode_name"]
([120.2, 120.57, 121.05, 121.41, 121.7], 'Line of Sight')
>>> L, info = python_itm.itm_area_rev1(30, 10, np.arange(1, 201), 90, 2700, [10, 50, 90], tx_siting=1)
>>> L.shape                                       # 200 distances by 3 reliabilities, as in MATLAB
(200, 3)

```

The language sets the only differences: a struct is a dict, a struct array
or cell array is a list, MATLAB's table from `itm_setup_rev1` is a list of
dicts, and errors raise `ItmError` instead of MATLAB error IDs. `info.lines`
(a diagnostic) isn't provided. Three matlab_itm functions exist only for
MATLAB itself and have no counterpart: `build_itm_app_rev1` (compiles the
MATLAB Runtime app; `pip install` replaces it), `itm_matlab_lr_rev1` (calls
the Antenna Toolbox `longley-rice` model), and `itm_matlab_terrain_rev1`
(registers tiles with MATLAB `addCustomTerrain`). `tests/test_matlab_api.py` reads matlab_itm's `.m` files and fails if
a name, input, or option drifts, and checks the outputs against MATLAB's.

### Point-to-point mode with your own profile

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
N-units (`pathloss` looks them up itself). To use the ITU-R values for a
location, look them up and pass them. The two ITU map files ship with the
package ([src/python_itm/data](src/python_itm/data/SOURCES.md)), checked
by SHA-256 when they load.

```python
>>> from python_itm import lookups
>>> int(lookups.radio_climate(38.8895, -77.0353))       # Washington, DC
6
>>> round(float(lookups.surface_refractivity(38.8895, -77.0353)), 3)
324.472
>>> round(float(python_itm.p2p(30, 10, pfl, 2700, 50, climate=6, N_0=324.472)), 2)
161.52

```

For a path, `pathloss` uses the values at the path midpoint (and the lower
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

`p2p`, `area`, and `pathloss` also set matlab_itm's two extra bits, which
NTIA's entry points never set: `0x10000` when the reference attenuation is
undefined (an out-of-domain smooth-earth term, which the C++ turns into 0,
so the loss is free space plus variability; `info["A_ref_undefined"]`), and
`0x20000` when the profile has heights below -500 m or above 9000 m (a
units or no-data error). Both issue an `ItmCaution` unless
`validity="off"`.

A profile must have a whole number of intervals `np` ≥ 1, a spacing
greater than 0, and exactly `np + 3` elements; anything else raises
`ItmError` with code `"python:BadProfile"`.

### Command line

```bash
python -m python_itm pathloss --tx 38.8895,-77.0353,30 --rx 39.0458,-76.6413,10 --f 2700 --rel 1 50 99
python -m python_itm area --h-tx 30 --h-rx 10 --d-km 50 --delta-h 90 --f 2700 --rel 10 50 90 --csv
python -m python_itm p2p --h-tx 30 --h-rx 10 --elevations z.csv --spacing 30 --f 2700 --rel 50
python -m python_itm lookup --lat 38.8895 --lon -77.0353
python -m python_itm selftest --offline
python -m python_itm app
```

Output is JSON (or CSV with `--csv`). An ITM error prints the message and
exits with code 2.

### Check an installation

Run the self-test, the port of matlab_itm's `itm_selftest_rev1`, after you
install. It runs the same 12 checks against reference files that ship with
the package: NTIA's published example and table, NTIA's `p2p.csv`, 740
random, 41 branch, and 2,143 area cases from the C++, reliability vectors,
309 climate and N₀ points, input errors, and three terrain checks that
download tiles (skipped with `--offline` or when the USGS server is
unreachable).

```bash
python -m python_itm selftest
```

It prints one line per check and exits with code 0 when every check passes
or skips, and 1 when any fails. `python -m python_itm app` opens the same
checks in a window.

### Speed

On a cloud Xeon (`python benchmarks/bench.py`, best of 5), per call:

| Call | Before (`e71e408`) | Now |
| --- | --- | --- |
| `p2p` on a real 3DEP profile (median 833 points), one reliability | 0.44 ms | 0.28 ms |
| NTIA's `itm_p2p_cr_ex` entry point, same profiles | 0.41 ms | 0.19 ms |
| `p2p` with 1,000 reliabilities × 3 confidences | 0.84 ms | 0.63 ms |
| `pathloss` Washington to Baltimore, tiles cached | 1.80 ms | 1.20 ms |
| `pathloss` over 251 links, tiles cached | 3.21 ms | 1.0 ms |

The speedups vectorize the horizon search, the least-squares sums, the
terrain-irregularity residuals, and tile grouping with numpy, using
strictly sequential sums (`np.add.accumulate`) in the C++ order, so every
result is unchanged: the whole suite still passes at tolerance 0. The
transcendental functions stay in libm (`math`), because numpy's SIMD `log`
and `exp` differ from libm in the last bit for some inputs. For
reference, NTIA's compiled C++ through ctypes takes 0.12 ms on the same
profiles.

### Claude skill

[skill/SKILL.md](skill/SKILL.md) teaches Claude to install and use this
package in any chat. Add it as a skill, or point Claude at this
repository; [CLAUDE.md](CLAUDE.md) has the same rules.

### Known sensitivity: ITM's truncation knife edge

On paths where a terrain horizon is exactly a multiple of 10 profile
intervals from a terminal, NTIA's algorithm divides `0.1 × d_hzn` by the
spacing and truncates to an integer (`QuickPfl.cpp`,
`LinearLeastSquaresFit.cpp`). The quotient is then an exact integer, and
the last bit of the spacing decides which way it truncates. The loss can
move by a few hundredths of a dB. This is in NTIA's C++ and in matlab_itm
too. Against matlab_itm, 18 of 251 test links sit on this edge (worst
0.048 dB) because pyproj's and MATLAB's geodesic distances differ by about
10⁻¹¹; on the same profile, the two agree to 10⁻¹³ dB. Don't read terrain
results to better than 0.1 dB.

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

Run on x86-64 Linux (glibc 2.39, g++ 13.3, the platform the references were
made on), Python 3.13, numpy 2.5.3. CI repeats it on Ubuntu 24.04. On newer
glibc and g++ (GitHub's `ubuntu-latest` in December 2026: glibc 2.43, g++ 15.2), libm and the compiled C++
each move some results by 1 ulp, about 10⁻¹⁴ dB, so the tests compare with
the stored outputs at 10⁻⁹ there:

| Check | Result |
| --- | --- |
| 855 point-to-point reference cases (NTIA C++) | 841 bit-exact on loss and every intermediate value; 14 raise the matching error code |
| 2,143 area reference cases | 1,980 bit-exact; 163 raise the matching error code |
| 100,000 + 20,000 fuzzed cases against the compiled C++ | All match; every successful point-to-point loss is bit-exact |
| NTIA's published `p2p.csv` and `area.csv` | Within half the last printed digit |
| NTIA's command-line examples (6 runs, including two tables) | Within half the last printed digit on loss and every intermediate value; exact against the compiled C++ |
| NTIA's CR entry points, 20,000 fuzzed cases | All exact, error codes included |
| `p2p()` arrays and 251 real 3DEP profiles vs. the C++ CR call | All exact |
| ITU-R climate and N₀ at 309 points | Climate exact; N₀ within 3.3 × 10⁻¹⁰ N-units |
| Terrain profiles vs. matlab_itm (251 links, same tiles by SHA-256) | Same points to 2 × 10⁻¹² degrees; elevations within two float32 ulps |
| Model on matlab_itm's own profiles (251 links) | Within 5.7 × 10⁻¹⁴ dB |
| `pathloss` end to end vs. matlab_itm (251 links) | 233 within 10⁻⁵ dB; 18 on the [truncation knife edge](#known-sensitivity-itms-truncation-knife-edge), worst 0.048 dB; README example exact |
| Self-test (`python -m python_itm selftest`) | 12/12 pass |
| `itm_dted_tiles_rev1(38, -78)` vs. matlab_itm | Byte-identical file (SHA-256) |
| Three-way, all 2,821 successful reference cases | Python vs. C++ 0 dB; Python vs. MATLAB and C++ vs. MATLAB 1.8 × 10⁻¹² dB; MATLAB errors on exactly the 177 C++ error cases |

To rerun: `bash tests/oracle/build.sh ../ntia_itm && pytest`. The full
fuzz is `pytest -m slow`; tests marked `online` download terrain tiles. To print the
three-way table, run `python -m python_itm.parity` (add `--online` for the
end-to-end rows) from a clone.

## Build it with Claude

The plan in [PLAN.md](PLAN.md) is written so that anyone can build the
rest of the package by pointing Claude at this repository.

1. Open Claude Code, or a Claude chat that can run a shell, with this
   repository attached or cloned.
1. Paste a prompt like this one. Every stage in the plan is done, so use it
   to rerun a stage's checks or to add a stage of your own to `PLAN.md`
   first (for example, a port of ITU-R P.452 in the same shape):

   ```text
   Read CLAUDE.md and PLAN.md in this repository, then do stage S7 again and report its checks.
   ```

1. When a stage's check passes, Claude commits and updates the table
   below. New MATLAB comparisons need a person with MATLAB to rerun
   `tests/matlab/export_fixtures_rev1.m` (stage S0b).

## Stage status

| Stage | What it builds | Status | Commit |
| --- | --- | --- | --- |
| S0 | Scaffold, reference data, C++ oracle, failing tests | Done: oracle reproduces all 4 reference files exactly | `099eb20` |
| S0b | MATLAB exports (run on Nick's Mac, MATLAB R2025b, matlab_itm `a59880a`) | Done except the five fidelity links, which still need coordinates | `f44a930` |
| S1 | Point-to-point core | Done: 855/855 | `17960ef` |
| S2 | Area mode | Done: 2,143/2,143 | `cfead84` |
| S3 | Fuzz against the C++ | Done: 120,000/120,000 | `2247399` |
| S4 | Vectorized reliability and confidence | Done: matches the scalar port and MATLAB (1,050 grid points) | `f44a930` |
| S5 | Radio climate and N₀ lookups | Done: 309/309 | `593326c` |
| S6 | Geodesic profile and terrain | Done: 6/6, profiles match MATLAB | `df53d98` |
| S7 | Automatic path loss | Done, check re-registered (knife edge; see PLAN.md) | `27283a0` |
| S8 | CLI and Claude skill | Done: 6/6, fresh install | `50494c5` |
| S9 | Independent review | Done: ship with fixes; 11 findings (RT-13 to RT-23) fixed, see `reviews/red-team/2026-12-08-code.md` | `44e9cb4` |
| S10 | Self-test, app, CLI, and DTED ports; speed; CI fixed | Done: self-test 12/12; DTED byte-identical to MATLAB; suite at tolerance 0; 1.3 to 3.2 times faster; CI green for the first time (pinned to Ubuntu 24.04) | `e7c80cd` |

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
- `pathloss` and `itm_p2p_mechanism` port matlab_itm's terrain, climate,
  and refractivity handling; they aren't part of NTIA's code. `climate` and
  `N_0` take a scalar or one value per link.
- `p2p`, `area`, and `pathloss` check the percentages in NTIA's order (after
  heights, climate, refractivity, frequency, polarization, ground, and
  mdvar; confidence before reliability), so a call with several bad inputs
  raises the same code NTIA returns.
