"""The solved results shipped in prebuilt/: a fresh checkout answers without solving the catalog."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import junkyard
from junkyard import api, prebuilt
from junkyard.api import Library
from junkyard.build.mechanism import content_hash, dumps, engine_fingerprint
from junkyard.catalog import load_catalog

from .conftest import REPO


def _fresh_checkout(tmp_path: Path) -> Path:
    """The text files and prebuilt/ of the repository, without any build cache."""
    for name in ("vocab", "mechanisms", prebuilt.PREBUILT_DIR):
        shutil.copytree(REPO / name, tmp_path / name)
    return tmp_path


def test_every_mechanism_has_a_current_prebuilt_result():
    catalog = load_catalog(REPO)
    engine = engine_fingerprint(Path(junkyard.__file__).parent)
    stale = [
        mid
        for mid, entry in sorted(catalog.entries.items())
        if prebuilt.load(REPO, entry, content_hash(entry, engine)) is None
    ]
    assert stale == [], "prebuilt/ is out of date: run `uv run junkyard build` and commit prebuilt/"


def test_a_fresh_checkout_answers_without_solving(tmp_path, monkeypatch):
    root = _fresh_checkout(tmp_path)

    def no_solving(*args, **kwargs):
        raise AssertionError("a fresh checkout with current prebuilt/ files solved a mechanism")

    monkeypatch.setattr(api, "build", no_solving)
    fresh = Library(root)
    reference = Library(REPO)
    assert fresh.envelope["catalog_hash"] == reference.envelope["catalog_hash"]
    for call in (
        lambda lib: lib.search_mechanisms("turn rotation into a straight push"),
        lambda lib: lib.get_mechanism("cam_intermittent.geneva_drive"),
        lambda lib: lib.get_kinematics("gear.planetary_set"),
        lambda lib: lib.compare_mechanisms(["gear.spur_pair", "gear.planetary_set"]),
        lambda lib: lib.simulate_mechanism("cam_intermittent.geneva_drive", {"slots_count": 6}),
        lambda lib: lib.search_by_motion(like="linkage.jansen_leg"),
    ):
        assert dumps(call(fresh)) == dumps(call(reference))


def test_a_stale_prebuilt_result_is_not_used(tmp_path, capsys):
    root = _fresh_checkout(tmp_path)
    # The changed check fails the record; the prebuilt file says it was ready.
    path = root / "mechanisms/linkage/slider_crank/mechanism.yaml"
    path.write_text(path.read_text().replace("formula: 2 * crank_mm", "formula: 3 * crank_mm"))
    lib = Library(root)
    assert lib._document("linkage.pin_joint")["id"] == "linkage.pin_joint"
    assert capsys.readouterr().err == ""  # read from prebuilt/: nothing solved
    assert lib._document("linkage.slider_crank") is None
    out = capsys.readouterr()
    assert (
        out.out == ""
        and "solving 1 mechanism" in out.err
        and "FAILED linkage.slider_crank" in out.err
    )


def test_prebuilt_load_refuses_another_key():
    entry = load_catalog(REPO)["linkage.pin_joint"]
    assert prebuilt.load(REPO, entry, "0" * 64) is None


@pytest.mark.parametrize("mid", ["linkage.slider_crank", "cam_intermittent.geneva_drive"])
def test_a_prebuilt_record_equals_the_solved_one(mid):
    from junkyard.build import build
    from junkyard.build.emit import record_document

    catalog = load_catalog(REPO)
    engine = engine_fingerprint(Path(junkyard.__file__).parent)
    [solved] = build(REPO, only=[mid], use_cache=False)[1]
    shipped = prebuilt.load(REPO, catalog[mid], content_hash(catalog[mid], engine))
    assert dumps(record_document(shipped, catalog)) == dumps(record_document(solved, catalog))
    assert dumps(prebuilt.solved_document(solved, "k")) == dumps(
        prebuilt.solved_document(shipped, "k")
    )
