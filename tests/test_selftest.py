"""Self-test, app, CLI, and DTED ports of matlab_itm (itm_selftest_rev1, itm_app_rev1,
itm_cli_rev1, itm_dted_tiles_rev1). Written before the code."""

import hashlib
import shutil
import struct
import subprocess
import sys

import numpy as np
import pytest

from conftest import REF, REPO

# The 12 names, word for word, from matlab_itm a59880a itm_selftest_rev1.m lines 33-44.
NAMES = [
    "ITU maps load",
    "NTIA published example and table",
    "NTIA p2p.csv cases",
    "740 cases vs NTIA C++ ITM v1.4",
    "41 branch cases vs NTIA C++ ITM v1.4",
    "2,143 area-mode cases vs NTIA C++ ITM v1.4",
    "Reliability vector equals scalar calls",
    "Climate and N0 vs WInnForum (309 points)",
    "Input errors raise ITM identifiers",
    "Terrain: 3DEP profile (network)",
    "Terrain: Copernicus and ocean (network)",
    "End-to-end path loss (network)",
]
DATA = REPO / "src" / "python_itm" / "selftest_data"
DATA_FILES = ["ntia_example_pfl.txt", "ntia_p2p.csv", "ntia_pfls.csv", "rand_cases.csv", "rand_expected.csv",
              "rand_pfls.csv", "branch_cases.csv", "branch_expected.csv", "branch_pfls.csv", "area_cases.csv",
              "area_expected.csv", "itu_lookup_expected.csv"]


def test_packaged_data_is_byte_identical_to_tests_reference():
    # The package copy can't drift from the hashed matlab_itm reference files.
    for name in DATA_FILES:
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == \
            hashlib.sha256((REF / name).read_bytes()).hexdigest(), name


def test_offline_selftest_passes_with_matlab_names():
    import python_itm

    seen = []
    passed, results = python_itm.itm_selftest_rev1(network=False, progress=seen.append)
    assert [r["name"] for r in results] == NAMES
    assert [r["name"] for r in seen] == NAMES                 # progress gets every row, in order
    assert set(results[0]) == {"name", "status", "detail", "seconds"}
    status = [r["status"] for r in results]
    assert status == ["PASS"] * 9 + ["SKIP"] * 3, [(r["name"], r["detail"]) for r in results if r["status"] != "PASS"]
    assert all(r["detail"] == "network checks turned off" for r in results[9:])
    assert passed is True
    # Check 2's detail is MATLAB's sentence; check 9 names all six inputs.
    assert results[1]["detail"] == "3x3 table and intermediate values match NTIA"
    assert results[8]["detail"].startswith("6 invalid inputs")


def test_planted_wrong_value_fails_only_that_check(tmp_path):
    import python_itm

    ref = tmp_path / "ref"
    shutil.copytree(DATA, ref)
    lines = (ref / "rand_expected.csv").read_text().splitlines()
    cols = lines[1].split(",")
    cols[3] = repr(float(cols[3]) + 1e-6)   # case 0 A_db 189.964... -> +1e-6 dB: beyond 1e-9, so check 4 fails
    lines[1] = ",".join(cols)
    (ref / "rand_expected.csv").write_text("\n".join(lines) + "\n")
    passed, results = python_itm.itm_selftest_rev1(network=False, reference_dir=ref)
    by = {r["name"]: r for r in results}
    assert passed is False
    assert by["740 cases vs NTIA C++ ITM v1.4"]["status"] == "FAIL"
    assert "1e-09" in by["740 cases vs NTIA C++ ITM v1.4"]["detail"] or "1e-9" in by["740 cases vs NTIA C++ ITM v1.4"]["detail"]
    # Check 7 also reads rand_expected; case 0 has time 76.95 and a group needs 5 rows, so it may fail too.
    others = [r["status"] for r in results if r["name"] not in
              ("740 cases vs NTIA C++ ITM v1.4", "Reliability vector equals scalar calls")]
    assert others == ["PASS"] * 7 + ["SKIP"] * 3       # 12 checks minus the 2 excluded: 7 offline + 3 network


def test_missing_reference_raises():
    import python_itm

    with pytest.raises(python_itm.ItmError) as e:
        python_itm.itm_selftest_rev1(network=False, reference_dir=REPO / "no_such_dir")
    assert e.value.code == "itm:selftest:NoReference"


def test_app_selftest_flag_and_cli_exit_codes():
    import python_itm

    assert python_itm.itm_app_rev1("--selftest", "--offline") is True
    r = subprocess.run([sys.executable, "-m", "python_itm", "selftest", "--offline"], capture_output=True, text=True,
                       cwd=REPO, env={"PYTHONPATH": str(REPO / "src"), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("ITM v1.4 point-to-point (Python port): self-test")
    assert "PASSED: 9 passed, 3 skipped" in r.stdout
    with pytest.raises(python_itm.ItmError) as e:
        python_itm.itm_app_rev1("--bogus")
    assert e.value.code == "itm:app:BadArgument"


def test_cli_rev1_arguments():
    import python_itm

    # Text arguments as a compiled app receives them; an unknown option is an error, as in MATLAB.
    with pytest.raises(python_itm.ItmError) as e:
        python_itm.itm_cli_rev1("38.9", "-77", "30", "39", "-76.6", "10", "2700", "--fast")
    assert e.value.code == "itm:cli:BadArgument"
    with pytest.raises(python_itm.ItmError) as e:
        python_itm.itm_cli_rev1("38.9", "abc", "30", "39", "-76.6", "10", "2700")
    assert e.value.code == "itm:cli:BadArgument"


@pytest.mark.online
def test_cli_rev1_matches_pathloss(capsys):
    import python_itm

    L = python_itm.itm_cli_rev1("38.8895", "-77.0353", "30", "39.0458", "-76.6413", "10", "2700", "1,50,99")
    ref, _, _, _ = python_itm.itm_pathloss_rev1([38.8895, -77.0353, 30], [39.0458, -76.6413, 10], 2700, [1, 50, 99])
    assert np.array_equal(np.ravel(L), np.ravel(ref))
    out = capsys.readouterr().out
    assert out.startswith("ITM v1.4 point-to-point (Python port)\nPath ")
    assert "Reliability %" in out and f"{float(np.ravel(ref)[1]):16.2f}" in out


def test_dted_writer_layout(tmp_path):
    from python_itm.apps import _write_dted2

    n = 3601
    z = np.zeros((n, n))            # z[i, j]: latitude row i (south to north), longitude column j
    z[0, 0] = -5                    # signed magnitude: 0x8005
    z[1, 0] = 300                   # 0x012C
    z[0, 1] = 40000                 # clipped to 32767 = 0x7FFF
    f = tmp_path / "n38.dt2"
    _write_dted2(f, 38, -78, z)
    b = f.read_bytes()
    rec = 8 + 2 * n + 4             # 7214 bytes per longitude record
    assert len(b) == 80 + 648 + 2700 + n * rec      # 25,980,042
    assert b[:4] == b"UHL1" and b[4:12] == b"0780000W" and b[12:20] == b"0380000N"
    assert b[47:55] == b"36013601"                  # longitude lines, then points per line
    assert b[80:83] == b"DSI" and b[728:731] == b"ACC"
    r0 = b[3428:3428 + rec]
    assert r0[0] == 0xAA and r0[1:8] == bytes(7)    # sentinel; block count 0; lon count 0; lat count 0
    assert r0[8:12] == bytes([0x80, 0x05, 0x01, 0x2C])
    assert struct.unpack(">I", r0[-4:])[0] == sum(r0[:-4])   # checksum: 0xAA + 0x80 + 5 + 1 + 0x2C
    assert sum(r0[:-4]) == 348                      # 170 + 128 + 5 + 1 + 44 (first written as 426: hand slip)
    r1 = b[3428 + rec:3428 + 2 * rec]
    assert r1[1:4] == bytes([0, 0, 1]) and r1[4:6] == bytes([0, 1])       # record 1
    assert r1[8:10] == bytes([0x7F, 0xFF])


def test_dted_rejects_north_of_50(tmp_path):
    import python_itm

    with pytest.raises(python_itm.ItmError) as e:
        python_itm.itm_dted_tiles_rev1(50, -78, folder=tmp_path)
    assert e.value.code == "itm:dted:Latitude"


@pytest.mark.online
@pytest.mark.slow
def test_dted_tile_is_byte_identical_to_matlab(tmp_path):
    # tests/fixtures/matlab/dted_n38w078.sha256: the hash of the tile matlab_itm wrote on Nick's Mac.
    import python_itm
    from conftest import FIX

    expected = (FIX / "matlab" / "dted_n38w078.sha256").read_text().split()[0]
    f, = python_itm.itm_dted_tiles_rev1(38, -78, folder=tmp_path)
    assert f.endswith("W078/N38.dt2")
    assert hashlib.sha256(open(f, "rb").read()).hexdigest() == expected


def test_app_window_runs_selftest():
    # Runs only where tkinter and a display exist (CI: xvfb-run); elsewhere itm_app_rev1() raises NoDisplay.
    import python_itm

    try:
        app = python_itm.itm_app_rev1()
    except python_itm.ItmError as e:
        assert e.code == "itm:app:NoDisplay"
        pytest.skip("no tkinter or display")
    try:
        app["network"].set(False)
        assert app["run"]() is True
        assert len(app["table"].get_children()) == 12
        assert app["status"].get().startswith("PASSED")
    finally:
        app["window"].destroy()
