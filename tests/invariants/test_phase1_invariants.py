"""Invariants J1, J2, J5, J6, J7, J8 of Phase 1 (J3: tests/test_leakcheck.py; J4 runs in the private checkout)."""

from __future__ import annotations

import hashlib
import json
import re

from junkyard import BANNED_WORDS, DISCLAIMER
from junkyard.api import Library
from junkyard.build import build
from junkyard.build.emit import record_document
from junkyard.build.mechanism import dumps
from junkyard.catalog import load_catalog
from junkyard.models.base import UNIT_SUFFIXES

from ..conftest import REPO

#: One mechanism per kind of joint the solver handles.
DETERMINISM_SAMPLE = (
    "linkage.four_bar_crank_rocker",
    "linkage.jansen_leg",
    "linkage.pantograph",
    "gear.planetary_set",
    "gear.worm_drive",
    "flexible_drive.belt_drive_open",
    "flexible_drive.lead_screw",
    "cam_intermittent.disc_cam_roller_follower",
    "cam_intermittent.geneva_drive",
    "cam_intermittent.ratchet_and_pawl",
    "compliant_joint.parallel_leaf_guide",
)

TEXT = {".json", ".md", ".txt", ".html", ".svg"}


def _tree_hash(root):
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix != ".sqlite"):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def test_j1_failed_mechanism_is_left_out_of_dist(repo_copy, tmp_path):
    path = repo_copy / "mechanisms/linkage/slider_crank/mechanism.yaml"
    path.write_text(path.read_text().replace("formula: 2 * crank_mm", "formula: 3 * crank_mm"))
    out = tmp_path / "out"
    # The cache is keyed by content: only the changed record is solved again.
    report, _, _ = build(repo_copy, out)
    assert report["counts"]["failed"] == 1
    assert not (out / "api/v1/mechanisms/linkage.slider_crank.json").exists()
    assert not (out / "motion/linkage.slider_crank").exists()
    ids = [m["id"] for m in json.loads((out / "catalog.json").read_text())["mechanisms"]]
    assert "linkage.slider_crank" not in ids and "linkage.pin_joint" in ids
    failed = [m for m in report["mechanisms"] if not m["ready"]]
    assert [m["id"] for m in failed] == ["linkage.slider_crank"] and failed[0]["failures"]


def test_j1_every_published_mechanism_passed_every_gate(built):
    report = built[0]
    for item in report["mechanisms"]:
        if item["ready"]:
            assert all(g["passed"] and g["variants_checked"] >= 1 for g in item["gates"]), item[
                "id"
            ]


def test_j2_every_asset_has_the_motion_file_it_was_drawn_from(built):
    out = built[3]
    for record in (out / "api/v1/mechanisms").glob("*.json"):
        doc = json.loads(record.read_text())
        for asset in doc["assets"].values():
            assert (out / asset).is_file(), asset
        for variant in doc["variants"]:
            motion = json.loads((out / variant["motion"]).read_text())
            assert motion["id"] == doc["id"]


def test_j5_two_builds_give_identical_bytes(built, tmp_path):
    # A second fresh solve of a sample (one mechanism per kind of joint) gives the
    # same records and the same motion, value for value.
    _report, first, catalog, _out = built
    _, again, _ = build(REPO, only=list(DETERMINISM_SAMPLE), use_cache=False)
    for b in again:
        assert dumps(record_document(b, catalog)) == dumps(record_document(first[b.id], catalog))
        assert dumps(b.default.motion) == dumps(first[b.id].default.motion), b.id
    # A build from the cache gives the same bytes as the fresh build, file for file.
    cached = tmp_path / "cached"
    build(REPO, cached, use_cache=True)
    assert _tree_hash(cached) == _tree_hash(built[3])


def test_j5_same_query_gives_identical_bytes():
    a, b = Library(REPO), Library(REPO)
    for call in (
        lambda lib: lib.search_mechanisms("turn rotation into a straight push"),
        lambda lib: lib.search_mechanisms("", family="gear"),
        lambda lib: lib.get_mechanism("gear.planetary_set"),
        lambda lib: lib.simulate_mechanism("linkage.slider_crank", {"crank_mm": 20}, True),
        lambda lib: lib.compare_mechanisms(["gear.spur_pair", "gear.planetary_set"]),
    ):
        assert dumps(call(a)) == dumps(call(b))


def test_j6_no_banned_word_and_disclaimer_everywhere(built):
    out = built[3]
    banned = re.compile(r"\b(" + "|".join(BANNED_WORDS) + r")\b", re.IGNORECASE)
    for path in sorted(p for p in out.rglob("*") if p.is_file() and p.suffix in TEXT):
        text = path.read_text(encoding="utf-8")
        assert not banned.search(text), f"{path.relative_to(out)}: {banned.search(text).group(0)}"
    for path in [
        *out.glob("md/*.md"),
        *out.glob("api/v1/**/*.json"),
        out / "catalog.json",
        out / "llms.txt",
    ]:
        assert DISCLAIMER in path.read_text(encoding="utf-8"), path.relative_to(out)


def test_j6_every_api_answer_carries_the_envelope():
    lib = Library(REPO)
    answers = [
        lib.search_mechanisms("gear"),
        lib.get_mechanism("linkage.pin_joint"),
        lib.get_mechanism("linkage.nope"),
        lib.get_kinematics("linkage.pin_joint"),
        lib.simulate_mechanism("linkage.pin_joint", {"arm_mm": 1e6}),
        lib.compare_mechanisms(["linkage.pin_joint"]),
        lib.list_vocabulary("motions"),
    ]
    for answer in answers:
        assert answer["disclaimer"] == DISCLAIMER
        assert answer["catalog_hash"].startswith("sha256:") and answer["library_version"]


def test_j7_units_in_names_and_no_zero_for_unknown():
    suffixes = tuple(s for group in UNIT_SUFFIXES.values() for s in group)
    catalog = load_catalog(REPO)
    for entry in catalog.entries.values():
        for param in entry.record.params:
            assert param.name.endswith(suffixes), f"{entry.id}: {param.name}"
        for output in entry.description.outputs:
            assert output.name.endswith(("_deg", "_mm")), f"{entry.id}: {output.name}"
        traits = entry.record.traits
        assert traits.part_count is None or traits.part_count >= 1


def test_j8_a_former_id_still_resolves(repo_copy):
    old = repo_copy / "mechanisms/linkage/slider_crank"
    new = repo_copy / "mechanisms/linkage/crank_slider"
    old.rename(new)
    record = new / "mechanism.yaml"
    text = record.read_text().replace("id: linkage.slider_crank", "id: linkage.crank_slider")
    record.write_text(text + "former_ids: [linkage.slider_crank]\n")
    lib = Library(repo_copy)
    assert lib.get_mechanism("linkage.slider_crank")["id"] == "linkage.crank_slider"
