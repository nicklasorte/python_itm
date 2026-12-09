"""matlab_itm's app, command-line, and DTED functions (commit a59880a).

- itm_app_rev1: the self-test app. ``itm_app_rev1("--selftest")`` prints
  every check and returns True when they pass; with no arguments it opens a
  window (tkinter) with a Run self-test button and a table of checks.
- itm_cli_rev1: path loss between two locations from text arguments,
  printed as a table, as the compiled MATLAB command-line app does.
- itm_dted_tiles_rev1: writes DTED level 2 tiles (MIL-PRF-89020B) of the
  terrain, for tools that read DTED.

From a shell, ``python -m python_itm selftest [--offline]`` is the
equivalent of the compiled ``itm_app --selftest``.
"""

from __future__ import annotations

import math
import os
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from .errors import ItmError

TITLE = "ITM v1.4 point-to-point (Python port)"


# ---------------------------------------------------------------------------- itm_app_rev1

def itm_app_rev1(*modes):
    """Self-test app (matlab_itm itm_app_rev1).

    itm_app_rev1("--selftest") runs itm_selftest_rev1 without a window,
    prints each check, and returns True when no check fails. Add
    "--offline" to skip the three checks that download terrain.

    itm_app_rev1() opens a window with a Run self-test button, an
    "Include network checks" box, a PASSED or FAILED status line, and a
    table of the checks. It returns a dict of the window's widgets, with
    "run", a function that runs the self-test as the button does. It needs
    tkinter and a display (raises ItmError "itm:app:NoDisplay" otherwise).
    """
    from .selftest import _print_headless

    modes = [str(m) for m in modes]
    bad = [m for m in modes if m not in ("--selftest", "--offline")]
    if bad:
        raise ItmError("itm:app:BadArgument", f"Unknown option {bad[0]}. The options are --selftest and --offline.")
    if "--selftest" in modes:
        return _print_headless(network="--offline" not in modes)
    return _window()


def _window():
    try:
        import tkinter as tk
        from tkinter import ttk

        root = tk.Tk()
    except Exception as e:  # noqa: BLE001  ImportError, or TclError with no display
        raise ItmError("itm:app:NoDisplay", f"The self-test window needs tkinter and a display ({e}). "
                       "Use itm_app_rev1(\"--selftest\") or python -m python_itm selftest instead.") from None
    from .selftest import itm_selftest_rev1
    from .terrain import default_terrain_dir

    root.title(f"{TITLE}: self-test")
    root.geometry("960x560")
    ttk.Label(root, text=TITLE, font=("TkDefaultFont", 16, "bold")).pack(anchor="w", padx=16, pady=(16, 8))
    bar = ttk.Frame(root)
    bar.pack(fill="x", padx=16)
    net = tk.BooleanVar(value=True)
    button = ttk.Button(bar, text="Run self-test")
    button.pack(side="left")
    ttk.Checkbutton(bar, text="Include network checks (terrain downloads)", variable=net).pack(side="left", padx=12)
    ttk.Label(bar, text=f"Terrain cache: {default_terrain_dir()}", foreground="#5c5c57").pack(side="right")
    status = tk.StringVar(value="Not run yet. Press Run self-test.")
    status_lbl = tk.Label(root, textvariable=status, font=("TkDefaultFont", 13, "bold"), anchor="w", justify="left",
                          bg="#f2f2ed", padx=8, pady=6)
    status_lbl.pack(fill="x", padx=16, pady=8)
    table = ttk.Treeview(root, columns=("check", "result", "detail", "seconds"), show="headings")
    for col, w in (("check", 310), ("result", 60), ("detail", 390), ("seconds", 60)):
        table.heading(col, text=col.capitalize())
        table.column(col, width=w, stretch=(col == "detail"))
    table.tag_configure("PASS", foreground="#007300")
    table.tag_configure("FAIL", foreground="#b30000")
    table.tag_configure("SKIP", foreground="#73736b")
    table.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def add_row(r):
        table.insert("", "end", values=(r["name"], r["status"], r["detail"], f"{r['seconds']:.2f}"),
                     tags=(r["status"],))
        root.update()

    def run():
        button.state(["disabled"])
        table.delete(*table.get_children())
        status.set("Running...")
        status_lbl.configure(bg="#f2f2ed", fg="#1f1f1f")
        root.update()
        try:
            passed, T = itm_selftest_rev1(network=net.get(), progress=add_row)
            n = {s: sum(r["status"] == s for r in T) for s in ("PASS", "FAIL", "SKIP")}
            msg = (f"{n['PASS']} passed, {n['FAIL']} failed, {n['SKIP']} skipped, "
                   f"{sum(r['seconds'] for r in T):.1f} s total")
            if passed:
                status.set(f"PASSED: all checks succeeded.  {msg}")
                status_lbl.configure(bg="#d9f2db", fg="#005c00")
            else:
                failed = "\n".join("  " + r["name"] for r in T if r["status"] == "FAIL")
                status.set(f"FAILED: {msg}\n{failed}")
                status_lbl.configure(bg="#fce0e0", fg="#9e0000")
        except Exception as e:  # noqa: BLE001
            passed = False
            status.set(f"FAILED: the self-test could not run.\n{e}")
            status_lbl.configure(bg="#fce0e0", fg="#9e0000")
        button.state(["!disabled"])
        return passed

    button.configure(command=run)
    return {"window": root, "button": button, "network": net, "status": status, "table": table, "run": run,
            "mainloop": root.mainloop}


# ---------------------------------------------------------------------------- itm_cli_rev1

@contextmanager
def _offline(on: bool):
    old = os.environ.get("PYTHON_ITM_OFFLINE")
    if on:
        os.environ["PYTHON_ITM_OFFLINE"] = "1"
    try:
        yield
    finally:
        if on:
            if old is None:
                os.environ.pop("PYTHON_ITM_OFFLINE", None)
            else:
                os.environ["PYTHON_ITM_OFFLINE"] = old


def _num(x) -> float:
    if isinstance(x, (str, bytes)):
        try:
            return float(x)
        except ValueError:
            return math.nan
    return float(x)


def itm_cli_rev1(tx_lat, tx_lon, tx_h_m, rx_lat, rx_lon, rx_h_m, f_mhz, *args):
    """Path loss between two locations from text arguments (matlab_itm itm_cli_rev1).

    Each argument may be text, as a command line passes it. An optional
    reliability list ("1,50,99"; default "50") and the option "--offline"
    (no downloads; also on when PYTHON_ITM_OFFLINE=1) may follow. Prints the
    path, climate, N_0, mode, profile, tiles, and a reliability-loss table.

    Returns the losses in dB, one per reliability.
    """
    from .matlab_api import itm_pathloss_rev1

    reliability = "50"
    offline = os.environ.get("PYTHON_ITM_OFFLINE") == "1"
    for a in args:
        if isinstance(a, str) and a.startswith("--"):
            if a.lower() == "--offline":
                offline = True
            else:
                raise ItmError("itm:cli:BadArgument", f"Unknown option {a}. The only option is --offline.")
        else:
            reliability = a
    tx = [_num(tx_lat), _num(tx_lon), _num(tx_h_m)]
    rx = [_num(rx_lat), _num(rx_lon), _num(rx_h_m)]
    f = _num(f_mhz)
    if isinstance(reliability, str):
        rel = [_num(t) for t in reliability.split(",")]
    else:
        rel = [float(v) for v in np.ravel(reliability)]
    if any(math.isnan(v) for v in tx + rx + [f] + rel):
        raise ItmError("itm:cli:BadArgument", "All arguments must be numeric.")
    with _offline(offline):
        loss_db, info, _, _ = itm_pathloss_rev1(tx, rx, f, rel, download=not offline)
    pfl = info["pfl"]
    tiles = ", ".join(Path(t).name for t in info["profile"]["tiles"])
    print(TITLE)
    print(f"Path {info['d_km']:.3f} km, climate {int(info['climate'])}, N_0 {info['N_0']:.1f}, mode "
          f"{info['mode_name']}, {int(pfl[0]) + 1} profile points at {pfl[1]:.1f} m")
    print(f"Terrain tiles: {tiles}")
    print(f"{'Reliability %':>14s} {'Path loss (dB)':>16s}")
    for r, v in zip(rel, np.ravel(loss_db)):
        print(f"{r:14g} {float(v):16.2f}")
    return loss_db


# ---------------------------------------------------------------------------- itm_dted_tiles_rev1

N_POST = 3601


def _ns(la):
    return "S" if la < 0 else "N"


def _ew(lo):
    return "W" if lo < 0 else "E"


def _round_half_away(z):
    return np.sign(z) * np.floor(np.abs(z) + 0.5)


def itm_dted_tiles_rev1(tile_lat, tile_lon, *, folder=None, source="auto", overwrite=False):
    """Write DTED level 2 tiles of the terrain (matlab_itm itm_dted_tiles_rev1).

    Args:
        tile_lat, tile_lon: southwest corners (whole degrees), scalars or
            equal-length lists. Latitude -50 to 49 (DTED level 2 has 1"
            longitude spacing only below 50 degrees); longitude -180 to 179.
        folder: output folder; default <cache>/dted, beside the terrain cache.
        source: terrain source for itm_terrain_elevation_rev1 ("auto").
        overwrite: rewrite tiles that already exist (default False).

    Postings sit on whole arc-seconds: heights are the bilinear interpolation
    of the terrain grid at those points, rounded to whole meters (halves
    away from zero, as MATLAB round does). Water with no data is 0 m.

    Returns the file paths, <folder>/W077/N38.dt2 style (as matlab_itm writes them), one per tile.
    """
    from .terrain import default_terrain_dir, elevation

    la = np.atleast_1d(np.asarray(tile_lat, float)).ravel()
    lo = np.atleast_1d(np.asarray(tile_lon, float)).ravel()
    if la.size != lo.size:
        raise ItmError("itm:dted:SizeMismatch", "tile_lat and tile_lon must have the same number of elements.")
    if np.any(la != np.round(la)) or np.any(la < -50) or np.any(la > 49):
        raise ItmError("itm:dted:Latitude", "tile_lat must be whole degrees from -50 to 49.")
    if np.any(lo != np.round(lo)) or np.any(lo < -180) or np.any(lo > 179):
        raise ItmError("itm:dted:Longitude", "tile_lon must be whole degrees from -180 to 179.")
    folder = Path(folder) if folder is not None else default_terrain_dir().parent / "dted"
    files = []
    steps = np.arange(N_POST) / 3600.0
    for a, b in zip(la.astype(int), lo.astype(int)):
        sub = folder / f"{_ew(b)}{abs(b):03d}"     # matlab_itm: W078/N38.dt2
        f = sub / f"{_ns(a)}{abs(a):02d}.dt2"
        files.append(str(f))
        if f.is_file() and not overwrite:
            continue
        sub.mkdir(parents=True, exist_ok=True)
        z = np.empty((N_POST, N_POST))          # z[i, j]: latitude a + i/3600, longitude b + j/3600
        lat_col = a + steps
        for j0 in range(0, N_POST, 400):         # 400 longitude lines (1.4 million points) at a time
            cols = b + steps[j0:j0 + 400]
            LAT, LON = np.meshgrid(lat_col, cols, indexing="ij")
            z[:, j0:j0 + 400] = elevation(LAT.ravel(order="F"), LON.ravel(order="F"),
                                          source=source).reshape(LAT.shape, order="F")
        z = _round_half_away(z)
        z[np.isnan(z)] = 0
        _write_dted2(f, int(a), int(b), z)
    return files


def _write_dted2(file, la0: int, lo0: int, z):
    """DTED level 2 per MIL-PRF-89020B: UHL (80), DSI (648), ACC (2700) headers, then
    one record per longitude line (south to north, signed-magnitude int16,
    big-endian, with sentinel, counts, and checksum). Byte for byte the
    write_dted2 of matlab_itm itm_dted_tiles_rev1.m."""
    z = np.asarray(z, float)
    n = z.shape[0]
    b = " "
    lat_s = f"{abs(la0):03d}0000{_ns(la0)}"
    lon_s = f"{abs(lo0):03d}0000{_ew(lo0)}"
    uhl = "UHL1" + lon_s + lat_s + "0010" + "0010" + "NA  " + "U  " + b * 12 + f"{n:04d}" + f"{n:04d}" + "0" + b * 24

    def corner(la, lo):
        return f"{abs(la):02d}0000{_ns(la)}" + f"{abs(lo):03d}0000{_ew(lo)}"

    dsi = ("DSI" + "U" + b * 2 + b * 27 + b * 26 + "DTED2" + b * 15 + b * 8 + "01" + "A" + "0000" + "0000" + "0000"
           + "USGS    " + b * 16 + "PRF89020B" + "00" + "0005" + "MSL" + "WGS84" + b * 10 + "0000" + b * 22
           + f"{abs(la0):02d}0000.0{_ns(la0)}" + f"{abs(lo0):03d}0000.0{_ew(lo0)}" + corner(la0, lo0)
           + corner(la0 + 1, lo0) + corner(la0 + 1, lo0 + 1) + corner(la0, lo0 + 1) + "0000000.0" + "0010" + "0010"
           + f"{n:04d}" + f"{n:04d}" + "00" + b * 101 + b * 100 + b * 156)
    acc = "ACC" + "NA  " * 4 + b * 4 + " " + b * 31 + "00" + b * (2700 - 57)
    if not (len(uhl) == 80 and len(dsi) == 648 and len(acc) == 2700):
        raise ItmError("itm:dted:Header", "DTED header lengths are wrong.")
    mag = np.minimum(np.abs(z), 32767).astype(np.uint16)
    v = mag | ((z < 0).astype(np.uint16) << 15)
    rec = np.zeros((n, 8 + 2 * n + 4), dtype=np.uint8)     # row j: the record of longitude line j
    col = np.arange(n, dtype=np.uint32)
    rec[:, 0] = 0xAA
    rec[:, 1] = (col >> 16) & 0xFF                          # data block count (3 bytes)
    rec[:, 2] = (col >> 8) & 0xFF
    rec[:, 3] = col & 0xFF
    rec[:, 4] = (col >> 8) & 0xFF                           # longitude count (2 bytes)
    rec[:, 5] = col & 0xFF
    data = v.T                                              # data[j, i]: line j, latitude i
    rec[:, 8:8 + 2 * n:2] = (data >> 8).astype(np.uint8)
    rec[:, 9:8 + 2 * n:2] = (data & 0xFF).astype(np.uint8)
    chk = rec[:, :8 + 2 * n].sum(axis=1, dtype=np.uint64).astype(np.uint32)
    for k, shift in enumerate((24, 16, 8, 0)):
        rec[:, 8 + 2 * n + k] = (chk >> shift) & 0xFF
    file = Path(file)
    tmp = file.with_name(file.name + ".part")
    with open(tmp, "wb") as fh:
        fh.write((uhl + dsi + acc).encode("ascii"))
        fh.write(rec.tobytes())
    os.replace(tmp, file)
