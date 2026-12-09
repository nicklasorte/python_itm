"""S0: tests/reference is an unchanged copy of matlab_itm a59880a."""

import hashlib

from conftest import REF


def test_reference_files_match_sha256sums():
    lines = (REF / "SHA256SUMS").read_text().splitlines()
    assert len(lines) == 15, f"expected 15 hashed files, found {len(lines)}"
    for line in lines:
        digest, name = line.split(maxsplit=1)
        name = name.lstrip("*")
        got = hashlib.sha256((REF / name).read_bytes()).hexdigest()
        assert got == digest, f"{name} changed: tests/reference must stay identical to matlab_itm a59880a"


def test_no_extra_files_in_reference():
    listed = {line.split(maxsplit=1)[1].lstrip("*") for line in (REF / "SHA256SUMS").read_text().splitlines()}
    present = {p.name for p in REF.iterdir()} - {"SHA256SUMS", "SOURCES.md"}
    assert present == listed, f"unlisted files in tests/reference: {sorted(present - listed)}"
