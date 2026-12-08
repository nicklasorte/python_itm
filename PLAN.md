# Build plan: python_itm

This plan builds a pure-Python port of the NTIA/ITS Irregular Terrain Model
(ITM, Longley-Rice) version 1.4. It's written so that anyone can point
Claude (Claude Code, or a Claude chat with a shell) at this repository and
build it stage by stage. Each stage has an input, an output, and a pass
condition that a script checks. A stage isn't done until its check passes.

Status: **plan only.** No stage has started.

## Goal

A Python package that:

- Matches the NTIA C++ ITM to within 1 × 10⁻⁹ dB on every stored reference
  case, with identical return codes, warning flags, and propagation modes.
- Runs anywhere Python runs, including Claude's own sandbox, with no
  MATLAB license and no compiled code.
- Takes the same minimal inputs as
  [matlab_itm](https://github.com/nicklasorte/matlab_itm):
  `[lat, lon, height]` for each end, frequency, and an array of
  reliabilities. It finds the terrain, radio climate, and refractivity
  itself.

### Done means

All of the following pass in one run of `pytest` on a clean clone:

1. Stages S1 to S8 each pass their check (see [Stages](#stages)).
1. The 100,000-case fuzz against the compiled C++ (S3) shows no
   mismatch above 1 × 10⁻⁹ dB and no mismatched error code.
1. The three-way agreement table (see
   [Three-way agreement](#three-way-agreement)) shows every row within its
   tolerance.
1. An independent review (S9) returns pass.

Limit: three passes per stage. If a stage still fails after three passes,
stop and report what failed. Don't start the next stage on bad output.

## Sources

| Source | What it provides | Pin |
| --- | --- | --- |
| [NTIA/itm](https://github.com/NTIA/itm) | The C++ reference implementation. **The port follows this code, line by line.** | `62168e6` (2026-11-23). Its `src/` and `include/` are identical to `183ad95`, the commit matlab_itm was validated against; the only later change is `LICENSE.md`. |
| [nicklasorte/matlab_itm](https://github.com/nicklasorte/matlab_itm) | The reference case files, the case generators, the ITU map files, the terrain and lookup rules, and the vectorization lessons. | `a59880a` (2026-11-21) |
| NTIA Report 82-100 and the ITM v1.2.2 algorithm notes | Background on the model. Not needed to port the code. | — |

NTIA's software is a work of the U.S. Government and isn't subject to
copyright in the United States (`NTIA/itm/LICENSE.md`). NTIA asks that
derivative works say what changed and acknowledge NTIA; the README does both.

### Feasibility, checked 2026-12-08

Run in Claude's Linux sandbox (x86-64, g++ 13.3, numpy 2.5.3), before any
port code was written:

- `matlab_itm/tests/reference/generator/check_cpp_reference.sh` built the
  NTIA C++ at `62168e6` and reproduced every stored reference file: 740
  random point-to-point cases, 74 edge cases, 41 branch cases, and 2,143
  area cases, each with a largest relative difference of 0.
- An HTTPS request to the USGS 3DEP tile bucket
  (`prd-tnm.s3.amazonaws.com`) returned 200, and `pip` could download
  `pyproj` and `tifffile`. Network access differs between environments, so
  every terrain test also has an offline path (see S6).

So the oracle (the C++), the expected values, and the data sources all work
inside the environment where Claude would build and run the port.

## Three-way agreement

The NTIA C++, matlab_itm, and python_itm must give the same results on the
same inputs. Each pair is checked directly, not only through the third.

| Comparison | Inputs | Tolerance | Where it's checked |
| --- | --- | --- | --- |
| C++ vs. MATLAB | 740 + 74 + 41 point-to-point and 2,143 area reference cases | 4 × 10⁻¹³ dB (already met, matlab_itm `README.md`) | matlab_itm CI |
| C++ vs. Python | The same cases, plus 120,000 fuzzed cases | 1 × 10⁻⁹ dB; same return code, warnings, and mode | S1, S2, S3 |
| MATLAB vs. Python, core | The same reference cases, run through `itm_p2p_rev1` and `itm_area_rev1` with arrays of reliability and confidence | 1 × 10⁻⁹ dB | S4 |
| MATLAB vs. Python, end to end | Lookups on 309 points; five fidelity links and 250 transmitters around one receiver (`tests/demo_wrapper_small_set_rev1.m`), same terrain tiles, reliabilities 0.1 to 99.9 % | Climate exact; N₀ 1 × 10⁻¹²; loss 1 × 10⁻⁶ dB | S5, S7 |

The two end-to-end rows need MATLAB outputs. `tests/matlab/export_parity.m`
(written in S0) runs matlab_itm on the inputs in
`tests/reference/parity_inputs.csv` and writes `matlab_parity.csv`. Run it
on a computer with MATLAB R2025b, commit the CSV, and record the matlab_itm
commit in it. When matlab_itm changes, rerun the script; the test fails if
the CSV's commit isn't the one pinned in this plan.

A difference above tolerance isn't fixed by loosening the tolerance. Find
which of the three disagrees with the other two, and treat the C++ as
right unless the difference traces to a documented matlab_itm choice (the
terrain and lookup rules).

`python -m python_itm.parity` prints the table with the largest difference
in each row, so anyone can confirm it.

## Design

### Package layout

```text
src/python_itm/
    __init__.py        public API: pathloss, p2p, area
    constants.py       NTIA enums, error codes, warning bits
    errors.py          ItmError (carries the NTIA error code and the link index)
    core.py            scalar port of the C++ model, one function per NTIA .cpp file
    variability.py     Variability(), vectorized over reliability and confidence
    p2p.py             ITM_P2P_TLS / CR, with intermediate values
    area.py            ITM_AREA_TLS / CR
    lookups.py         ITU-R P.617 radio climate and ITU-R P.452 N0
    geodesic.py        WGS84 profile points (pyproj.Geod)
    terrain.py         3DEP 1", Copernicus GLO-30 and GLO-90 tiles, cache, interpolation
    pathloss.py        pathloss(tx, rx, f_mhz, reliability, ...): everything automatic
    mechanism.py       drop-in for SEADLib ITMP2P_mechanism_rev4_embed_height
    cli.py             python -m python_itm ...
    parity.py          prints the three-way agreement table
    data/              TropoClim.txt, N050.TXT (with SHA-256 check)
tests/
    reference/         copied from matlab_itm/tests/reference at a59880a
    oracle/            build script and ctypes wrapper for the NTIA C++ (tests only)
    test_*.py
```

### Module map: C++ to Python

`core.py` keeps NTIA's function boundaries and names (in snake_case), so a
reviewer can read the two side by side.

| NTIA file | Python function |
| --- | --- |
| `ValidateInputs.cpp` | `core.validate_inputs` |
| `InitializePointToPoint.cpp` | `core.initialize_point_to_point` |
| `InitializeArea.cpp` | `core.initialize_area` |
| `QuickPfl.cpp` | `core.quick_pfl` |
| `FindHorizons.cpp` | `core.find_horizons` |
| `ComputeDeltaH.cpp` | `core.compute_delta_h` |
| `LinearLeastSquaresFit.cpp` | `core.linear_least_squares_fit` |
| `LongleyRice.cpp` | `core.longley_rice` |
| `DiffractionLoss.cpp`, `KnifeEdgeDiffraction.cpp`, `SmoothEarthDiffraction.cpp`, `FresnelIntegral.cpp` | `core.diffraction_loss` and helpers |
| `LineOfSightLoss.cpp` | `core.line_of_sight_loss` |
| `TroposcatterLoss.cpp`, `H0Function.cpp` | `core.troposcatter_loss`, `core.h0_function`, `core.f_function` |
| `TerrainRoughness.cpp`, `SigmaHFunction.cpp` | `core.terrain_roughness`, `core.sigma_h_function` |
| `FreeSpaceLoss.cpp` | `core.free_space_loss` |
| `InverseComplementaryCumulativeDistributionFunction.cpp` | `variability.inv_ccdf` |
| `Variability.cpp` | `variability.variability` |
| `itm_p2p.cpp`, `itm_area.cpp` | `p2p.py`, `area.py` |

### Floating-point rules

These rules come from the matlab_itm port, where breaking them changed
results. Each is cited to the code that shows it.

1. **Use the `math` module in the scalar core, not numpy.** Python's `math`
   calls the same C library as the C++ build. numpy's SIMD `exp` and `log`
   can move the last bit between processors
   (`matlab_itm/tests/reference/generator/README.md`, "Continuous check").
   numpy is allowed in `variability.py`, `terrain.py`, and `geodesic.py`,
   where the tolerance absorbs it.
1. **Accumulate in the C++ order.** Where the C++ adds in a loop, add in a
   Python loop or with `numpy.cumsum`, never with `sum()` over numpy arrays
   (pairwise) or `math.fsum` (exact). matlab_itm does this for the system
   height (`private/itm_p2p_core.m:55`), the horizon distances (`:336-337`),
   and the least-squares sums (`:423-425`). A `k*xi` form instead of
   repeated addition changed 22 of 740 results by up to 0.44 dB
   (matlab_itm `README.md`, "Vectorization").
1. **Keep the terrain-irregularity resampling as a loop.** Each step's
   rounding depends on the previous position (`ComputeDeltaH.cpp`;
   `itm_p2p_core.m:369-372`). Keep the C++ `float(i + 1.0)` cast with
   `numpy.float32`.
1. **Copy C semantics exactly**: `int()` truncates toward zero like the C++
   casts; write `fdim`, `MIN`, and `MAX` as small helpers that behave like
   the C macros with NaN (`itm_p2p_core.m:434` and `:889-909`).
1. **`nth_element` returns a value, not a sorted array.** Use
   `numpy.partition` or a full sort; both give the same order statistic.
1. **No fused multiply-add.** CPython doesn't fuse; don't add numba or C
   extensions to the core, because a fused build moved results by up to
   0.013 dB in matlab_itm (`docs/MODEL_REVIEW.md`, finding 4).

### Behavior to keep from matlab_itm

- **Fail loudly.** Invalid inputs raise `ItmError` with the NTIA code and a
  message that names the link. `on_error="nan"` returns NaN and the reason.
  No silent 1000 dB or default climate.
- **Validity checks** (`private/itm_validity.m`): the same ranges, the same
  caution conditions, and the same `validity="error" | "warn" | "off"`.
- **Defaults**: confidence 50 %, vertical polarization, ε 25, σ 0.02 S/m,
  mdvar 13, 30 m profile spacing, WInnForum climate rule.
- **One geometry pass for many percentages**: the link geometry is computed
  once, and only `Variability` runs per reliability and confidence.

### Dependencies

- Core (`p2p`, `area`, `lookups`): Python 3.10 or later and numpy.
- Terrain (`pip install python_itm[terrain]`): pyproj and tifffile. No GDAL,
  so it installs from wheels anywhere.
- Tests: pytest, and g++ for the oracle (the oracle tests skip when g++ is
  missing).

## Stages

```text
S0 scaffold + tests ─┬─> S1 core p2p ──> S2 area ──> S3 fuzz vs C++ ──┐
                     ├─> S4 vectorized variability (after S1) ────────┤
                     ├─> S5 climate + N0 lookups ─────────────────────┼─> S7 pathloss ─> S8 CLI + skill ─> S9 review ─> GATE
                     └─> S6 geodesic + terrain ───────────────────────┘
```

S5 and S6 read nothing from S1 to S4, so they can run in parallel with the
core work.

Each stage below gives the prompt to paste into Claude. Start every prompt
with: *"Read CLAUDE.md and PLAN.md in this repository, then do stage Sn."*

### S0: Scaffold, reference data, oracle, failing tests

- **Input**: this plan; matlab_itm at `a59880a`; NTIA/itm at `62168e6`.
- **Output**: `pyproject.toml`; the empty package; `tests/reference/`
  copied with a `SOURCES.md` that records the commit; `tests/oracle/build.sh`
  (compiles NTIA C++ into a shared library with the two `sed` fixes from
  `check_cpp_reference.sh`) and `tests/oracle/ntia.py` (ctypes wrapper);
  test files for S1 to S5; `tests/reference/parity_inputs.csv` and
  `tests/matlab/export_parity.m`, which writes `matlab_parity.csv` (see
  [Three-way agreement](#three-way-agreement)).
- **Check**:
  - `bash tests/oracle/build.sh && pytest tests/test_oracle.py` passes:
    the compiled C++ reproduces `rand_expected.csv` exactly.
  - `pytest tests/test_p2p_reference.py` runs and **fails** (no code yet).
    The failing run's output is saved in the commit message.
  - The tests are in their own commit, before any model code.

### S1: Point-to-point core

- **Input**: S0 tests; `NTIA/itm/src/*.cpp`.
- **Output**: `constants.py`, `errors.py`, `core.py`, `p2p.py` (scalar
  `Variability` for now).
- **Check**: `pytest tests/test_p2p_reference.py` passes on `rand` (740),
  `edge` (74), `branch` (41), and NTIA's own `p2p.csv` (5): return code,
  warning bits, and mode exactly equal; `A_db`, `A_ref`, `A_fs`, `delta_h`,
  horizon distances and angles, effective heights, and `N_s` within
  1 × 10⁻⁹ relative.

### S2: Area mode

- **Input**: S1 core; `area_cases.csv` and `area_expected.csv` (2,143
  rows); NTIA `area.csv` (5).
- **Output**: `area.py`, with the matlab_itm `itm_area_rev1` defaults
  (mdvar 3, random siting).
- **Check**: `pytest tests/test_area_reference.py` passes with the S1
  tolerances.

### S3: Fuzz against the C++

- **Input**: S1 and S2; the S0 oracle.
- **Output**: `tests/test_fuzz.py`, seeded, 100,000 point-to-point cases and
  20,000 area cases across the full input range, including invalid inputs.
- **Check**: no loss differs by more than 1 × 10⁻⁹ dB, and every C++
  error return raises `ItmError` with the same code. The test prints the
  worst case. Mark it `slow`; CI runs 5,000 cases.

### S4: Vectorized variability

- **Input**: S1.
- **Output**: `variability.py`; `p2p` and `area` accept arrays of
  reliability and confidence and return a reliability-by-confidence array.
- **Check**: for 50 reference links × 999 reliabilities × 3 confidences,
  the vectorized result equals a loop of the S1 scalar result to within
  1 × 10⁻¹⁰ dB, and 1,000 reliabilities take less than 5 times as long as
  one. The same arrays match matlab_itm's `itm_p2p_rev1` and
  `itm_area_rev1` rows in `matlab_parity.csv` to within 1 × 10⁻⁹ dB.

### S5: Climate and refractivity lookups

- **Input**: `matlab_itm/data/TropoClim.txt` and `N050.TXT` (SHA-256 in
  `matlab_itm/data/SOURCES.md`); `itm_radio_climate_rev1.m`,
  `itm_surface_refractivity_rev1.m`, `private/itm_maps.m`.
- **Output**: `lookups.py` and `data/` with a hash check at load.
- **Check**: `pytest tests/test_lookups.py` reproduces all 309 rows of
  `itu_lookup_expected.csv` exactly (climate) and within 1 × 10⁻¹² (N₀).
- **Open question**: ITU's terms on redistributing the map files outside an
  organization (`matlab_itm/data/SOURCES.md`). If they can't ship in a
  public package, download them on first use from the ITU URLs in that
  file and cache them.

### S6: Geodesic profile and terrain

- **Input**: `itm_terrain_profile_rev1.m`, `itm_terrain_elevation_rev1.m`,
  `private/itm_get_tile.m`, `private/itm_cache_dir.m`.
- **Output**: `geodesic.py`, `terrain.py`: the same sources, fallback order
  (3DEP, then GLO-30, then GLO-90), water rule, cache layout, atomic
  downloads, and `MATLAB_ITM_*` environment variables renamed
  `PYTHON_ITM_*`. Reuse a matlab_itm or itu_p2001 tile cache in place, as
  matlab_itm does.
- **Check**:
  - Offline: a small synthetic GeoTIFF fixture gives known elevations; the
    profile points match MATLAB `track2` points stored as a fixture to
    1 × 10⁻⁹ degrees.
  - Online (skipped without network): the Washington to Baltimore profile
    has 1,278 points and matches a profile exported from matlab_itm to
    within 1 × 10⁻⁵ m.
  - A missing land tile raises `ItmError` (`terrain:NoCoverage`), never 0 m.

### S7: Automatic path loss

- **Input**: S4, S5, S6; `itm_pathloss_rev1.m`, `itm_p2p_mechanism_rev1.m`.
- **Output**: `pathloss.py` and `mechanism.py`, returning loss, info,
  elevation angles, and the ITM 1.2.2 mode codes.
- **Check**: with the same cached tiles, the five matlab_itm fidelity links
  (3DEP, 110 km multi-tile, the coastal sea-rule path, Mount Washington,
  the Alps on Copernicus) at reliabilities 0.1 to 99.9 % match matlab_itm
  output, exported once to `tests/reference/matlab_links.csv`, within
  1 × 10⁻⁶ dB, and so do the 250 transmitters of
  `tests/demo_wrapper_small_set_rev1.m`. The README example
  (`[38.8895, -77.0353, 30]` to `[39.0458, -76.6413, 10]`, 2700 MHz)
  returns 178.61, 181.90, 184.56, 186.89, 188.79 dB to two decimals.

### S8: CLI and a Claude skill

- **Input**: S7.
- **Output**: `python -m python_itm` (JSON or CSV out); `skill/SKILL.md`, a
  skill that tells Claude how to install the package and answer path-loss
  questions with it.
- **Check**: a fresh virtual environment runs
  `pip install "git+https://github.com/nicklasorte/python_itm"` and the
  README examples with no error, and the CLI's numbers equal the API's.

### S9: Independent review

- **Input**: the finished code, this plan, and NTIA/itm. Not the build
  conversation.
- **Output**: a review in `docs/REVIEW.md`, made by a separate Claude
  agent that compares each `core.py` function with its C++ file and reruns
  every check.
- **Check**: the reviewer returns pass, or each finding is fixed and the
  affected stage check reruns.

### Gate

Nick approves before the first tagged release, before the package goes to
PyPI, and before the README claims parity with the C++.

## How a stage reports a failure

```text
UNIT      the stage or file that failed
VERDICT   fail
REASON    which check failed
EVIDENCE  expected vs. actual, with file and line
SCOPE     fix only this unit; don't touch anything else
```

Never redo a stage that already passed.

## Out of scope for version 1

- ITU-R P.452, P.2001, P.2108, P.2109, and TIREM. Each has its own MATLAB
  repo; the same plan shape would port them.
- 10 m terrain (`usgs3dep13`) and MathWorks' Longley-Rice comparison
  (`itm_matlab_lr_rev1`).
