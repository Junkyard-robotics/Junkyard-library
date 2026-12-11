"""Step 2D: the MCP server, search by motion, the response contract and the benchmark."""

from __future__ import annotations

import asyncio
import json
import math
import os
from pathlib import Path

import pytest
from mcp import Client

from junkyard import DISCLAIMER
from junkyard.api import Library
from junkyard.benchmark import run as run_benchmark
from junkyard.mcp_server import TOOL_NAMES, create_server

from .conftest import REFERENCE, REPO

GOLDEN = Path(__file__).parent / "golden"
#: One call per tool; each answer's shape is pinned in tests/golden/.
CALLS = {
    "search_mechanisms": {"query": "turn rotation into a straight push", "limit": 3},
    "search_by_motion": {"path": [[0, 0], [10, 0], [10, 0.2], [0, 0.2]], "limit": 3},
    "get_mechanism": {"id": "linkage.slider_crank"},
    "get_kinematics": {"id": "linkage.slider_crank"},
    "simulate_mechanism": {"id": "linkage.slider_crank", "params": {"crank_mm": 25}, "trajectory": True},
    "compare_mechanisms": {"ids": ["linkage.slider_crank", "linkage.scotch_yoke"]},
    "list_vocabulary": {"kind": "motions"},
}  # fmt: skip


@pytest.fixture(scope="module")
def library():
    return Library(REPO)


def session(library, calls):
    """Run a scripted MCP session in memory: list the tools, then make each call."""

    async def main():
        async with Client(create_server(library=library)) as client:
            tools = await client.list_tools()
            answers = [await client.call_tool(name, args) for name, args in calls]
            return tools.tools, answers

    return asyncio.run(main())


def shape(value, depth=0):
    """The shape of an answer: keys and value types, lists reduced to their first item."""
    if isinstance(value, dict):
        # Maps keyed by data (parameter, output or trace names) are reduced to one entry.
        return {k: shape(v, depth + 1) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [shape(value[0], depth + 1)] if value else []
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    return "null" if value is None else "string"


def test_scripted_mcp_session(library):
    tools, answers = session(library, list(CALLS.items()))
    assert tuple(t.name for t in tools) == TOOL_NAMES
    assert all(t.description and t.input_schema["type"] == "object" for t in tools)
    for (name, _), answer in zip(CALLS.items(), answers, strict=True):
        body = answer.structured_content
        assert not answer.is_error and "error" not in body, name
        assert body["disclaimer"] == DISCLAIMER
        assert body["catalog_hash"].startswith("sha256:") and body["library_version"]
        # The text form an agent reads is the same answer.
        assert json.loads(answer.content[0].text) == body


def test_mcp_answer_equals_static_json(library, built):
    _report, _builds, _catalog, dist = built
    calls = [("get_mechanism", {"id": mid}) for mid in REFERENCE]
    _tools, answers = session(library, calls)
    for mid, answer in zip(REFERENCE, answers, strict=True):
        static = json.loads((dist / "api/v1/mechanisms" / f"{mid}.json").read_text())
        assert answer.structured_content == static


def test_mcp_errors_are_answers_with_a_code(library):
    calls = [
        ("get_mechanism", {"id": "linkage.no_such_thing"}),
        ("simulate_mechanism", {"id": "linkage.slider_crank", "params": {"crank_mm": 1e6}}),
        ("compare_mechanisms", {"ids": ["linkage.slider_crank"]}),
        ("search_by_motion", {}),
    ]
    _tools, answers = session(library, calls)
    codes = [a.structured_content["error"]["code"] for a in answers]
    assert codes == ["unknown_mechanism", "param_out_of_range", "bad_request", "bad_request"]
    assert all(a.structured_content["disclaimer"] == DISCLAIMER for a in answers)


@pytest.mark.parametrize("tool", sorted(CALLS))
def test_response_contract(library, tool):
    """The shape of every tool answer is pinned. Set JUNKYARD_UPDATE_GOLDEN=1 to accept a change."""
    answer = getattr(library, tool)(*_positional(tool))
    got = json.dumps(shape(answer), indent=1, sort_keys=True) + "\n"
    file = GOLDEN / f"{tool}.shape.json"
    if os.environ.get("JUNKYARD_UPDATE_GOLDEN"):
        file.write_text(got)
    assert file.is_file(), f"{file.name} is missing: run with JUNKYARD_UPDATE_GOLDEN=1"
    assert got == file.read_text()


def _positional(tool):
    args = CALLS[tool]
    return {
        "search_mechanisms": lambda: (args["query"], None, None, None, None, None, args["limit"]),
        "search_by_motion": lambda: (args["path"], None, None, None, args["limit"]),
        "get_mechanism": lambda: (args["id"],),
        "get_kinematics": lambda: (args["id"],),
        "simulate_mechanism": lambda: (args["id"], args["params"], args["trajectory"]),
        "compare_mechanisms": lambda: (args["ids"],),
        "list_vocabulary": lambda: (args["kind"],),
    }[tool]()


def test_search_by_motion_finds_shapes(library):
    line = [[0, 0], [10, 0], [10, 0.01], [0, 0.01]]
    straight = library.search_by_motion(path=line, limit=200)
    found = {r["id"]: r["distance"] for r in straight["results"]}
    assert found["linkage.peaucellier_lipkin"] < 0.1
    assert straight["results"][0]["distance"] < 0.1
    circle = [[math.cos(t / 40 * math.tau), math.sin(t / 40 * math.tau)] for t in range(40)]
    assert library.search_by_motion(path=circle, limit=1)["results"][0]["distance"] < 0.01
    # The same shape moved, turned and scaled is the same query.
    moved = [[5 - 3 * y, -2 + 3 * x] for x, y in line]
    again = library.search_by_motion(path=moved, limit=6)["results"]
    assert [r["id"] for r in again] == [r["id"] for r in straight["results"][:6]]
    sine = [math.sin(k / 60 * math.tau) for k in range(60)]
    hits = library.search_by_motion(profile=sine, output_motion="linear_reciprocating", limit=3)
    # Every mechanism whose output is a pure sine ranks first; these two must be among them.
    assert {"linkage.scotch_yoke", "cam_intermittent.eccentric_cam"} <= {r["id"] for r in hits["results"]}  # fmt: skip
    only_types = library.search_by_motion(input_motion="rotary_continuous", limit=100)
    assert only_types["total"] >= 10 and only_types["resolution"]["by"] == "motion types"


def test_answers_are_deterministic(library):
    again = Library(REPO)
    for tool in CALLS:
        a = json.dumps(getattr(library, tool)(*_positional(tool)), sort_keys=True)
        assert a == json.dumps(getattr(again, tool)(*_positional(tool)), sort_keys=True)


def test_benchmark_runs_and_search_is_good_enough(library):
    report = run_benchmark(library, REPO / "benchmarks", motion=False)
    tuning, held_out = report["text"]["tuning"]["summary"], report["text"]["held_out"]["summary"]
    assert tuning["question_count"] == 100 and held_out["asked_count"] >= 150
    assert tuning["top3_percent"] >= 85, report["text"]["tuning"]["questions"]
    assert held_out["top3_percent"] >= 80
    assert held_out["out_of_scope_count"] >= 10 and held_out["out_of_scope_flagged_percent"] >= 80
    # The match label means something: strong first answers are right more often than weak ones.
    by = held_out["first_answer_by_match"]
    assert by["strong"]["first_right_percent"] > by["weak"]["first_right_percent"]
    assert report["disclaimer"] == DISCLAIMER
