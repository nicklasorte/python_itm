"""Shared test helpers: reference-file readers, tolerances, and the C++ oracle."""

from __future__ import annotations

import csv
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
REF = TESTS / "reference"
FIX = TESTS / "fixtures"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(TESTS))

# Offline tests need the ITU maps: use matlab_itm's copy (CLAUDE.md has builders
# clone it next to this repository) unless a maps folder is already set (RT-18).
_MAPS = REPO.parent / "matlab_itm" / "data"
if "PYTHON_ITM_MAPS_DIR" not in os.environ and (_MAPS / "TropoClim.txt").is_file() and (_MAPS / "N050.TXT").is_file():
    os.environ["PYTHON_ITM_MAPS_DIR"] = str(_MAPS)

# PLAN.md "Tolerances". The references were made on x86-64 Linux, where the
# port is bit-exact, so comparisons with the C++ require equality there (RT-19).
EXACT = platform.system() == "Linux" and platform.machine() in ("x86_64", "AMD64")
TOL_LOSS_DB = 0.0 if EXACT else 1e-9          # absolute, dB
TOL_INTERMEDIATE = 0.0 if EXACT else 1e-9     # times max(1, |expected|)
TOL_PUBLISHED_DB = 0.005    # NTIA's 2-decimal published values


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def read_pfls(path: Path) -> list[list[float]]:
    pfls = []
    with open(path) as f:
        for line in f:
            vals = [float(t) for t in line.strip().split(",") if t.strip()]
            if len(vals) > 2:
                pfls.append(vals)
    return pfls


EXPECTED_FIELDS = ["A_ref", "A_fs", "d_km", "delta_h", "dh0", "dh1", "he0", "he1", "th0", "th1", "N_s"]


def intermediate_tuple(iv) -> dict:
    """Map a python_itm IntermediateValues to the expected-file column names."""
    return {
        "A_ref": iv.A_ref__db, "A_fs": iv.A_fs__db, "d_km": iv.d__km, "delta_h": iv.delta_h__meter,
        "dh0": iv.d_hzn__meter[0], "dh1": iv.d_hzn__meter[1], "he0": iv.h_e__meter[0], "he1": iv.h_e__meter[1],
        "th0": iv.theta_hzn[0], "th1": iv.theta_hzn[1], "N_s": iv.N_s,
    }


def check_against_expected(call, exp: dict, label: str) -> None:
    """Run call(); compare with one expected row (columns as in tests/reference)."""
    from python_itm.errors import ItmError

    rtn = int(exp["rtn"])
    if rtn >= 1000:
        with pytest.raises(ItmError) as ei:
            call()
        assert ei.value.code == rtn, f"{label}: error code {ei.value.code}, expected {rtn}"
        return
    res = call()
    assert res.rtn == rtn, f"{label}: rtn {res.rtn}, expected {rtn}"
    assert res.warnings == int(exp["warnings"]), f"{label}: warnings {res.warnings:#x}, expected {int(exp['warnings']):#x}"
    assert res.intermediate.mode == int(exp["mode"]), f"{label}: mode {res.intermediate.mode}, expected {int(exp['mode'])}"
    assert abs(res.A_db - exp["A_db"]) <= TOL_LOSS_DB, f"{label}: A_db {res.A_db!r}, expected {exp['A_db']!r}"
    got = intermediate_tuple(res.intermediate)
    for k in EXPECTED_FIELDS:
        tol = (TOL_LOSS_DB if k in ("A_ref", "A_fs") else TOL_INTERMEDIATE * max(1.0, abs(exp[k])))
        assert abs(got[k] - exp[k]) <= tol, f"{label}: {k} {got[k]!r}, expected {exp[k]!r}"


@pytest.fixture(scope="session")
def oracle():
    """The compiled NTIA C++ (tests/oracle). Built on first use; skips with no compiler."""
    from oracle import ntia

    if not ntia.library_path().exists():
        ntia_dir = REPO.parent / "ntia_itm"
        if not ntia_dir.exists():
            pytest.skip("NTIA/itm clone not found at ../ntia_itm (see CLAUDE.md)")
        try:
            subprocess.run(["bash", str(TESTS / "oracle" / "build.sh"), str(ntia_dir)], check=True,
                           capture_output=True, text=True)
        except (OSError, subprocess.CalledProcessError) as e:
            pytest.skip(f"could not build the C++ oracle: {e}")
    ntia.load()
    return ntia
