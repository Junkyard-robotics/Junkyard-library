"""Step 4: the review pack and applying the human marks."""

from __future__ import annotations

import csv
import json
import shutil

from junkyard import DISCLAIMER
from junkyard.api import Library
from junkyard.build import build
from junkyard.review import apply_marks, sync_marks_file, write_pack

from .conftest import REPO


def _copy_with_docs(repo_copy):
    for name in ("benchmarks", "docs/review"):
        shutil.copytree(REPO / name, repo_copy / name)
    (repo_copy / "docs/review/human.csv").unlink(missing_ok=True)
    return repo_copy


def test_pack_lists_everything_and_keeps_marks(repo_copy):
    root = _copy_with_docs(repo_copy)
    library = Library(root)
    pack = write_pack(root, library).read_text()
    assert DISCLAIMER in pack and "## Needs a human look" in pack and "## Checklist" in pack
    assert all(f"`{mid}`" in pack for mid in library.documents)
    assert "linkage.klann_leg" in pack.split("## Needs a human look")[1].split("## Decisions")[0]
    marks = root / "docs/review/human.csv"
    rows = list(csv.DictReader(marks.open()))
    assert [r["id"] for r in rows] == sorted(library.documents) and all(
        r["mark"] == "" for r in rows
    )
    # A mark made by hand survives regenerating the file.
    text = marks.read_text().replace(
        "linkage.pin_joint,Pin joint,linkage,,", "linkage.pin_joint,Pin joint,linkage,reviewed,ok"
    )
    marks.write_text(text)
    sync_marks_file(root, library)
    assert "linkage.pin_joint,Pin joint,linkage,reviewed,ok" in marks.read_text()


def test_marks_are_applied_and_rejected_mechanisms_leave_dist(repo_copy, tmp_path):
    root = _copy_with_docs(repo_copy)
    marks = root / "docs/review/human.csv"
    marks.write_text(
        "id,name,family,mark,comment\n"
        "linkage.pin_joint,Pin joint,linkage,reviewed,\n"
        "linkage.sliding_joint,Sliding joint,linkage,rejected,\n"
    )
    result = apply_marks(root)
    assert result["problems"] == ["linkage.sliding_joint: a rejection needs a comment"]
    assert (
        "review_status: reviewed"
        not in (root / "mechanisms/linkage/pin_joint/mechanism.yaml").read_text()
    )
    marks.write_text(marks.read_text().replace("rejected,", "rejected,drawing unclear"))
    result = apply_marks(root)
    assert result["problems"] == []
    assert result["changed"]["reviewed"] == ["linkage.pin_joint"]
    assert result["changed"]["rejected"] == ["linkage.sliding_joint"]
    out = tmp_path / "dist"
    report, builds, _ = build(root, out)
    assert report["rejected_by_review"] == ["linkage.sliding_joint"]
    assert not (out / "api/v1/mechanisms/linkage.sliding_joint.json").exists()
    assert "linkage.sliding_joint" not in {b.id for b in builds}
    record = json.loads((out / "api/v1/mechanisms/linkage.pin_joint.json").read_text())
    assert record["review_status"] == "reviewed"
