"""Radio climate (ITU-R P.617) and sea-level refractivity N0 (ITU-R P.452).

Ports of matlab_itm itm_radio_climate_rev1, itm_surface_refractivity_rev1,
and private/itm_maps.m. The rules follow the WInnForum CBRS reference model.

The two ITU map files ship with the package (python_itm/data/). They're
found in this order:
1. The folder in the PYTHON_ITM_MAPS_DIR environment variable.
2. The package's data/ folder.
3. <cache>/itu_maps, where <cache> is PYTHON_ITM_CACHE or ~/.python_itm.
4. A download of the ITU supplement ZIPs into that cache, unless
   PYTHON_ITM_OFFLINE=1 (only if the packaged copies are missing).
Every file is checked against its SHA-256 before use.
"""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

from .errors import ItmError

MAP_SHA256 = {
    "TropoClim.txt": "05fee4e835f8f54cc6cf32d093fa414addacc99fc94812bf209de1ee44ff717c",
    "N050.TXT": "d27590ce5c7cf7ff7b4457ce31b9bf3591f0b97e367732195de0f1a98bd35f2a",
}
MAP_URLS = {
    "TropoClim.txt": ["https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.617-3-201309-S!!ZIP-E.zip"],
    "N050.TXT": ["https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.452-16-201507-S!!ZIP-E.zip",
                 "https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.452-18-202310-I!!ZIP-E.zip"],
}
_SHAPES = {"TropoClim.txt": (360, 720), "N050.TXT": (121, 241)}
_maps: dict | None = None


def cache_dir() -> Path:
    """The python_itm cache folder: PYTHON_ITM_CACHE, else ~/.python_itm."""
    return Path(os.environ.get("PYTHON_ITM_CACHE") or Path.home() / ".python_itm")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _download(name: str, folder: Path) -> Path:
    if os.environ.get("PYTHON_ITM_OFFLINE") == "1":
        raise ItmError("itm:maps:NotCached", f"{name} isn't cached in {folder} and PYTHON_ITM_OFFLINE is 1. "
                       "Set PYTHON_ITM_MAPS_DIR to a folder with TropoClim.txt and N050.TXT.")
    folder.mkdir(parents=True, exist_ok=True)
    errors = []
    for url in MAP_URLS[name]:
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                member = next(m for m in z.namelist() if m.rsplit("/", 1)[-1].lower() == name.lower())
                content = z.read(member)
            if hashlib.sha256(content).hexdigest() != MAP_SHA256[name]:
                raise ValueError("SHA-256 mismatch")
            fd, tmp = tempfile.mkstemp(dir=folder)
            with os.fdopen(fd, "wb") as f:
                f.write(content)
            os.replace(tmp, folder / name)          # atomic: first writer wins
            return folder / name
        except Exception as e:  # noqa: BLE001 - report every URL tried
            errors.append(f"{url}: {e}")
    raise ItmError("itm:maps:DownloadFailed", f"can't download {name} from the ITU. Tried: " + "; ".join(errors))


def _find(name: str) -> Path:
    env = os.environ.get("PYTHON_ITM_MAPS_DIR")
    if env:
        p = Path(env) / name
        if not p.is_file():
            raise ItmError("itm:maps:NotInFolder", f"{name} isn't in PYTHON_ITM_MAPS_DIR={env}")
        return p
    for folder in (Path(__file__).parent / "data", cache_dir() / "itu_maps"):
        if (folder / name).is_file():
            return folder / name
    return _download(name, cache_dir() / "itu_maps")


def load_maps() -> dict:
    """Load (once) and hash-check the two ITU grids. Returns {'TropoClim': ..., 'N050': ...}."""
    global _maps
    if _maps is None:
        out = {}
        for name, key in (("TropoClim.txt", "TropoClim"), ("N050.TXT", "N050")):
            path = _find(name)
            if _sha256(path) != MAP_SHA256[name]:
                raise ItmError("itm:maps:Corrupt", f"{path} doesn't match the ITU file's SHA-256")
            grid = np.loadtxt(path)
            if grid.shape != _SHAPES[name]:
                raise ItmError("itm:maps:Corrupt", f"{path} is {grid.shape}, not {_SHAPES[name]}")
            out[key] = grid
        _maps = out
    return _maps


def _check_latlon(lat, lon):
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    if not (np.all(np.isfinite(lat)) and np.all(np.isfinite(lon))):
        raise ItmError("python:NonFiniteInput", "latitude and longitude must be finite")
    if np.any(np.abs(lat) > 90):
        raise ItmError("python:BadLatitude", "latitude must be -90 to 90 degrees")
    return np.broadcast_arrays(lat, lon)


def radio_climate(lat_deg, lon_deg):
    """ITU-R P.617-3 radio climate code (1-7) at points: nearest 0.5-degree grid cell.

    Sea (code 0 on the map) is returned as 7, maritime temperate over sea.
    Codes: 1 equatorial, 2 continental subtropical, 3 maritime subtropical,
    4 desert, 5 continental temperate, 6 maritime temperate over land,
    7 maritime temperate over sea.
    """
    lat, lon = _check_latlon(lat_deg, lon_deg)
    grid = load_maps()["TropoClim"]
    lon = np.mod(lon + 180, 360) - 180
    irow = np.floor((89.75 - lat) / 0.5 + 0.5).astype(int)
    icol = np.floor((lon + 179.75) / 0.5 + 0.5).astype(int)
    irow = np.clip(irow, 0, 359)
    icol = np.mod(icol, 720)
    c = grid[irow, icol].astype(int)
    return np.where(c == 0, 7, c)


def surface_refractivity(lat_deg, lon_deg):
    """ITU-R P.452 sea-level surface refractivity N0 (N-units): bilinear on the 1.5-degree grid."""
    lat, lon = _check_latlon(lat_deg, lon_deg)
    grid = load_maps()["N050"]
    lon = np.mod(lon, 360)
    row = (90.0 - lat) / 1.5
    col = lon / 1.5
    irow = np.minimum(np.floor(row), 119).astype(int)
    icol = np.minimum(np.floor(col), 239).astype(int)
    a_r = row - irow
    a_c = col - icol
    r00 = grid[irow, icol]
    r01 = grid[irow, icol + 1]
    r10 = grid[irow + 1, icol]
    r11 = grid[irow + 1, icol + 1]
    return r11 * a_r * a_c + r00 * (1 - a_r) * (1 - a_c) + r01 * (1 - a_r) * a_c + r10 * a_r * (1 - a_c)
