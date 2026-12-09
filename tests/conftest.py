from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from junkyard.build import build

REPO = Path(__file__).resolve().parents[1]

REFERENCE = (
    "linkage.pin_joint",
    "linkage.four_bar_crank_rocker",
    "linkage.slider_crank",
    "gear.spur_pair",
    "gear.planetary_set",
)


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """The repository's catalog built once, without the cache: (report, builds, catalog, dist)."""
    out = tmp_path_factory.mktemp("dist")
    report, builds, catalog = build(REPO, out, use_cache=False)
    return report, {b.id: b for b in builds}, catalog, out


@pytest.fixture
def repo_copy(tmp_path: Path) -> Path:
    """A private copy of the vocabularies and mechanisms, free to be broken by a test."""
    for name in ("vocab", "mechanisms"):
        shutil.copytree(REPO / name, tmp_path / name)
    # The build cache is keyed by content, so carrying it over is safe and
    # saves solving every untouched mechanism again in each test.
    if (REPO / ".cache").is_dir():
        shutil.copytree(REPO / ".cache", tmp_path / ".cache")
    return tmp_path
