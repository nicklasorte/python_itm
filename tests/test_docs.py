"""Every example in README.md and CLAUDE.md runs and prints what the docs say."""

import doctest

import pytest

from conftest import REPO


def _run(name, monkeypatch):
    monkeypatch.chdir(REPO)
    r = doctest.testfile(str(REPO / name), module_relative=False, optionflags=doctest.NORMALIZE_WHITESPACE)
    assert r.failed == 0, f"{r.failed} of {r.attempted} examples in {name} failed"


def test_claude_md_examples(monkeypatch):
    _run("CLAUDE.md", monkeypatch)


@pytest.mark.online
def test_readme_examples(monkeypatch):
    """README's pathloss example downloads terrain tiles, so this test is online."""
    _run("README.md", monkeypatch)
