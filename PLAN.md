# Build plan: python_itm

This plan builds a pure-Python port of the NTIA/ITS Irregular Terrain Model
(ITM, Longley-Rice) version 1.4. It's written so that anyone can point
Claude (Claude Code, or a Claude chat with a shell) at this repository and
build it stage by stage. Each stage has an input, an output, and a pass
condition that a script checks. A stage isn't done until its check passes.

Status: **plan only.** No stage has started. Revised after the red team
review in [reviews/red-team/2026-12-08-plan.md](reviews/red-team/2026-12-08-plan.md);
finding IDs (RT-nn) mark what each fix answers.

## Goal

A Python package that:

- Matches the NTIA C++ ITM on every stored reference case within the
  [tolerances](#tolerances), with identical return codes, warning flags,
  and propagation modes.
- Runs anywhere Python runs, including Claude's own sandbox, with no
  MATLAB license and no compiled code.
- Takes the same minimal inputs as
  [matlab_itm](https://github.com/nicklasorte/matlab_itm):
  `[lat, lon, height]` for each end, frequency, and an array of
  reliabilities. It finds the terrain, radio climate, and refractivity
  itself.

### Tolerances

One definition, used everywhere in this plan (RT-11):

| Quantity | Tolerance |
| --- | --- |
| Loss (`A_db`, `A_ref`, `A_fs`), Python vs. C++ or MATLAB core | \|Δ\| ≤ 1 × 10⁻⁹ dB, absolute |
| Intermediate values (Δh, horizon distances and angles, effective heights, `N_s`) | \|Δ\| ≤ 1 × 10⁻⁹ × max(1, \|expected\|) |
| Return code, warning bits, propagation mode, radio climate | Exactly equal |
| Sea-level refractivity N₀ | \|Δ\| ≤ 1 × 10⁻⁸ N-units vs. `itu_lookup_expected.csv` (changed from 10⁻¹² in S5: the file stores 12 decimals from the WInnForum code, and the largest difference is 3.3 × 10⁻¹⁰; matlab_itm uses 10⁻⁸, `tests/test_itm_geo_rev1.m`:52) |
| Profile point coordinates | \|Δ\| ≤ 1 × 10⁻⁹ degrees |
| Terrain elevation | \|Δ\| ≤ two float32 ulps, or 1 × 10⁻⁵ m near sea level (changed in S7: MATLAB interpolates single-precision data, and a different order of single-precision operations differs by up to two ulps, 1.5 × 10⁻⁵ m at 64-128 m; 36 of 201,323 points) |
| End-to-end loss with terrain, Python vs. MATLAB | Re-registered in S7; see [S7](#s7-automatic-path-loss) |
| NTIA's published `A__db` values | \|Δ\| ≤ half the last printed digit: 0.005 dB for `p2p.csv` (2 decimals), 0.05 dB for `area.csv` (1 decimal; corrected in S0) |

Exact matches with the C++ are required on x86-64 Linux (glibc), where the
references were made. On macOS, Windows, and ARM, the tolerances above
apply, and the S3 fuzz reports the largest difference (RT-08).

Corrected in S10 (2026-12-09): "x86-64 Linux" was too broad. The stored
references reproduce exactly only with glibc 2.39 and g++ 13 (Ubuntu 24.04).
On glibc 2.43 with g++ 15, libm and the compiled C++ each move some results
by 1 ulp (about 10⁻¹⁴ dB), so CI that tracked `ubuntu-latest` failed on every
push from S0 on. Comparisons with stored outputs are now exact only where a
libm fingerprint matches the reference machine's
(`tests/fixtures/libm_fingerprint.txt`), and 10⁻⁹ elsewhere; CI is pinned
to `ubuntu-24.04`.

### Done means

All of the following pass on a clean clone. Each item says how it runs;
a test that skips doesn't count (RT-11).

1. `pytest` passes, with no skips other than those listed here.
1. Stages S0 to S8 each pass their check (see [Stages](#stages)).
1. `pytest -m slow` passes once on x86-64 Linux: the full 120,000-case S3
   fuzz, with no mismatch above tolerance and no mismatched error code.
1. `pytest -m online` passes once with network access: the S6 and S7
   online checks.
1. `python -m python_itm.parity` shows every row of the
   [three-way agreement](#three-way-agreement) table within tolerance.
1. An independent review (S9) returns pass.

Limit: three passes per stage. If a stage still fails after three passes,
stop and report what failed. Don't start the next stage on bad output.

## Sources

| Source | What it provides | Pin |
| --- | --- | --- |
| [NTIA/itm](https://github.com/NTIA/itm) | The C++ reference implementation. **The port follows this code, line by line.** Also NTIA's published examples, `p2p.csv` and `area.csv`. | `62168e6` (2026-11-23). Its `src/` and `include/` are identical to `183ad95`, the commit matlab_itm was validated against; the only later change is `LICENSE.md`. |
| [nicklasorte/matlab_itm](https://github.com/nicklasorte/matlab_itm) | The reference case files, the case generators, the ITU map files, the terrain and lookup rules, and the vectorization lessons. | `a59880a` (2026-11-21) |
| NTIA Report 82-100 and the ITM v1.2.2 algorithm notes | Background on the model. Not needed to port the code. | — |

NTIA's software is a work of the U.S. Government and isn't subject to
copyright in the United States (`NTIA/itm/LICENSE.md`). NTIA asks that
derivative works say what changed and acknowledge NTIA; the README does both.

### When a source changes

The pins are deliberate (RT-12). Don't move a pin inside a stage.

- **NTIA/itm:** a weekly CI job (see [CI](#ci)) diffs NTIA's `src/` and
  `include/` against the pin. If they change, open an issue; a person decides
  whether to re-pin, then the S0 oracle and S1 to S3 checks rerun.
- **matlab_itm:** re-pin only after the C++ reference files in
  `tests/reference/` pass their hash check against the new commit, and S0b
  is rerun so `tests/fixtures/matlab/` records the new commit.

### Feasibility, checked 2026-12-08

Run in Claude's Linux sandbox (x86-64, g++ 13.3, numpy 2.5.3, Python 3.13),
before any port code was written:

- `matlab_itm/tests/reference/generator/check_cpp_reference.sh` built the
  NTIA C++ at `62168e6` and reproduced every stored reference file: 740
  random point-to-point cases, 74 edge cases, 41 branch cases, and 2,143
  area cases, each with a largest relative difference of 0.
- Python's `math` functions (`exp`, `log`, `log10`, `pow`, `sqrt`, `atan`,
  `sin`, `cos`) and complex `sqrt`, division, and `abs` matched the g++
  build bit for bit on 300,000 and 200,000 random inputs. The exception is
  `pow(x, 2)`, which g++ compiles to `x*x` (see rule 1).
- An HTTPS request to the USGS 3DEP tile bucket
  (`prd-tnm.s3.amazonaws.com`) returned 200, and `pip` could download
  `pyproj` and `tifffile`. Network access differs between environments, so
  every terrain test also has an offline path (see S6).

## Three-way agreement

The NTIA C++, matlab_itm, and python_itm must give the same results on the
same inputs. Each pair is checked directly, not only through the third.

| Comparison | Inputs | Tolerance | Where it's checked |
| --- | --- | --- | --- |
| C++ vs. MATLAB | 740 + 74 + 41 point-to-point and 2,143 area reference cases | Claimed 4 × 10⁻¹³ dB on the 740 random cases (matlab_itm `README.md`:10); asserted 1 × 10⁻⁹ dB on all cases (`tests/test_itm_p2p_rev1.m`, `tests/test_itm_area_rev1.m`:42). Measured in S0b on all 2,821 successful cases: 1.8 × 10⁻¹² dB (RT-07). | matlab_itm tests on Nick's Mac; `tests/test_matlab_core_cases.py` |
| C++ vs. Python | The same cases, NTIA's 10 published cases, and 120,000 fuzzed cases | [Tolerances](#tolerances); same return code, warnings, and mode | S1, S2, S3 |
| MATLAB vs. Python, core | The same reference cases, run through `itm_p2p_rev1` and `itm_area_rev1` with arrays of reliability and confidence | 1 × 10⁻⁹ dB | S4 |
| MATLAB vs. Python, end to end | Lookups on 309 points; the five fidelity links, the README example, and 250 transmitters around one receiver, on the same terrain tiles, reliabilities 0.1 to 99.9 % | Climate exact; N₀ 1 × 10⁻⁸ N-units; loss 1 × 10⁻⁶ dB | S5, S7 |

All MATLAB outputs come from one gated stage, [S0b](#s0b-matlab-exports-gated-run-by-nick),
because a builder without MATLAB can't make them (RT-02).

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
    data/              ITU map files, or empty if S5 decides to download them
tests/
    reference/         copied unchanged from matlab_itm/tests/reference at a59880a;
                       SHA256SUMS lists these files only
    fixtures/
        ntia/          p2p.csv, pfls.csv, area.csv copied from NTIA/itm at 62168e6
        matlab/        S0b outputs, each recording the matlab_itm commit
        terrain/       small synthetic GeoTIFF for offline terrain tests
        links/         fidelity_links.csv and tiles.sha256 (S0b)
    oracle/            build script and ctypes wrapper for the NTIA C++ (tests only)
    matlab/            export_fixtures_rev1.m (written in S0, run in S0b)
    test_*.py
```

`tests/reference/` holds only files that matlab_itm owns, and its hash
check covers only those files. Everything this repository makes goes in
`tests/fixtures/` (RT-03).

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

### Entry points and error codes

Port these mappings exactly; the oracle and the tests use them (P8 in the
review):

- `ITM_P2P_CR` and `ITM_AREA_CR` call the TLS functions with
  `time = reliability`, `location = 50`, and `situation = confidence`
  (`itm_p2p.cpp`, `itm_area.cpp`).
- The CR functions remap two return codes: 1003 (invalid time) becomes
  1007 (invalid reliability), and 1005 (invalid situation) becomes 1006
  (invalid confidence) (`include/Errors.h`:12-16).
- The oracle calls the `_Ex` variants (`ITM_P2P_TLS_Ex`, `ITM_P2P_CR_Ex`,
  `ITM_AREA_TLS_Ex`, `ITM_AREA_CR_Ex`) so intermediate values can be
  compared.

### Floating-point rules

These rules come from the matlab_itm port and from the red team tests.
Breaking any of them changed results.

1. **Use the `math` module in the scalar core, not numpy.** Python's `math`
   calls the same C library as the C++ build and matched it bit for bit (see
   [Feasibility](#feasibility-checked-2026-12-08)). numpy's SIMD `exp` and
   `log` can move the last bit between processors
   (`matlab_itm/tests/reference/generator/README.md`, "Continuous check").
   **Translate C++ `pow(x, 2)` as `x*x`**, never `x**2` or
   `math.pow(x, 2)`: g++ compiles `pow(x, 2)` to a multiply, and the forms
   differ in about 1 of 1,250 inputs (RT-09). Other `pow` calls become
   `math.pow`. numpy is allowed in `variability.py`, `terrain.py`, and
   `geodesic.py`, where the tolerance absorbs it.
1. **Accumulate in the C++ order.** Where the C++ adds in a loop, use an
   explicit Python loop or `numpy.cumsum` only. Never use `numpy.sum`,
   `ndarray.sum`, builtin `sum()` on floats, or `math.fsum`: `numpy.sum` adds
   pairwise, and builtin `sum()` compensates float sums from Python 3.12 on,
   so its result depends on the Python version (RT-06). matlab_itm adds in
   order for the system height (`private/itm_p2p_core.m`:55), the horizon
   distances (`:336-337`), and the least-squares sums (`:423-425`). A `k*xi`
   form instead of repeated addition changed 22 of 740 results by up to
   0.44 dB (matlab_itm `README.md`, "Vectorization").
1. **Keep the terrain-irregularity resampling as a loop.** Each step's
   rounding depends on the previous position (`ComputeDeltaH.cpp`;
   `itm_p2p_core.m`:369-372). Translate the C++ `x_start -= float(i + 1.0)`
   as `x_start -= float(i + 1)`. The C++ cast to single precision is exact
   for any index below 2²⁴, so it changes nothing. **Don't use
   `numpy.float32`**: under numpy 2 promotion rules, `x -= np.float32(...)`
   turns `x` into a float32 and corrupts Δh (RT-05).
1. **Copy C semantics exactly.** `int()` truncates toward zero like the C++
   casts. Port `std::fdim` (used in `QuickPfl.cpp` and
   `LinearLeastSquaresFit.cpp`; NaN in gives NaN out) and the `DIM` macro
   (`include/itm.h`:13, used in `LongleyRice.cpp`; NaN in gives 0) as two
   separate helpers. Port `MIN` and `MAX` as the macros
   (`itm_p2p_core.m`:434 and :889-909) (RT-10).
1. **`nth_element` returns a value, not a sorted array.** Use
   `numpy.partition` or a full sort; on finite data both give the same order
   statistic. They can differ when the data has NaN, which the input rule
   below prevents.
1. **No fused multiply-add.** CPython doesn't fuse; don't add numba or C
   extensions to the core, because a fused build moved results by up to
   0.013 dB in matlab_itm (`docs/MODEL_REVIEW.md`, finding 4).

### Non-finite inputs

The C++ doesn't check terrain or numeric inputs for NaN or infinity, so its
behavior there can't be matched. Python raises `ItmError` with code
`python:NonFiniteInput` for any NaN or infinite profile value, height,
frequency, or percentage. This is an addition to the C++, listed in the
README. The S3 fuzz uses finite inputs only (RT-10).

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
- Tests: pytest, and a C++ compiler for the oracle (the oracle tests skip
  when none is found, and that skip doesn't count toward "Done").

### CI

GitHub Actions, on `ubuntu-24.04` x86-64 (RT-12; pinned in S10, see "Tolerances"):

- On every push: build the oracle, then `pytest -m "not slow and not online"`.
- Weekly: `pytest -m slow` (the full fuzz), `pytest -m online`, and a diff
  of NTIA/itm `src/` and `include/` against the pin.
- On `macos-latest` and `windows-latest`, weekly and informational: the
  same tests with the cross-platform tolerances.

## Stages

```text
S0 scaffold + tests ─┬─> S1 core p2p ─┬─> S2 area ─┬─> S3 fuzz vs C++ ───────────────┐
                     │                └────────────┴─> S4 vectorized variability ───┤
                     ├─> S5 climate + N0 lookups ───────────────────────────────────┼─> S7 pathloss ─> S8 CLI + skill ─> S9 review ─> GATE
                     ├─> S6 geodesic + terrain ─────────────────────────────────────┤
                     └─> S0b MATLAB exports (Nick) ──> S4, S6, S7 ──────────────────┘
```

S4 needs S1 and S2, because it vectorizes both modes (RT-12). S5 and S6
read nothing from S1 to S4, so they can run in parallel with the core work.
S4, S6, and S7 also need S0b; until S0b is done, build them but leave their
MATLAB checks failing, and don't mark them done.

Each stage below gives the prompt to paste into Claude. Start every prompt
with: *"Read CLAUDE.md and PLAN.md in this repository, then do stage Sn."*

### S0: Scaffold, reference data, oracle, failing tests

- **Input**: this plan; matlab_itm at `a59880a`; NTIA/itm at `62168e6`.
- **Output**:
  - `pyproject.toml` with pytest markers `slow` and `online`; the empty
    package.
  - `tests/reference/`, copied unchanged, with `SOURCES.md` (the commit) and
    `SHA256SUMS`.
  - `tests/fixtures/ntia/`: `p2p.csv`, `pfls.csv`, and `area.csv` from
    NTIA/itm (RT-04).
  - `tests/oracle/build.sh`: copies NTIA `src/` and `include/`, applies the
    two fixes from `check_cpp_reference.sh` (include paths and the DLL
    export) with a `sed` that works on Linux and macOS, and compiles with
    `-O2 -ffp-contract=off -fPIC -shared` into `libitm.so`, `libitm.dylib`,
    or `itm.dll` by platform (RT-08). `tests/oracle/ntia.py`: a ctypes
    wrapper for the four `_Ex` functions.
  - `tests/matlab/export_fixtures_rev1.m`: the script for S0b (see below).
    Claude can't run it; say so in the commit message.
  - Test files for S1 to S7, each failing.
- **Check**:
  - `bash tests/oracle/build.sh && pytest tests/test_oracle.py` passes: on
    x86-64 Linux, the oracle reproduces all four `*_expected.csv` files in
    `tests/reference/` exactly.
  - `pytest tests/test_reference_hashes.py` passes.
  - `pytest tests/test_p2p_reference.py` runs and **fails** (no code yet).
    The failing run's output is saved in the commit message.
  - The tests are in their own commit, before any model code.

### S0b: MATLAB exports (gated, run by Nick)

A person with MATLAB R2025b runs this stage; Claude can't (RT-02).

- **Input**: `tests/matlab/export_fixtures_rev1.m` from S0; matlab_itm at
  `a59880a`; matlab_itu_p452 for the 250-transmitter set.
- **Before running**: Nick fills in `tests/fixtures/links/fidelity_links.csv`
  with the five fidelity links that matlab_itm `README.md`:509-510 names
  (3DEP, 110 km multi-tile, the coastal sea-rule path, Mount Washington, and
  the Alps on Copernicus): TX and RX latitude, longitude, height, and
  terrain source. Their coordinates aren't recorded anywhere in matlab_itm
  (RT-01).
- **Output**, all in `tests/fixtures/matlab/`, each with a header line that
  records the matlab_itm commit and MATLAB release:
  - `core_parity.csv`: `itm_p2p_rev1` and `itm_area_rev1` on the reference
    cases with reliability and confidence arrays (S4), plus the C++ vs.
    MATLAB difference on all cases (RT-07).
  - `profile_points.csv`: `track2` points for three links (S6 offline).
  - `profile_dc_baltimore.csv`: the Washington to Baltimore profile, 1,278
    points (S6 online).
  - `links.csv`: losses for the five links, the README example, and the 250
    transmitters at reliabilities 0.1, 1, 10, 50, 90, 99, and 99.9 % (S7).
  - `tests/fixtures/links/tiles.sha256`: the name and SHA-256 of every
    terrain tile these runs read, so Python can confirm it uses the same
    tiles (RT-12).
- **Check**: `pytest tests/test_fixtures_matlab.py` confirms each file
  exists, parses, and records the pinned matlab_itm commit.

### S1: Point-to-point core

- **Input**: S0 tests; `NTIA/itm/src/*.cpp`.
- **Output**: `constants.py`, `errors.py`, `core.py`, `p2p.py` (scalar
  `Variability` for now).
- **Check**: `pytest tests/test_p2p_reference.py` passes at the
  [tolerances](#tolerances):
  - `rand` (740), `edge` (74), and `branch` (41) against
    `tests/reference/*_expected.csv`: return code, warnings, mode, loss, and
    intermediate values.
  - NTIA's `p2p.csv` (5) against the oracle's outputs for the same inputs,
    and against the published `A__db` to ±0.005 dB (RT-04). matlab_itm
    uses the same 0.005 dB check (`tests/test_itm_p2p_rev1.m`:65).

### S2: Area mode

- **Input**: S1 core; `tests/reference/area_cases.csv` and
  `area_expected.csv` (2,143 rows); `tests/fixtures/ntia/area.csv` (5).
- **Output**: `area.py`, with the matlab_itm `itm_area_rev1` defaults
  (mdvar 3, random siting).
- **Check**: `pytest tests/test_area_reference.py` passes: the 2,143 rows as
  in S1, and NTIA's 5 rows against the oracle and to ±0.05 dB (`area.csv`
  prints one decimal).

### S3: Fuzz against the C++

- **Input**: S1 and S2; the S0 oracle.
- **Output**: `tests/test_fuzz.py`, seeded with 20261208: 100,000
  point-to-point cases and 20,000 area cases. Inputs are drawn uniformly
  over each NTIA hard limit plus 10 % beyond it on each side (heights, N₀,
  frequency, percentages, ε, σ, mdvar, climate, polarization, siting), so
  every error return is hit. Profiles come from `tests/reference/rand_pfls.csv`.
  Finite inputs only (RT-10, RT-12).
- **Check**: every case matches at the [tolerances](#tolerances), and every
  C++ error return raises `ItmError` with the same code. The test prints the
  worst case. Marked `slow`; the default run uses the first 5,000 cases.

### S4: Vectorized variability

- **Input**: S1, S2, and S0b.
- **Output**: `variability.py`; `p2p` and `area` accept arrays of
  reliability and confidence and return a reliability-by-confidence array.
- **Check**:
  - For 50 reference links × 999 reliabilities × 3 confidences, the
    vectorized result equals a loop of the S1 scalar result to within
    1 × 10⁻¹⁰ dB.
  - 1,000 reliabilities take less than 5 times as long as one.
  - The arrays match `tests/fixtures/matlab/core_parity.csv` to within
    1 × 10⁻⁹ dB.

### S5: Climate and refractivity lookups

- **Input**: `matlab_itm/data/TropoClim.txt` and `N050.TXT` (SHA-256 in
  `matlab_itm/data/SOURCES.md`); `itm_radio_climate_rev1.m`,
  `itm_surface_refractivity_rev1.m`, `private/itm_maps.m`.
- **Output**: `lookups.py`, with a hash check when the maps load.
- **Decision**: Nick decided on 2026-12-08 to ship the two map files in
  `src/python_itm/data/` (SHA-256 checked at load). The ITU download remains
  as a fallback if the packaged copies are missing.
- **Check**: `pytest tests/test_lookups.py` reproduces all 309 rows of
  `itu_lookup_expected.csv`: climate exactly, N₀ within 1 × 10⁻⁸ N-units.
  The test uses a cached copy so it runs offline after the first download.

### S6: Geodesic profile and terrain

- **Input**: `itm_terrain_profile_rev1.m`, `itm_terrain_elevation_rev1.m`,
  `private/itm_get_tile.m`, `private/itm_cache_dir.m`; S0b profile fixtures.
- **Output**: `geodesic.py`, `terrain.py`: the same sources, fallback order
  (3DEP, then GLO-30, then GLO-90), water rule, cache layout, atomic
  downloads, and `MATLAB_ITM_*` environment variables renamed
  `PYTHON_ITM_*`. Reuse a matlab_itm or itu_p2001 tile cache in place, as
  matlab_itm does.
- **Check**:
  - Offline: `tests/fixtures/terrain/` gives known elevations; the profile
    points match `tests/fixtures/matlab/profile_points.csv` to within
    1 × 10⁻⁹ degrees.
  - Online (`-m online`): the Washington to Baltimore profile matches
    `profile_dc_baltimore.csv` point for point (1,278 points) to within
    1 × 10⁻⁵ m, after the tiles match `tiles.sha256`.
  - A missing land tile raises `ItmError` (`terrain:NoCoverage`), never 0 m.

### S7: Automatic path loss

- **Input**: S4, S5, S6, and S0b; `itm_pathloss_rev1.m`,
  `itm_p2p_mechanism_rev1.m`.
- **Output**: `pathloss.py` and `mechanism.py`, returning loss, info,
  elevation angles, and the ITM 1.2.2 mode codes.
- **Check, as registered**: the links match MATLAB within 1 × 10⁻⁶ dB.
  **This can't be met, and was re-registered** after diagnosis:
  - Python's core run on MATLAB's own profile, climate, and N₀ for all 251
    links matches MATLAB to 5.7 × 10⁻¹⁴ dB, so the model isn't the cause.
  - Python's profiles match MATLAB's to the last few bits: the same point
    counts, spacing within 1.7 × 10⁻¹¹ (relative; pyproj vs. MATLAB's
    geodesic), elevations within two float32 ulps.
  - 18 of 251 links still differ by 0.00015 to 0.048 dB. Every one has a
    terrain horizon at a multiple of 10 profile intervals, so in
    `QuickPfl.cpp` `d_start = 0.1 * d_hzn` is an exact multiple of the
    spacing, and `int(d_start / xi)` in `LinearLeastSquaresFit.cpp` is decided
    by the last bit of the spacing. Swapping only the spacing between the
    MATLAB and Python profiles moves the loss between the two values. The
    same knife edge exists in the NTIA C++ and in matlab_itm (for example,
    between MATLAB on two platforms); about 7 % of these links sit on it.
- **Check, re-registered** (`tests/test_pathloss.py`):
  1. The model on MATLAB's exported profiles, climate, and N₀
     (`tests/fixtures/matlab/link_profiles.csv.gz`) matches MATLAB's loss
     within 1 × 10⁻⁹ dB on all 251 links (offline).
  1. With network access and the same tiles: every profile has MATLAB's
     point count, spacing within 1 × 10⁻¹⁰ (relative), and elevations
     within the [tolerance](#tolerances); climate is equal and N₀ within
     1 × 10⁻⁸.
  1. End-to-end loss is within 1 × 10⁻⁵ dB on every link except those on
     the truncation knife edge (`0.1 * d_hzn / xi` within 1 × 10⁻⁹ of an
     integer), which are counted and must stay under 0.1 dB.
  1. The README example (`[38.8895, -77.0353, 30]` to
     `[39.0458, -76.6413, 10]`, 2700 MHz, reliabilities `[1 10 50 90 99]`)
     returns 178.61, 181.90, 184.56, 186.89, and 188.79 dB to two decimals.
- **Result**: all pass. 233 links within 1 × 10⁻⁵ dB (worst 4.2 × 10⁻⁶);
  18 on the knife edge (worst 0.048 dB).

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
- **Output**: a review in `reviews/red-team/`, made by a separate Claude
  agent that compares each `core.py` function with its C++ file, reruns
  every check, and runs a mutation check on the tests.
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
