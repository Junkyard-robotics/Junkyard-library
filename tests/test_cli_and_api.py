from __future__ import annotations

import json

from typer.testing import CliRunner

from junkyard.api import Library
from junkyard.build.templates import TEMPLATES, scaffold
from junkyard.models.export import stale_schemas

from .conftest import REPO

runner = CliRunner()


def run(*args):
    result = runner.invoke(__import__("junkyard.cli", fromlist=["app"]).app, list(args))
    return result.exit_code, result.output


def test_schemas_are_up_to_date():
    assert stale_schemas(REPO / "schemas") == []


def test_check_and_vocab_commands():
    assert run("check")[0] == 0
    code, out = run("vocab", "families", "--json")
    assert code == 0 and any(i["id"] == "linkage" for i in json.loads(out)["items"])


def test_search_finds_by_need_name_and_filter():
    lib = Library(REPO)
    assert lib.search_mechanisms("hinge")["results"][0]["id"] == "linkage.pin_joint"
    assert lib.search_mechanisms("Schubkurbel")["results"][0]["id"] == "linkage.slider_crank"
    coaxial = lib.search_mechanisms("coaxial gearbox with a high ratio")["results"][:3]
    assert all(r["id"].startswith("gear.") for r in coaxial)
    assert lib.search_mechanisms("planetary gear set")["results"][0]["id"] == "gear.planetary_set"
    ids = [r["id"] for r in lib.search_mechanisms("", family="gear", limit=1000)["results"]]
    assert ids == sorted(ids) and {"gear.planetary_set", "gear.spur_pair"} <= set(ids)
    assert all(i.startswith("gear.") for i in ids)
    linear = lib.search_mechanisms("", output_motion="linear_reciprocating", limit=1000)
    assert "linkage.slider_crank" in [r["id"] for r in linear["results"]]
    assert "gear.spur_pair" not in [r["id"] for r in linear["results"]]
    assert lib.search_mechanisms("zzzz")["results"] == []
    assert lib.search_mechanisms("reduce speed")["resolution"]["words"] == ["reduce", "speed"]


def test_simulate_rejects_bad_parameters_and_reports_computed_values():
    lib = Library(REPO)
    assert (
        lib.simulate_mechanism("linkage.slider_crank", {"nope_mm": 1})["error"]["code"]
        == "unknown_param"
    )
    assert (
        lib.simulate_mechanism("linkage.slider_crank", {"crank_mm": 500})["error"]["code"]
        == "param_out_of_range"
    )
    good = lib.simulate_mechanism("linkage.slider_crank", {"crank_mm": 20}, trajectory=True)
    assert good["passed"] and good["computed"]["outputs"]["slider_travel_mm"]["stroke"] == 40.0
    assert len(good["trajectory"]["inputs"]) == len(
        good["trajectory"]["outputs"]["slider_travel_mm"]
    )


def test_get_and_compare_commands():
    code, out = run("get", "gear.spur_pair")
    assert code == 0 and out.startswith("# Spur gear pair")
    assert run("get", "gear.nope")[0] == 1
    code, out = run("compare", "gear.spur_pair", "gear.planetary_set", "--json")
    assert code == 0 and json.loads(out)["ids"] == ["gear.spur_pair", "gear.planetary_set"]


def test_every_template_scaffolds_a_mechanism_that_builds(repo_copy):
    from junkyard.build import build

    ids = []
    for n, template in enumerate(sorted(TEMPLATES)):
        mid = f"linkage.scaffold_{n}"
        path = scaffold(repo_copy, mid, template)
        assert (path / "README.md").exists()
        ids.append(mid)
    _, builds, _ = build(repo_copy, only=ids, use_cache=False)
    assert all(b.ready for b in builds), [b.failures() for b in builds if not b.ready]


def test_scaffold_refuses_bad_ids_and_existing_folders(repo_copy):
    import pytest

    for bad in ("Linkage.X", "nofamily", "linkage.pin_joint"):
        with pytest.raises(ValueError):
            scaffold(repo_copy, bad, "four_bar")
    with pytest.raises(ValueError):
        scaffold(repo_copy, "linkage.fine", "nope")
