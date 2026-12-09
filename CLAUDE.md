# Rules for Claude in python_itm

This repository is a pure-Python port of the NTIA/ITS ITM v1.4. The build
plan is in `PLAN.md`. Read it before any work.

## Before you start a stage

1. Read `PLAN.md`, including the floating-point rules.
1. Clone the two sources at the pinned commits, next to this repository:
   - `git clone https://github.com/NTIA/itm ../ntia_itm`, then check out
     `62168e6`.
   - `git clone https://github.com/nicklasorte/matlab_itm ../matlab_itm`,
     then check out `a59880a`.
1. Confirm which stages already pass: run
   `pytest -m "not slow and not online"` and read the status table in
   `README.md`.
1. Write the stage's pass condition as a test before the code, commit it,
   and run it once to show that it fails.

## While you work

- Port from the C++ (`../ntia_itm/src`). Use the MATLAB port only for the
  reference data, the terrain and lookup rules, and the lessons in
  `PLAN.md`. Where the two disagree, the C++ wins; report the difference.
- Keep one Python function per NTIA function, with NTIA's names in
  snake_case and the C++ file named in the docstring.
- Change only the files that the stage lists. Never edit or add files in
  `tests/reference/`; it's copied from matlab_itm and checked by hash. Put
  anything this repository makes in `tests/fixtures/`.
- You can't run MATLAB. Checks that need `tests/fixtures/matlab/` wait for
  stage S0b, which Nick runs. Build those stages, leave the MATLAB checks
  failing, and don't mark the stage done.
- Follow the floating-point rules in `PLAN.md` literally, in particular:
  no `numpy.float32` in `compute_delta_h`, no `sum()` or `numpy.sum` in the
  core, and `pow(x, 2)` becomes `x*x`.
- Try a stage at most three times. If the check still fails, stop and
  report it in the format in `PLAN.md`.

## Before you finish a stage

1. Run the stage's check and the checks of every earlier stage.
1. Update the status table in `README.md` with the stage, the commit, and
   the check result.
1. Commit with a message that names the stage, for example
   `S2: area mode, 2143/2143 reference cases pass`.

## Writing

Follow the Google developer documentation style guide: sentence-case
headings, second person, active voice, and numbered steps.
