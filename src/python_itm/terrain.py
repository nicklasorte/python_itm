"""Terrain elevations from public DEM tiles (port of matlab_itm itm_terrain_elevation_rev1
and private/itm_get_tile.m).

Sources, in the "auto" order: USGS 3DEP 1 arc-second (U.S.), then Copernicus
GLO-30, then Copernicus GLO-90. A point with no data in any source is 0 m
when it's water (no-data cells inside a tile, or sea on the ITU-R P.617 map);
a land point no source covers raises ItmError("terrain:NoCoverage").

Tiles download once into <cache>/terrain/<source>/ (<cache> is
PYTHON_ITM_CACHE, else ~/.python_itm; PYTHON_ITM_TERRAIN_DIR overrides the
terrain folder). Tiles already downloaded by matlab_itm (~/.matlab_itm or
MATLAB_ITM_CACHE) or itu_p2001 (~/.itu_p2001 or ITU_P2001_CACHE) are read in
place. Set PYTHON_ITM_OFFLINE=1 to forbid downloads. Decoded tiles are kept
as .npy files beside the cache and in memory (PYTHON_ITM_TILE_CACHE_GB, 2 GB).

Needs pyproj, tifffile, and imagecodecs (installed with python_itm).
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .errors import ItmError
from .lookups import cache_dir

SOURCE_CODES = {"usgs3dep": 1, "copernicus": 2, "copernicus90": 3, "usgs3dep13": 4}
SOURCE_NAMES = {0: "none (0 m, water)", 1: "USGS 3DEP 1 arc-second", 2: "Copernicus GLO-30",
                3: "Copernicus GLO-90", 4: "USGS 3DEP 1/3 arc-second"}
AUTO_ORDER = ("usgs3dep", "copernicus", "copernicus90")


def default_terrain_dir() -> Path:
    env = os.environ.get("PYTHON_ITM_TERRAIN_DIR")
    return Path(env) if env else cache_dir() / "terrain"


def _offline() -> bool:
    return os.environ.get("PYTHON_ITM_OFFLINE") == "1"


# --- Tile names and locations ---------------------------------------------------

def tile_name_url(source: str, tile_lat: int, tile_lon: int):
    """File name, URL, and itu_p2001 cache subfolder for the 1-degree tile at (tile_lat, tile_lon)."""
    if source in ("usgs3dep", "usgs3dep13"):
        res, sub = ("13", "usgs13") if source == "usgs3dep13" else ("1", "usgs1")
        north = tile_lat + 1
        tag = f"{'s' if north < 0 else 'n'}{abs(north):02d}{'e' if tile_lon >= 0 else 'w'}{abs(tile_lon):03d}"
        name = f"USGS_{res}_{tag}.tif"
        url = f"https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/{res}/TIFF/current/{tag}/{name}"
    elif source in ("copernicus", "copernicus90"):
        res, bucket, sub = ("30", "copernicus-dem-90m", "cop90") if source == "copernicus90" else \
            ("10", "copernicus-dem-30m", "cop30")
        ns = "S" if tile_lat < 0 else "N"
        ew = "W" if tile_lon < 0 else "E"
        stem = f"Copernicus_DSM_COG_{res}_{ns}{abs(tile_lat):02d}_00_{ew}{abs(tile_lon):03d}_00_DEM"
        name = stem + ".tif"
        url = f"https://{bucket}.s3.amazonaws.com/{stem}/{name}"
    else:
        raise ItmError("terrain:UnknownSource", f'unknown terrain source "{source}"')
    return name, url, sub


def _foreign_candidates(source: str, name: str, sub: str):
    """Tiles already downloaded by matlab_itm or itu_p2001."""
    out = []
    m = os.environ.get("MATLAB_ITM_CACHE")
    roots = [Path(m)] if m else []
    roots += [Path.home() / ".matlab_itm", Path("C:/propagation_cache/matlab_itm")]
    for r in roots:
        out.append(r / "terrain" / source / name)
    if os.environ.get("MATLAB_ITM_SHARE_P2001_CACHE") != "0":
        p = os.environ.get("ITU_P2001_CACHE")
        proots = [Path(p)] if p else [Path.home() / ".itu_p2001", Path("C:/propagation_cache/itu_p2001")]
        for r in proots:
            out.append(r / "dem" / sub / name)
    return out


_tile_lists: dict = {}


def _in_tile_list(source: str, name: str, terrain_dir: Path, download: bool) -> bool:
    if source not in _tile_lists:
        bucket = "copernicus-dem-90m" if source == "copernicus90" else "copernicus-dem-30m"
        f = terrain_dir / source / "tileList.txt"
        if not f.is_file():
            if not download:
                raise ItmError("terrain:TileMissing", f"{f} isn't cached and downloads are off")
            _download(f"https://{bucket}.s3.amazonaws.com/tileList.txt", f)
        _tile_lists[source] = {line.strip() for line in f.read_text().splitlines() if line.strip()}
    return name[:-4] in _tile_lists[source]


def _download(url: str, target: Path, validate: bool = False) -> None:
    """Download to a temporary file and publish it atomically (first writer wins).

    With validate=True the file must open as a GeoTIFF before it's published,
    so a proxy or captive-portal page never poisons the cache (RT-17)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f, urllib.request.urlopen(url, timeout=300) as r:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        if validate:
            _check_geotiff(Path(tmp), url)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _check_geotiff(path: Path, label) -> None:
    try:
        import tifffile

        with tifffile.TiffFile(path) as tf:
            tags = tf.pages[0].tags
            if "ModelPixelScaleTag" not in tags or "ModelTiepointTag" not in tags:
                raise ValueError("no georeferencing tags")
    except ItmError:
        raise
    except Exception as e:  # noqa: BLE001 - any failure means not a usable tile
        raise ItmError("terrain:BadTile", f"{label} is not a readable GeoTIFF tile: {e}") from e


_resolved: dict = {}


def get_tile(source: str, tile_lat: int, tile_lon: int, terrain_dir=None, download: bool = True) -> Path | None:
    """Path to the tile file, downloading it if needed; None if the source has no tile there."""
    terrain_dir = Path(terrain_dir) if terrain_dir else default_terrain_dir()
    key = (source, tile_lat, tile_lon, str(terrain_dir))
    if key in _resolved and (_resolved[key] is None or _resolved[key].is_file()):
        return _resolved[key]
    download = download and not _offline()
    name, url, sub = tile_name_url(source, tile_lat, tile_lon)
    file = terrain_dir / source / name
    result = None
    if file.is_file():
        result = file
    else:
        for cand in _foreign_candidates(source, name, sub):
            if cand.is_file():
                result = cand
                break
        else:
            if Path(str(file) + ".404").is_file():
                result = None
            elif source.startswith("copernicus") and not _in_tile_list(source, name, terrain_dir, download):
                result = None
            elif not download:
                raise ItmError("terrain:TileMissing",
                               f"terrain tile {name} isn't in {file.parent} and downloads are off"
                               f"{' (PYTHON_ITM_OFFLINE is 1)' if _offline() else ''}. Source URL: {url}")
            else:
                for attempt in range(3):
                    try:
                        _download(url, file, validate=True)
                        result = file
                        break
                    except urllib.error.HTTPError as e:
                        if e.code == 404:               # no tile here (matlab_itm: 404 only)
                            file.parent.mkdir(parents=True, exist_ok=True)
                            Path(str(file) + ".404").touch()
                            result = None
                            break
                        if attempt == 2:                # 403 and others: retryable, never a marker (RT-13)
                            raise ItmError("terrain:DownloadFailed", f"downloading {url} failed: {e}") from e
                    except OSError as e:
                        if attempt == 2:
                            raise ItmError("terrain:DownloadFailed", f"downloading {url} failed: {e}") from e
    _resolved[key] = result
    return result


# --- Reading and sampling -----------------------------------------------------------

@dataclass
class Tile:
    z: np.ndarray              # float32, rows north to south, NaN for no data
    lat_lim: tuple             # (south, north) limits of the raster
    lon_lim: tuple             # (west, east)
    dlat: float
    dlon: float
    postings: bool             # True for PixelIsPoint rasters (samples at the limits)
    path: str


def read_tile(path) -> Tile:
    """Read a GeoTIFF DEM tile (geographic coordinates) as float32 with NaN for no data."""
    try:
        import tifffile
    except ImportError as e:  # pragma: no cover
        raise ItmError("python:MissingDependency",
                       'automatic terrain needs tifffile and imagecodecs: pip install tifffile imagecodecs') from e
    path = Path(path)
    try:
        with tifffile.TiffFile(path) as tf:
            page = tf.pages[0]
            try:
                z = page.asarray().astype(np.float32, copy=False)
            except ValueError as e:
                raise ItmError("terrain:BadTile", f"can't decode {path}: {e} "
                               '(pip install imagecodecs for compressed tiles)') from e
            tags = page.tags
            scale = tags["ModelPixelScaleTag"].value
            tie = tags["ModelTiepointTag"].value
            nodata = tags.get("GDAL_NODATA")
            nodata = None if nodata is None else nodata.value
            geokeys = tags.get("GeoKeyDirectoryTag")
            geokeys = None if geokeys is None else tuple(geokeys.value)
    except ItmError:
        raise
    except Exception as e:  # noqa: BLE001 - not a GeoTIFF, truncated, or missing tags (RT-17)
        raise ItmError("terrain:BadTile", f"{path} is not a readable GeoTIFF tile ({e}); delete it to "
                       "download it again") from e
    keys = {}
    if geokeys is not None:
        g = geokeys
        for k in range(1, int(g[3]) + 1):
            kid, loc, cnt, val = g[4 * k:4 * k + 4]
            if loc == 0:
                keys[kid] = val
    postings = keys.get(1025, 1) == 2               # GTRasterTypeGeoKey: 1 area, 2 point
    z = z.copy()
    if nodata is not None:
        nd = float(str(nodata).strip().strip("\x00"))
        z[z == np.float32(nd)] = np.nan
    z[z < -1000] = np.nan                           # unflagged fill values
    nrows, ncols = z.shape
    dlon, dlat = float(scale[0]), float(scale[1])
    i0, j0, lon0, lat0 = float(tie[0]), float(tie[1]), float(tie[3]), float(tie[4])
    lon0 -= i0 * dlon
    lat0 += j0 * dlat
    if postings:
        lon_lim = (lon0, lon0 + (ncols - 1) * dlon)
        lat_lim = (lat0 - (nrows - 1) * dlat, lat0)
    else:
        lon_lim = (lon0, lon0 + ncols * dlon)
        lat_lim = (lat0 - nrows * dlat, lat0)
    return Tile(z, lat_lim, lon_lim, dlat, dlon, postings, str(path))


def sample_tile(tile: Tile, lat, lon) -> np.ndarray:
    """Bilinear elevation (float32 values, returned as float64) at points inside the tile.

    Matches matlab_itm: points are clamped to the raster limits, converted to
    1-based intrinsic coordinates, interpolated linearly, and extrapolated to
    the nearest cell beyond the outer cell centers.
    """
    z = tile.z
    nrows, ncols = z.shape
    la = np.minimum(np.maximum(np.asarray(lat, float), tile.lat_lim[0]), tile.lat_lim[1])
    lo = np.minimum(np.maximum(np.asarray(lon, float), tile.lon_lim[0]), tile.lon_lim[1])
    if tile.postings:
        x = (lo - tile.lon_lim[0]) / tile.dlon + 1
        y = (tile.lat_lim[1] - la) / tile.dlat + 1
    else:
        x = (lo - tile.lon_lim[0]) / tile.dlon + 0.5
        y = (tile.lat_lim[1] - la) / tile.dlat + 0.5
    x = np.minimum(np.maximum(x, 1.0), float(ncols))   # nearest extrapolation
    y = np.minimum(np.maximum(y, 1.0), float(nrows))
    ix = np.minimum(np.floor(x), ncols - 1).astype(np.int64)    # 1-based lower index
    iy = np.minimum(np.floor(y), nrows - 1).astype(np.int64)
    tx = x - ix
    ty = y - iy
    r0, c0 = iy - 1, ix - 1
    z00 = z[r0, c0]
    z01 = z[r0, c0 + 1]
    z10 = z[r0 + 1, c0]
    z11 = z[r0 + 1, c0 + 1]
    v = BILINEAR(z00, z01, z10, z11, tx, ty)
    return v.astype(np.float32).astype(float)


def _bilinear_matlab_single(z00, z01, z10, z11, tx, ty):
    """Bilinear in single precision, along the columns (latitude) first, then the rows.

    Of ten candidate forms, this one matches MATLAB griddedInterpolant on
    single data best: on the Washington to Baltimore profile, 1,232 of 1,278
    elevations are bit-exact and the rest differ by at most 3.8e-6 m (one
    float32 ulp), likely from how MATLAB is compiled on Apple silicon.
    """
    f = np.float32
    A, B, C, D = z00.astype(f), z01.astype(f), z10.astype(f), z11.astype(f)
    X, Y = tx.astype(f), ty.astype(f)
    one = f(1)
    return (one - X) * ((one - Y) * A + Y * C) + X * ((one - Y) * B + Y * D)


BILINEAR = _bilinear_matlab_single


class _TileCache:
    """Least-recently-used cache of decoded tiles, safe to share between threads (RT-16)."""

    def __init__(self):
        self.items: OrderedDict = OrderedDict()
        self.bytes = 0
        self._lock = threading.Lock()

    def limit(self) -> float:
        try:
            gb = float(os.environ.get("PYTHON_ITM_TILE_CACHE_GB", "2"))
        except ValueError:
            gb = 2.0
        return (gb if gb > 0 else 2.0) * 1e9

    def get(self, path: Path, sidecar_dir: Path) -> Tile:
        key = str(path)
        with self._lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        tile = _load_with_sidecar(path, sidecar_dir)          # decode outside the lock
        with self._lock:
            if key in self.items:                              # another thread loaded it meanwhile
                self.items.move_to_end(key)
                return self.items[key]
            self.items[key] = tile
            self.bytes += tile.z.nbytes
            while self.bytes > self.limit() and len(self.items) > 1:
                _, old = self.items.popitem(last=False)
                self.bytes -= old.z.nbytes
            return tile


_cache = _TileCache()


def _load_with_sidecar(path: Path, sidecar_dir: Path) -> Tile:
    npy = sidecar_dir / (path.name + ".npy")
    meta = sidecar_dir / (path.name + ".json")
    if npy.is_file() and meta.is_file():
        try:
            m = json.loads(meta.read_text())
            if m.get("size") == path.stat().st_size:
                z = np.load(npy)
                return Tile(z, tuple(m["lat_lim"]), tuple(m["lon_lim"]), m["dlat"], m["dlon"], m["postings"],
                            str(path))
        except (OSError, ValueError, KeyError):
            pass
    tile = read_tile(path)
    try:
        sidecar_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=sidecar_dir, suffix=".npy.part")
        with os.fdopen(fd, "wb") as f:
            np.save(f, tile.z)
        os.replace(tmp, npy)
        meta.write_text(json.dumps({"size": path.stat().st_size, "lat_lim": tile.lat_lim, "lon_lim": tile.lon_lim,
                                    "dlat": tile.dlat, "dlon": tile.dlon, "postings": tile.postings}))
    except OSError:
        pass
    return tile


def elevation(lat_deg, lon_deg, source: str = "auto", terrain_dir=None, download: bool = True,
              return_info: bool = False):
    """Terrain elevation (m) at points, from cached DEM tiles.

    Args:
        lat_deg, lon_deg: arrays of the same size, degrees.
        source: "auto" (3DEP, then GLO-30, then GLO-90), "usgs3dep",
            "usgs3dep13", "copernicus", or "copernicus90".
        terrain_dir: tile cache folder; default <cache>/terrain.
        download: allow downloads (also off when PYTHON_ITM_OFFLINE=1).
        return_info: also return {"source_code", "source_names", "tiles"}.
    """
    lat = np.atleast_1d(np.asarray(lat_deg, float)).ravel()
    lon = np.mod(np.atleast_1d(np.asarray(lon_deg, float)).ravel() + 180, 360) - 180
    if lat.shape != lon.shape:
        raise ItmError("terrain:SizeMismatch", "lat_deg and lon_deg must be the same size")
    if not (np.all(np.isfinite(lat)) and np.all(np.isfinite(lon))) or np.any(np.abs(lat) > 90):
        raise ItmError("python:BadLatitude", "latitude must be finite and within -90 to 90 degrees")
    terrain_dir = Path(terrain_dir) if terrain_dir else default_terrain_dir()
    order = AUTO_ORDER if source == "auto" else (source,)
    for s in order:
        if s not in SOURCE_CODES:
            raise ItmError("terrain:UnknownSource", f'unknown terrain source "{s}"')
    z = np.full(lat.shape, np.nan)
    src = np.zeros(lat.shape, dtype=np.uint8)
    in_tile = np.zeros(lat.shape, dtype=bool)
    files = []
    for s in order:
        todo = np.flatnonzero(np.isnan(z))
        if todo.size == 0:
            break
        tlat = np.minimum(np.floor(lat[todo]), 89).astype(int)
        tlon = np.minimum(np.floor(lon[todo]), 179).astype(int)
        # One integer per 1-degree tile; sorting it gives the same (lat, lon) order
        # as np.unique(axis=0), at a fraction of the cost.
        code = (tlat + 90) * 360 + (tlon + 180)
        if code.size and code.min() == code.max():
            ucode, which = code[:1], np.zeros(code.size, dtype=np.intp)
        else:
            ucode, which = np.unique(code, return_inverse=True)
        keys = [(int(c) // 360 - 90, int(c) % 360 - 180) for c in ucode]
        for k, (a, b) in enumerate(keys):
            path = get_tile(s, int(a), int(b), terrain_dir, download)
            if path is None:
                continue
            files.append(str(path))
            tile = _cache.get(path, terrain_dir / s)
            idx = todo[which == k]
            in_tile[idx] = True
            v = sample_tile(tile, lat[idx], lon[idx])
            got = ~np.isnan(v)
            z[idx[got]] = v[got]
            src[idx[got]] = SOURCE_CODES[s]
    no_data = np.isnan(z)
    open_pts = np.flatnonzero(no_data & ~in_tile)
    if open_pts.size:
        from .lookups import radio_climate

        land = radio_climate(lat[open_pts], lon[open_pts]) != 7
        if np.any(land):
            k = open_pts[np.flatnonzero(land)[0]]
            raise ItmError("terrain:NoCoverage",
                           f"{int(np.count_nonzero(land))} land points have no {'/'.join(order)} tile "
                           f"(first at {lat[k]:.4f}, {lon[k]:.4f}). Use source \"auto\" or \"copernicus\" "
                           "outside the U.S.")
    z[no_data] = 0.0
    if not return_info:
        return z
    return z, {"source_code": src, "source_names": SOURCE_NAMES, "tiles": sorted(set(files))}
