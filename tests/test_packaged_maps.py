"""The ITU map files ship with the package, so lookups work with no network and no cache."""

import os
import subprocess
import sys

from conftest import REPO


def test_maps_are_packaged_and_offline(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path), PYTHON_ITM_CACHE=str(tmp_path / "c"), PYTHON_ITM_OFFLINE="1",
               PYTHONPATH=str(REPO / "src"))
    env.pop("PYTHON_ITM_MAPS_DIR", None)
    code = ("from python_itm import lookups; import pathlib;"
            "assert pathlib.Path(lookups._find('TropoClim.txt')).parent.name == 'data';"
            "print(int(lookups.radio_climate(38.8895, -77.0353)), round(float(lookups.surface_refractivity(38.8895, -77.0353)), 3))")
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.split() == ["6", "324.472"]          # values from the README lookup example


def test_terrain_dependencies_are_default():
    import tomllib

    deps = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["dependencies"]
    names = {d.split(">")[0].split("=")[0].strip() for d in deps}
    assert {"numpy", "pyproj", "tifffile", "imagecodecs"} <= names
