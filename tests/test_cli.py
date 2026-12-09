"""S8: python -m python_itm gives the same numbers as the API (PLAN.md, S8)."""

import json
import os
import subprocess
import sys

import numpy as np
import pytest

from conftest import REPO


def cli(*args):
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    r = subprocess.run([sys.executable, "-m", "python_itm", *args], capture_output=True, text=True, cwd=REPO, env=env)
    return r


def test_cli_area_equals_api():
    import python_itm

    r = cli("area", "--h-tx", "30", "--h-rx", "10", "--d-km", "50", "--delta-h", "90", "--f", "2700",
            "--rel", "10", "50", "90")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["loss_db"] == [float(v) for v in python_itm.area(30, 10, 50, 90, 2700, [10, 50, 90])]


def test_cli_p2p_profile_file_equals_api(tmp_path):
    import python_itm

    z = [100.0] * 201
    f = tmp_path / "z.csv"
    f.write_text("\n".join(str(v) for v in z))
    r = cli("p2p", "--h-tx", "30", "--h-rx", "10", "--elevations", str(f), "--spacing", "50", "--f", "2700",
            "--rel", "1", "50", "99")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    want = python_itm.p2p(30, 10, python_itm.make_pfl(z, 50.0), 2700, [1, 50, 99])
    assert out["loss_db"] == [float(v) for v in want]
    assert out["mode"] == 1


def test_cli_csv_and_errors():
    r = cli("area", "--h-tx", "30", "--h-rx", "10", "--d-km", "50", "--delta-h", "90", "--f", "25000",
            "--rel", "50")
    assert r.returncode == 2 and "1009" in r.stderr
    r = cli("area", "--h-tx", "30", "--h-rx", "10", "--d-km", "50", "--delta-h", "90", "--f", "2700",
            "--rel", "50", "--csv")
    assert r.returncode == 0 and r.stdout.splitlines()[0] == "reliability,confidence,loss_db"
    rel, conf, loss = r.stdout.splitlines()[1].split(",")
    assert (float(rel), float(conf)) == (50.0, 50.0) and float(loss) > 0   # plain numbers, no numpy repr


def test_cli_lookup():
    from python_itm import lookups

    r = cli("lookup", "--lat", "38.8895", "--lon", "-77.0353")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["climate"] == 6 and out["N_0"] == float(lookups.surface_refractivity(38.8895, -77.0353))


@pytest.mark.online
def test_cli_pathloss_equals_api():
    import python_itm

    r = cli("pathloss", "--tx", "38.8895,-77.0353,30", "--rx", "39.0458,-76.6413,10", "--f", "2700",
            "--rel", "1", "10", "50", "90", "99")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    want = python_itm.pathloss([38.8895, -77.0353, 30], [39.0458, -76.6413, 10], 2700, [1, 10, 50, 90, 99])
    assert out["loss_db"] == [float(v) for v in want]
    assert [round(v, 2) for v in out["loss_db"]] == [178.61, 181.90, 184.56, 186.89, 188.79]


def test_skill_file_exists_and_names_the_api():
    text = (REPO / "skill" / "SKILL.md").read_text()
    assert text.startswith("---\nname: python-itm\n")
    for needle in ("python_itm.pathloss", "python_itm.area", "python_itm.p2p", "reliability", "basic transmission loss"):
        assert needle in text
