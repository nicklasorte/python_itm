"""S0b: the MATLAB fixtures exist and record the pinned matlab_itm commit."""

import pytest

from conftest import FIX

PINNED = "a59880a"
FILES = ["matlab/core_cases.csv", "matlab/core_grid.csv", "matlab/profile_points.csv",
         "matlab/profile_dc_baltimore.csv", "matlab/links.csv", "links/tiles.sha256"]


@pytest.mark.matlab
@pytest.mark.parametrize("name", FILES)
def test_fixture_exists_and_is_pinned(name):
    path = FIX / name
    assert path.exists(), f"{name} missing: run tests/matlab/export_fixtures_rev1.m in MATLAB (stage S0b)"
    first = path.read_text().splitlines()[0]
    assert f"matlab_itm={PINNED}" in first, f"{name} was made from {first}, not matlab_itm {PINNED}"


@pytest.mark.matlab
@pytest.mark.xfail(strict=False, reason="RT-01: Nick fills in the five fidelity links, then reruns S0b")
def test_fidelity_links_filled_in():
    path = FIX / "links" / "fidelity_links.csv"
    rows = [l for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert len(rows) == 6, "fidelity_links.csv needs a header and five links (RT-01)"
