"""Every example in README.md and CLAUDE.md runs and prints what the docs say."""

import doctest
import os

import pytest

from conftest import REPO


@pytest.mark.parametrize("name", ["README.md", "CLAUDE.md"])
def test_doc_examples(name, monkeypatch):
    monkeypatch.chdir(REPO)
    r = doctest.testfile(str(REPO / name), module_relative=False, optionflags=doctest.NORMALIZE_WHITESPACE)
    assert r.failed == 0, f"{r.failed} of {r.attempted} examples in {name} failed"
