"""Invariant J3: no source information in the repository. Step 0 acceptance: the check fails on a planted fixture."""

from __future__ import annotations

import shutil

from typer.testing import CliRunner

from junkyard.cli import app
from junkyard.leakcheck import check_text, check_tree

from .conftest import REPO

PLANTED = REPO / "tests" / "fixtures" / "leak"


def test_repository_is_clean():
    assert [str(leak) for leak in check_tree(REPO)] == []


def test_planted_fixture_is_caught(tmp_path):
    shutil.copytree(PLANTED, tmp_path / "data")
    messages = [leak.message for leak in check_tree(tmp_path)]
    for key in ("source_ref", "seen_in", "best_source_refs"):
        assert any(f"'{key}'" in m for m in messages), key
    assert any("not-on-the-allow-list" in m for m in messages)


def test_cli_fails_on_planted_fixture(tmp_path):
    shutil.copytree(PLANTED, tmp_path / "data")
    runner = CliRunner()
    assert runner.invoke(app, ["leak-check", "--root", str(tmp_path)]).exit_code == 1
    assert runner.invoke(app, ["leak-check", "--root", str(REPO)]).exit_code == 0


def test_nested_keys_and_allowed_addresses():
    assert check_text("a.yaml", "items:\n  - name: x\n    credit: someone\n")
    assert check_text("a.json", '{"a": [{"source": "x"}]}')
    assert check_text("a.md", "see https://www.apache.org/licenses/LICENSE-2.0") == []
    assert check_text("a.md", "the word source in prose is fine") == []


def test_a_mechanism_with_a_source_key_fails_its_text_gate(repo_copy):
    from junkyard.build import build

    path = repo_copy / "mechanisms/linkage/pin_joint/description.yaml"
    path.write_text(path.read_text() + "# https://elsewhere.example.net/drawing\n")
    _, builds, _ = build(repo_copy, only=["linkage.pin_joint"], use_cache=False)
    assert not builds[0].ready
    assert builds[0].failures()[0]["gate"] == "text"
