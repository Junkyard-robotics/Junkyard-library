"""Step 2C part 5: the elastic (beam) solver and the beam mechanisms."""

from __future__ import annotations

import math

import numpy as np
import pytest

from junkyard.catalog import load_catalog
from junkyard.kin import CompileError, gates
from junkyard.kin import beam as beamlib
from junkyard.kin.simulate import simulate
from junkyard.models.description import Description
from junkyard.shapes.profiles import ratchet_wheel

from .conftest import REPO

BEAMS = [
    "lock.snap_fit_cantilever",
    "arm.tendon_driven_continuum",
    "coupling_guide.beam_coupling",
    "compliant.crimper",
    "compliant.passive_snap_fit_gripper",
    "compliant.spring_clamp",
    "compliant.bistable_snap_gripper",
    "compliant.direction_changer",
    "compliant.gripper_distributed",
    "compliant.contact_aided_path_generator",
    "compliant.morphing_trailing_edge",
]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(REPO, only=BEAMS)


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def edited(catalog, mid, edit):
    entry = catalog[mid]
    data = entry.description.model_dump(mode="json", exclude_none=True)
    edit(data)
    return entry.record, Description.model_validate(data)


# --- the beam model --------------------------------------------------------------


def test_hinge_springs_match_small_deflection_theory():
    p = beamlib.props(40.0, thickness=0.6, width=6.0, modulus=2000.0, max_strain=0.03, segments=24)
    ei = 2000.0 * 6.0 * 0.6**3 / 12
    assert p.ei == pytest.approx(ei)
    assert p.hinge_stiffness == pytest.approx(ei / (40.0 / 24))
    assert beamlib.cantilever_tip_stiffness(p) == pytest.approx(3 * ei / 40.0**3)
    # Hinges at the middles of equal pieces: the chain of springs is a cantilever
    # too soft by 1/(4 N^2) of its compliance.
    s_hinge = (np.arange(24) + 0.5) * p.piece
    compliance = float(np.sum((p.length - s_hinge) ** 2)) / p.hinge_stiffness
    assert compliance * beamlib.cantilever_tip_stiffness(p) == pytest.approx(1 - 1 / (4 * 24**2))


def test_thick_beams_are_refused():
    with pytest.raises(beamlib.BeamError):
        beamlib.props(4.0, thickness=1.2, width=6.0, modulus=2000.0, max_strain=0.03, segments=24)


def test_reference_shapes_start_and_end_where_drawn():
    start, end = np.array([0.0, 0.0]), np.array([20.0, 2.0])
    for shape in ({}, {"sweep": math.pi / 3}, {"tangents": (0.0, 0.0)}):
        length, pts = beamlib.hinge_points(start, end, 0.0, 12, **shape)
        assert len(pts) == 12
        assert length >= float(np.hypot(*(end - start))) - 1e-9
        assert np.all(np.isfinite(pts))
    _, arc = beamlib.hinge_points(start, end, 0.0, 12, sweep=math.pi / 3)
    # A circular arc: every hinge at the same distance from one centre.
    a, b, c = arc[0], arc[5], arc[11]
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    ux = ((a @ a) * (b[1] - c[1]) + (b @ b) * (c[1] - a[1]) + (c @ c) * (a[1] - b[1])) / d
    uy = ((a @ a) * (c[0] - b[0]) + (b @ b) * (a[0] - c[0]) + (c @ c) * (b[0] - a[0])) / d
    radii = np.hypot(arc[:, 0] - ux, arc[:, 1] - uy)
    assert np.ptp(radii) < 1e-6 * radii.mean()


def test_constant_curvature_tip():
    x, y = beamlib.constant_curvature_tip(10.0, math.pi / 2)
    assert (x, y) == pytest.approx((20 / math.pi, 20 / math.pi))
    assert beamlib.constant_curvature_tip(10.0, 0.0) == pytest.approx((10.0, 0.0))


# --- the solver ------------------------------------------------------------------


@pytest.mark.parametrize("mid", BEAMS)
def test_beam_mechanisms_pass_every_gate(catalog, mid):
    result = sim(catalog, mid)
    failed = [g for g in gates.kinematic_gates(result) if not g.passed]
    assert not failed, failed


def test_tendon_arm_bends_into_an_arc(catalog):
    result = sim(catalog, "arm.tendon_driven_continuum")
    block = result.computed["elastic"]
    assert block["strain_within_limit"] is True
    assert all(b["hinges_count"] > 0 for b in block["beams"])


def test_bistable_gripper_snaps_through(catalog):
    result = sim(catalog, "compliant.bistable_snap_gripper")
    effort = result.computed["elastic"]["input_effort_n"]
    # Pushing first takes force, then the beams pull the shuttle on.
    assert effort["max"] > 0 > effort["min"]
    assert all(m == 1 for m in result.solution.mobility[: result.solution.frames])


def test_contact_stops_the_node(catalog):
    result = sim(catalog, "compliant.contact_aided_path_generator")
    system, sol = result.system, result.solution
    node, collar = system.index("node"), system.point("NR")
    stop_x = system.point("E")[0]
    x = np.array([system.layout.world(q, node, collar)[0] for q in sol.q[: sol.frames]])
    assert x.max() == pytest.approx(stop_x, abs=1e-6)  # pressed against the stop
    assert x.min() < collar[0] - 0.5  # free on the other side
    # The tip path differs on the two sides: the stop stiffens one of them.
    drop = np.asarray(result.series["tip_height_mm"])
    travel = np.asarray(result.series["slider_travel_mm"])
    right = drop[np.argmax(travel)]
    left = drop[np.argmin(travel)]
    assert abs(right - left) > 0.1


def test_one_sided_profiles_need_beams(catalog):
    def strip_beams(data):
        joints = data["joints"]
        for j in joints:
            if j["type"] == "beam":
                j.clear()
                j.update(
                    {"id": "pin", "type": "revolute", "between": ["ground", "hook"], "at": "A"}
                )

    def make_one_sided(data):
        strip_beams(data)
        for j in data["joints"]:
            if j["type"] == "profile":
                j["one_sided"] = True

    record, desc = edited(catalog, "lock.snap_fit_cantilever", make_one_sided)
    with pytest.raises(CompileError, match="elastic solver"):
        simulate(record, desc, {})


# --- drawing ---------------------------------------------------------------------


@pytest.mark.parametrize("direction", [1, -1])
def test_ratchet_outline_goes_round_once(direction):
    pts = ratchet_wheel((0.0, 0.0), 12, 10.0, 1.5, direction)
    angles = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
    steps = np.diff(angles)
    # Counter-clockwise outline that never turns back on itself.
    assert np.all(steps > -1e-9)
    assert angles[-1] - angles[0] == pytest.approx(2 * math.pi, abs=2 * math.pi / 12)
