# python_itm

A pure-Python port of the NTIA/ITS Irregular Terrain Model (ITM,
Longley-Rice) version 1.4, point-to-point and area mode, with automatic
terrain, radio climate, and refractivity.

**Status: planned.** The build plan is in [PLAN.md](PLAN.md). No code has
been written yet.

## Why Python

[matlab_itm](https://github.com/nicklasorte/matlab_itm) needs MATLAB or the
MATLAB Runtime. A Python version runs anywhere, including inside Claude's
own sandbox, so Claude can compute ITM path loss directly in a chat or a
Claude Code session, with no license and no compiled code.

## Build it with Claude

The plan is written so that anyone can build the package by pointing Claude
at this repository.

1. Open Claude Code, or a Claude chat that can run a shell, with this
   repository attached or cloned.
1. Paste this prompt, with the stage you want:

   ```text
   Read CLAUDE.md and PLAN.md in this repository, then do stage S0.
   ```

1. When the stage's check passes, Claude commits and updates the table
   below. Start the next stage the same way. S5 and S6 can run in parallel
   with S1 to S4. S0b needs a person with MATLAB; S4, S6, and S7 can't
   pass until it's done.

## Stage status

| Stage | What it builds | Status | Commit |
| --- | --- | --- | --- |
| S0 | Scaffold, reference data, C++ oracle, failing tests | Not started | |
| S0b | MATLAB exports (run by Nick, needs MATLAB R2025b) | Not started | |
| S1 | Point-to-point core | Not started | |
| S2 | Area mode | Not started | |
| S3 | Fuzz against the C++ | Not started | |
| S4 | Vectorized reliability and confidence | Not started | |
| S5 | Radio climate and N₀ lookups | Not started | |
| S6 | Geodesic profile and terrain | Not started | |
| S7 | Automatic path loss | Not started | |
| S8 | CLI and Claude skill | Not started | |
| S9 | Independent review | Not started | |

## Credits

The model is NTIA/ITS's: this port follows the C++ reference
implementation at [NTIA/itm](https://github.com/NTIA/itm), a work of the
U.S. Government. Changes from that code are a translation to Python; any
other change is listed in this README when it's made. The reference cases,
ITU map handling, and terrain rules come from
[matlab_itm](https://github.com/nicklasorte/matlab_itm).
