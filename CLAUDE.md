# Rules for Claude in python_itm

This repository is a pure-Python port of the NTIA/ITS ITM v1.4. It matches
NTIA's C++ bit for bit on every reference and fuzz case (x86-64 Linux, glibc 2.39;
newer libm versions differ by 1 ulp, about 10⁻¹⁴ dB). The first part of
this file says how to **use** it to answer a question. The second part
says how to **build** the rest of it; the build plan is in `PLAN.md`.

## Use python_itm to answer a path-loss question

### Set up

1. If this repository is cloned, run `pip install -e .` in it. Otherwise
   run `pip install "git+https://github.com/nicklasorte/python_itm"`.
1. `import python_itm`. The ITU climate and refractivity maps ship with the
   package. `pathloss` also needs network access to the USGS and Copernicus
   buckets on Amazon S3 the first time it reads an area (tiles are cached in
   `~/.python_itm`).

### Pick the call

| The person gives you | Call |
| --- | --- |
| Two locations: latitude, longitude, antenna height | `python_itm.pathloss([lat, lon, h_m], [lat, lon, h_m], f_mhz, reliability)`; terrain, climate, and N₀ are automatic |
| A terrain profile, or evenly spaced elevations along the path | `python_itm.p2p(h_tx_m, h_rx_m, pfl, f_mhz, reliability)`; build `pfl` with `python_itm.make_pfl(elevations_m, spacing_m)` |
| A distance and a terrain type, but no profile | `python_itm.area(h_tx_m, h_rx_m, d_km, delta_h_m, f_mhz, reliability)` |
| Code or a request written for matlab_itm (`itm_pathloss_rev1`, `itm_p2p_rev1`, `itm_area_rev1`, ...) | The Python function of the same name: same inputs, options, and outputs (README, "Same functions as matlab_itm") |
| "Is the install working?" | `python -m python_itm selftest` (add `--offline` without network); exit code 0 means it passed |
| Locations, but terrain can't be downloaded here | Say so. Offer area mode with a stated `delta_h_m`, or ask for a profile. |

### Rules

- **Units.** Heights in meters above ground, frequency in MHz, distance in
  km, terrain elevations in meters. Percentages are 0 to 100, exclusive,
  not fractions: the WInnForum Python wrapper uses fractions, so multiply
  those by 100.
- **What the percentages mean.** `reliability` is the time percentage and
  `confidence` the situation percentage. The loss is at or below the
  returned value for `reliability` percent of the time; a higher
  reliability gives a higher loss. For interference that may be exceeded
  only p % of the time, use `reliability=p` (the low-loss tail).
- **The PFL format.** `[np, xi_m, z_0, ..., z_np]`: `np` is the number of
  intervals, one less than the number of elevations. Use `make_pfl` rather
  than building it by hand. Use terrain at its native spacing (about 30 m
  for 1-arc-second data): coarse spacing raises the terrain irregularity
  and the loss.
- **Location-specific inputs.** `pathloss` looks up climate and N₀ itself.
  For `p2p` and `area`, the defaults, climate 5 and N₀ 301, aren't tied to a
  place. For a real path, look up `python_itm.lookups.radio_climate`
  and `python_itm.lookups.surface_refractivity` at the path midpoint and
  pass `climate=` and `N_0=`. If the midpoint is over sea (climate 7), use
  the lower of the two end climates.
- **Never make up terrain** for a real path. If you have no profile, use
  area mode and state the `delta_h_m` you chose: 0 water or very smooth
  plains, 30 smooth plains, 90 average terrain, 200 hills, 500 mountains,
  700 rugged mountains.
- **Loss, not link budget.** The result is basic transmission loss. Add
  antenna gains and system losses separately, and say that you did.
- **Precision.** Don't report terrain results to better than 0.1 dB: on
  about 7 % of terrain paths ITM's own algorithm moves a few hundredths of
  a dB with last-bit changes in the profile (README, "Known sensitivity").
- **Sanity check.** Compare the 50 % loss with free-space loss
  (`info["A_fs_db"]` from `pathloss`, `info["intermediate"].A_fs__db` from
  `p2p` and `area`). A clear path lands near it; an
  obstructed path is higher. A result far below free space is a sign of a
  wrong input.
- **Errors.** Every NTIA error raises `python_itm.ItmError`; report its
  `.code` and message. Don't switch to `validity="off"` to make an error go
  away; use it only to reproduce NTIA's C++ exactly, and say so.
- **Report** the loss, the propagation mode (`return_info=True`:
  `info["mode"]` is 1 line of sight, 2 diffraction, 3 troposcatter), any
  warnings (`python_itm.constants.describe_warnings(int(bits))`), and every
  default you relied on.

### Example

A 10 km path over flat ground at 100 m elevation, TX 30 m, RX 10 m,
2700 MHz:

```python
>>> import python_itm
>>> from python_itm.constants import describe_warnings
>>> pfl = python_itm.make_pfl([100.0] * 201, 50.0)     # 201 elevations, 50 m apart = 10 km
>>> loss, info = python_itm.p2p(30, 10, pfl, 2700, [1, 50, 99], return_info=True)
>>> [round(float(v), 1) for v in loss]
[120.2, 121.1, 121.7]
>>> info["mode"], round(info["intermediate"].A_fs__db, 1)   # line of sight, near free space
(1, 121.1)
>>> describe_warnings(int(info["warnings"][1]))
[]

```

For two locations, `python_itm.pathloss([38.8895, -77.0353, 30],
[39.0458, -76.6413, 10], 2700, [1, 10, 50, 90, 99])` returns 178.61,
181.90, 184.56, 186.89, and 188.79 dB (the README example).

`tests/test_docs.py` runs every example in this file and in `README.md`.
The README has the full argument table and more examples.

## Build the rest of python_itm

### Before you start a stage

1. Read `PLAN.md`, including the floating-point rules.
1. Clone the two sources at the pinned commits, next to this repository:
   - `git clone https://github.com/NTIA/itm ../ntia_itm`, then check out
     `62168e6`.
   - `git clone https://github.com/nicklasorte/matlab_itm ../matlab_itm`,
     then check out `a59880a`.
1. Build the C++ oracle: `bash tests/oracle/build.sh ../ntia_itm`.
1. Confirm which stages already pass: run
   `pytest -m "not slow and not online"` and read the status
   table in `README.md`.
1. Write the stage's pass condition as a test before the code, commit it,
   and run it once to show that it fails.

### While you work

- Port from the C++ (`../ntia_itm/src`). Use the MATLAB port only for the
  reference data, the terrain and lookup rules, and the lessons in
  `PLAN.md`. Where the two disagree, the C++ wins; report the difference.
- Keep one Python function per NTIA function, with NTIA's names in
  snake_case and the C++ file named in the docstring.
- Change only the files that the stage lists. Never edit or add files in
  `tests/reference/`; it's copied from matlab_itm and checked by hash. Put
  anything this repository makes in `tests/fixtures/`.
- You can't run MATLAB. The MATLAB fixtures in `tests/fixtures/matlab/`
  come from stage S0b, which Nick runs (`tests/matlab/export_fixtures_rev1.m`).
  If a stage needs new MATLAB output, add it to that script and ask Nick to
  rerun it; don't mark the stage done until it's back.
- Follow the floating-point rules in `PLAN.md` literally, in particular:
  no `numpy.float32` in `compute_delta_h`, no `sum()` or `numpy.sum` in the
  core, and `pow(x, 2)` becomes `x*x`.
- When you change an example in `README.md` or this file, run
  `pytest tests/test_docs.py`; never type an output by hand.
- Try a stage at most three times. If the check still fails, stop and
  report it in the format in `PLAN.md`.

### Before you finish a stage

1. Run the stage's check and the checks of every earlier stage.
1. Update the status table in `README.md` with the stage, the commit, and
   the check result.
1. Commit with a message that names the stage, for example
   `S2: area mode, 2143/2143 reference cases pass`.

## Writing

Follow the Google developer documentation style guide: sentence-case
headings, second person, active voice, and numbered steps.
