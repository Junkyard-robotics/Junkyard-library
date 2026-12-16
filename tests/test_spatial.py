"""Step 2C part 6: the spatial solver, its drawing and the spatial mechanisms."""

from __future__ import annotations

import json
import math
import struct

import numpy as np
import pytest

from junkyard.build.mechanism import build_variant
from junkyard.catalog import load_catalog
from junkyard.kin import CompileError, gates
from junkyard.kin import spatial as sp
from junkyard.kin.simulate import simulate
from junkyard.models.description import Description
from junkyard.models.mechanism import MechanismRecord
from junkyard.render import gltf, png, svg

from .conftest import REPO

SPATIAL = [
    "coupling_guide.universal_joint",
    "gear.bevel_differential",
    "arm.delta_robot",
    "arm.six_axis_articulated",
    "arm.concentric_tube_robot",
]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(REPO, only=SPATIAL)


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def record(dof: int = 1) -> MechanismRecord:
    return MechanismRecord.model_validate(
        {
            "id": "arm.bench",
            "schema_version": "1.0.0",
            "canonical_name": "Bench",
            "family": "arm",
            "functions": ["position"],
            "input_motion": "rotary_continuous",
            "output_motion": "spatial_general",
            "dof": dof,
            "solver": "spatial",
            "summary": "A bench mechanism for the solver.",
            "updated_at": "2026-12-11",
        }
    )


def bench(description: dict, dof: int = 1):
    return simulate(record(dof), Description.model_validate(description))


def passed(result) -> dict[str, bool]:
    return {g.gate: g.passed for g in gates.kinematic_gates(result)}


SLIDER_CRANK = {
    # A crank about z, a ball-ended rod, and a slider on a rail that is offset
    # sideways and raised: the classic spatial slider-crank.
    "points": {
        "O": [0, 0, 0],
        "Oz": [0, 0, 1],
        "C": [30, 0, 0],
        "S": ["sqrt(100**2 - 20**2 - 15**2) + 30", 15, 20],
        "S2": [200, 15, 20],
    },
    "bodies": [
        {"id": "ground", "fixed": True},
        {"id": "crank", "shape": {"bar": ["O", "C"]}},
        {"id": "slider", "shape": {"disc": {"center": "S", "radius_mm": 4}}},
    ],
    "joints": [
        {"id": "pivot", "type": "revolute", "between": ["ground", "crank"], "at": "O", "axis": ["O", "Oz"]},
        {"id": "rail", "type": "prismatic", "between": ["ground", "slider"], "at": "S", "axis": ["S", "S2"]},
        {"id": "link", "type": "rod", "between": ["crank", "slider"], "at": ["C", "S"]},
    ],
    "drivers": [{"joint": "pivot", "range_deg": [0, 360]}],
    "outputs": [{"name": "x_mm", "kind": "x", "body": "slider", "point": "S"}],
}  # fmt: skip


# --- the solver --------------------------------------------------------------------


def test_rotation_vector_round_trip():
    for w in ([0.3, -0.2, 0.9], [0.0, 0.0, 1e-9], [2.0, 1.0, -1.5]):
        r = sp.rot_exp(np.array(w))
        assert np.allclose(r @ r.T, np.eye(3), atol=1e-12)
        assert np.allclose(sp.rot_log(r), w, atol=1e-9)


def test_spatial_slider_crank_matches_its_closed_form():
    result = bench(SLIDER_CRANK)
    theta = np.radians(result.solution.inputs[:, 0])
    want = 30 * np.cos(theta) + np.sqrt(100**2 - (30 * np.sin(theta) - 15) ** 2 - 20**2)
    assert np.abs(result.series["x_mm"] - want).max() < 1e-6
    assert set(result.solution.mobility) == {1}
    assert all(passed(result).values())
    # dx/dtheta from the Jacobian against the derivative of the closed form.
    k = 17
    eps = 1e-6
    f = lambda t: 30 * math.cos(t) + math.sqrt(100**2 - (30 * math.sin(t) - 15) ** 2 - 20**2)  # noqa: E731
    slope = (f(theta[k] + eps) - f(theta[k] - eps)) / (2 * eps)
    got = result.computed["outputs"]["x_mm"]["velocity_ratio"]
    assert got["min"] <= math.radians(slope) + 1e-9 <= got["max"] + 2e-9


def test_a_rod_is_not_a_body_so_its_spin_is_not_a_freedom():
    data = json.loads(json.dumps(SLIDER_CRANK))
    # The same mechanism with the rod as a body between two ball joints has one freedom more.
    data["bodies"].append({"id": "link_body", "shape": {"bar": ["C", "S"]}})
    data["joints"][2:] = [
        {"id": "ball_a", "type": "spherical", "between": ["crank", "link_body"], "at": "C"},
        {"id": "ball_b", "type": "spherical", "between": ["link_body", "slider"], "at": "S"},
    ]
    result = bench(data)
    assert set(result.solution.mobility) == {2}
    assert not passed(result)["mobility"]


def test_universal_joint_follows_the_textbook_law(catalog):
    for bend in (10.0, 30.0, 45.0):
        result = sim(catalog, "coupling_guide.universal_joint", bend_deg=bend)
        theta = np.radians(result.solution.inputs[:, 0])
        out = np.radians(result.series["output_angle_deg"])
        # tan(out) = tan(in) cos(bend): the input fork's pins start square to the plane of the shafts.
        want = np.unwrap(np.arctan2(np.sin(theta) * math.cos(math.radians(bend)), np.cos(theta)))
        assert np.abs(out - want).max() < 1e-9
        ratio = result.computed["outputs"]["output_angle_deg"]["velocity_ratio"]
        assert ratio["max"] == pytest.approx(1 / math.cos(math.radians(bend)), rel=1e-5)
        assert ratio["min"] == pytest.approx(math.cos(math.radians(bend)), rel=1e-5)
        # A spherical four-bar: one freedom, three redundant equations.
        assert result.computed["mobility"] == 1
        assert result.computed["redundant_constraints"] == 3


def test_bevel_differential_shares_the_turn(catalog):
    result = sim(catalog, "gear.bevel_differential")
    cage = result.solution.inputs[:, 0]
    left, right = result.series["left_wheel_deg"], result.series["right_wheel_deg"]
    assert np.abs(left + right - 2 * cage).max() < 1e-9
    assert result.series["left_lead_deg"].max() == pytest.approx(60 * 12 / 20)
    assert set(result.solution.mobility) == {2}


def test_gear_mesh_refuses_a_pitch_point_that_contradicts_the_teeth(catalog):
    entry = catalog["gear.bevel_differential"]
    data = entry.description.model_dump(mode="json", exclude_none=True)
    data["joints"][5]["teeth"] = ["pinion_teeth + 1", "side_teeth"]
    with pytest.raises(CompileError, match="does not match"):
        simulate(entry.record, Description.model_validate(data))


def test_delta_platform_only_translates(catalog):
    result = sim(catalog, "arm.delta_robot")
    lay, system = result.system.layout, result.system
    platform = system.index("platform")
    for q in result.solution.q:
        assert np.allclose(lay.R(q, platform), np.eye(3), atol=1e-9)
    # All arms lowered together (frame 12): the closed form of the record.
    z = result.series["platform_z_mm"][12]
    want = -60 * math.sin(math.radians(47)) - math.sqrt(
        140**2 - (60 + 60 * math.cos(math.radians(47)) - 24) ** 2
    )
    assert z == pytest.approx(want, abs=1e-6)


def test_arc_carries_its_tip_on_a_circle(catalog):
    result = sim(catalog, "arm.concentric_tube_robot")
    system = result.system
    arc = system.arcs[0]
    for k in (0, 13, 77):
        q = result.solution.q[k]
        length, roll = arc.shape(system.layout, q)
        curve = arc.curve(system.layout, q, points=9)
        # Every point of the tube is the same distance from the arc's centre.
        centre = np.array([120 * math.cos(roll), 120 * math.sin(roll), 60.0])
        assert np.allclose(np.linalg.norm(curve - centre, axis=1), 120.0, atol=1e-9)
        steps = np.linalg.norm(np.diff(curve, axis=0), axis=1)
        chord = 2 * 120 * math.sin(length / 8 / 240)
        assert np.allclose(steps, chord, atol=1e-9)
        tip = system.layout.world(q, system.index("middle_tip"), system.point("T1"))
        assert np.allclose(tip, curve[-1], atol=1e-6)


def test_couple_ties_two_joints():
    result = bench(
        {
            "points": {"A": [0, 0, 0], "Az": [0, 0, 1], "A1": [20, 0, 0], "B": [50, 0, 0], "By": [50, 1, 0], "B1": [50, 0, 20]},
            "bodies": [
                {"id": "ground", "fixed": True},
                {"id": "first", "shape": {"bar": ["A", "A1"]}},
                {"id": "second", "shape": {"bar": ["B", "B1"]}},
            ],
            "joints": [
                {"id": "ja", "type": "revolute", "between": ["ground", "first"], "at": "A", "axis": ["A", "Az"]},
                {"id": "jb", "type": "revolute", "between": ["ground", "second"], "at": "B", "axis": ["B", "By"]},
                {"type": "couple", "terms": [["jb", 3], ["ja", -1]]},
            ],
            "drivers": [{"joint": "ja", "range_deg": [0, 360]}],
            "outputs": [{"name": "second_deg", "kind": "joint", "joint": "jb"}],
        }
    )  # fmt: skip
    assert result.computed["outputs"]["second_deg"]["net_per_cycle"] == pytest.approx(120.0)
    assert result.computed["outputs"]["second_deg"]["velocity_ratio"]["mean"] == pytest.approx(
        1 / 3
    )


def test_a_driven_rod_is_a_telescopic_leg():
    result = bench(
        {
            "points": {"A": [0, 0, 0], "Ay": [0, 1, 0], "B": [60, 0, 0], "F": [0, 0, 80]},
            "bodies": [{"id": "ground", "fixed": True}, {"id": "boom", "shape": {"bar": ["A", "B"]}}],
            "joints": [
                {"id": "hinge", "type": "revolute", "between": ["ground", "boom"], "at": "A", "axis": ["A", "Ay"]},
                {"id": "leg", "type": "rod", "between": ["ground", "boom"], "at": ["F", "B"]},
            ],
            "drivers": [{"joint": "leg", "range_mm": [-15, 10]}],
            "outputs": [
                {"name": "length_mm", "kind": "distance", "body": "ground", "points": ["F", "B"], "other": "boom"},
                {"name": "boom_deg", "kind": "joint", "joint": "hinge"},
            ],
        }
    )  # fmt: skip
    out = result.computed["outputs"]
    assert out["length_mm"]["min"] == pytest.approx(85.0)
    assert out["length_mm"]["max"] == pytest.approx(110.0)
    # Law of cosines in the triangle hinge, foot, boom end.
    angle = lambda leg: math.degrees(math.acos((60**2 + 80**2 - leg**2) / (2 * 60 * 80)))  # noqa: E731
    assert out["boom_deg"]["stroke"] == pytest.approx(angle(110.0) - angle(85.0), abs=1e-3)


# --- what is refused ---------------------------------------------------------------


def test_spatial_points_need_three_coordinates_and_planar_ones_two(catalog):
    entry = catalog["coupling_guide.universal_joint"]
    data = entry.description.model_dump(mode="json", exclude_none=True)
    data["points"]["O"] = [0, 0]
    with pytest.raises(CompileError, match=r"\[x, y, z\]"):
        simulate(entry.record, Description.model_validate(data))
    planar = load_catalog(REPO, only=["linkage.pin_joint"])["linkage.pin_joint"]
    data = planar.description.model_dump(mode="json", exclude_none=True)
    name = next(iter(data["points"]))
    data["points"][name] = [0, 0, 0]
    with pytest.raises(CompileError, match="solver: spatial"):
        simulate(planar.record, Description.model_validate(data))


def test_planar_joints_and_outputs_are_refused_in_space():
    data = json.loads(json.dumps(SLIDER_CRANK))
    data["joints"][0] = {
        "id": "pivot",
        "type": "revolute",
        "between": ["ground", "crank"],
        "at": "O",
    }
    with pytest.raises(CompileError, match="needs its 'axis'"):
        bench(data)
    data = json.loads(json.dumps(SLIDER_CRANK))
    data["joints"].append(
        {"type": "pin_in_slot", "between": ["ground", "crank"], "at": "O", "axis": ["O", "C"]}
    )
    with pytest.raises(CompileError, match="spatial mechanism is made of"):
        bench(data)
    data = json.loads(json.dumps(SLIDER_CRANK))
    data["outputs"] = [{"name": "turn_deg", "kind": "rotation", "body": "crank"}]
    with pytest.raises(CompileError, match="spatial mechanism measures"):
        bench(data)


def test_a_reference_pose_that_does_not_close_is_reported():
    data = json.loads(json.dumps(SLIDER_CRANK))
    data["points"]["S"] = [130, 15, 20]
    data["joints"][2] = {
        "id": "link",
        "type": "rod",
        "between": ["crank", "slider"],
        "at": ["C", "S"],
    }
    data["joints"].append(
        {"id": "extra", "type": "spherical", "between": ["crank", "slider"], "at": "C"}
    )
    from junkyard.kin import SolveError

    with pytest.raises(SolveError) as caught:
        bench(data)
    assert caught.value.code in ("reference_pose", "no_solution")


def test_cycle_gate_wants_a_spoked_wheel_back_on_itself():
    def wheel(ratio: int) -> dict:
        return {
            "points": {"A": [0, 0, 0], "Az": [0, 0, 1], "A1": [20, 0, 0], "B": [50, 0, 0], "Bz": [50, 0, 1]},
            "bodies": [
                {"id": "ground", "fixed": True},
                {"id": "crank", "shape": {"bar": ["A", "A1"]}},
                {"id": "wheel", "shape": {"disc": {"center": "B", "radius_mm": 15, "axis": ["B", "Bz"], "spokes": 4}}},
            ],
            "joints": [
                {"id": "ja", "type": "revolute", "between": ["ground", "crank"], "at": "A", "axis": ["A", "Az"]},
                {"id": "jb", "type": "revolute", "between": ["ground", "wheel"], "at": "B", "axis": ["B", "Bz"]},
                {"type": "couple", "terms": [["jb", ratio], ["ja", -1]]},
            ],
            "drivers": [{"joint": "ja", "range_deg": [0, 360]}],
        }  # fmt: skip

    # A quarter turn brings four spokes back onto themselves; a third of a turn does not.
    assert passed(bench(wheel(4)))["cycle"]
    assert not passed(bench(wheel(3)))["cycle"]


# --- the drawing -------------------------------------------------------------------


@pytest.fixture(scope="module")
def differential_doc(catalog):
    variant = build_variant(catalog["gear.bevel_differential"], "default", {}, True)
    assert variant.passed, [g for g in variant.gates if not g.passed]
    return variant.motion


def test_motion_document_lists_projected_items_and_orders(differential_doc):
    doc = differential_doc
    space = doc["space"]
    assert doc["bodies"] == [] and doc["connectors"] == []
    kinds = {item["kind"] for item in space["items"]}
    assert kinds == {"line", "disc", "solid"}
    n = len(space["items"])
    assert len(space["order_at"]) == doc["frames"]
    for order in space["order"]:
        assert sorted(order) == list(range(n))
    for item in space["items"]:
        if item["kind"] == "solid":
            # Held once in each body's own frame and placed by the body's pose.
            assert all(mesh["body"] in range(len(space["bodies"])) for mesh in item["meshes"])
            continue
        assert len(item["frames"]) in (1, doc["frames"] + 1)
        if item["kind"] == "disc":
            assert all(len(frame) == 6 for frame in item["frames"])
    # A disc's two radii stay equal in space; in the picture they are conjugate half-diameters.
    ring = next(i for i in space["items"] if i["kind"] == "disc" and i.get("spokes") == 6)
    assert ring["body"] == "cage"


def test_far_items_are_drawn_first(catalog):
    """A plate lying flat under a post: seen from above the plate is behind, from below in front."""
    base = {
        "points": {"A": [-30, -30, 0], "B": [30, -30, 0], "C": [30, 30, 0], "D": [-30, 30, 0],
                   "O": [0, 0, 0], "T": [0, 0, 50], "P": [10, 0, 50], "Pz": [10, 0, 60]},
        "bodies": [
            {"id": "ground", "fixed": True, "shapes": [{"plate": ["A", "B", "C", "D"]}, {"bar": ["O", "T"]}]},
            {"id": "arm", "shape": {"bar": ["T", "P"]}},
        ],
        "joints": [{"id": "j", "type": "revolute", "between": ["ground", "arm"], "at": "T", "axis": ["O", "T"]}],
        "drivers": [{"joint": "j", "range_deg": [0, 360]}],
    }  # fmt: skip
    from junkyard.shapes import spatial as display

    for elevation, plate_first in ((30, True), (-30, False)):
        data = dict(base, view={"azimuth_deg": -60, "elevation_deg": elevation})
        doc, _ = display.build(bench(data))
        order = doc["space"]["order"][doc["space"]["order_at"][0]]
        kinds = [doc["space"]["items"][i]["kind"] for i in order]
        assert (kinds.index("ring") < kinds.index("line")) == plate_first


def test_every_renderer_draws_a_spatial_document(differential_doc):
    doc = differential_doc
    still = svg.plate_svg(doc)
    assert still.count("<path") > len(doc["space"]["items"])
    moving = svg.plate_svg(doc, animated=True)
    # One animated path per item in <defs>; one group of references per drawing order in use.
    assert moving.count('<animate attributeName="d"') >= len(doc["space"]["items"]) - 2
    used = {doc["space"]["order_at"][k] for k in range(0, doc["frames"], 2)}
    assert moving.count('attributeName="visibility"') == (len(used) if len(used) > 1 else 0)
    assert "<use " in moving
    assert png.thumbnail(doc)[:8] == b"\x89PNG\r\n\x1a\n"
    model = gltf.glb(doc)
    size = struct.unpack("<I", model[12:16])[0]
    header = json.loads(model[20 : 20 + size])
    names = {node["name"] for node in header["nodes"]}
    assert {"cage", "left_shaft", "right_shaft", "z_up"} <= names
    # Only the root is in the scene; it turns z up.
    root = header["scenes"][0]["nodes"]
    assert len(root) == 1 and header["nodes"][root[0]]["name"] == "z_up"
    assert header["animations"][0]["channels"]


def test_flat_paths_are_measured_in_their_own_plane():
    turn = np.linspace(0, 2 * math.pi, 120, endpoint=False)
    tilt = sp.rot_exp(np.array([0.4, -0.7, 0.2]))
    circle = np.column_stack([25 * np.cos(turn), 25 * np.sin(turn), np.zeros_like(turn)]) @ tilt.T
    flat = sp.flatten_path(circle + np.array([5.0, -3.0, 9.0]))
    assert np.allclose(np.linalg.norm(flat, axis=1), 25.0, atol=1e-9)
    assert sp.out_of_plane(circle) == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("mid", SPATIAL[:3])
def test_spatial_mechanisms_pass_at_every_corner(catalog, mid):
    """A57, for space: every corner of the parameter ranges solves and passes its gates.
    Three records with few parameters stand for the batch here; the others were swept while
    they were written."""
    import itertools

    entry = catalog[mid]
    params = entry.record.params
    for combo in itertools.product(*[p.range for p in params]):
        over = {p.name: float(v) for p, v in zip(params, combo, strict=True)}
        result = simulate(entry.record, entry.description, over)
        assert all(passed(result).values()), (over, passed(result))
