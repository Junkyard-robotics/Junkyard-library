"""Step 2C cams and latches: spring-held contact, scroll, barrel cam."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from junkyard import expr
from junkyard.catalog import load_catalog
from junkyard.kin import CompileError
from junkyard.kin import contact as ct
from junkyard.kin.simulate import simulate
from junkyard.models.description import Description
from junkyard.shapes.display import build_display, motion_document

DETENT = "lock.detent"
WEDGE = "gripper.parallel_wedge"
COLLET = "gripper.collet"
CHUCK = "gripper.scroll_chuck"
SPRING_GRIP = "gripper.spring_closed_cam_opened"
BARREL = "cam_intermittent.cylindrical_cam_translating_follower"
LATCH = "lock.spring_latch"
CHANGER = "lock.tool_changer"
GRAPPLE = "lock.latching_end_effector"
PRESSED = [DETENT, WEDGE, COLLET, SPRING_GRIP, LATCH, CHANGER]


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(Path(__file__).resolve().parents[1])


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def changed(catalog, mid, edit):
    entry = catalog[mid]
    data = entry.description.model_dump(exclude_none=True)
    edit(data)
    return entry.record, Description.model_validate(data)


def derived(catalog, mid, name, **params):
    entry = catalog[mid]
    names = {**entry.record.defaults(), **params}
    for key, formula in entry.description.derived.items():
        names[key] = expr.number(formula, names)
    return names[name]


# -- the distance between thickened chains --------------------------------------


def test_gap_disc_and_segment():
    seg = np.array([[0.0, 0.0], [10.0, 0.0]])
    assert ct.gap(np.array([[5.0, 3.0]]), 1.0, False, seg, 0.0, False) == pytest.approx(2.0)
    assert ct.gap(np.array([[5.0, 0.5]]), 1.0, False, seg, 0.0, False) == pytest.approx(-0.5)
    # Past the end of the segment the distance is to its end point.
    assert ct.gap(np.array([[13.0, 4.0]]), 0.0, False, seg, 0.0, False) == pytest.approx(5.0)


def test_gap_sees_a_point_deep_inside_a_closed_outline():
    square = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]])
    inside = ct.gap(np.array([[5.0, 5.0]]), 0.5, False, square, 0.0, True)
    assert inside == pytest.approx(-5.5)
    # The same outline left open has no inside.
    assert ct.gap(np.array([[5.0, 5.0]]), 0.5, False, square, 0.0, False) > 0


def test_gap_sees_crossing_segments():
    a = np.array([[0.0, -1.0], [0.0, 1.0]])
    b = np.array([[-1.0, 0.0], [1.0, 0.0]])
    assert ct.gap(a, 0.0, False, b, 0.0, False) < 0


# -- records on the pressed joint ------------------------------------------------


@pytest.mark.parametrize("mid", PRESSED)
def test_pressed_followers_never_overlap(catalog, mid):
    result = sim(catalog, mid)
    system = result.system
    lay = system.layout
    joints = [c for c in system.constraints if isinstance(c, ct.Pressed)]
    assert joints
    q = np.asarray(result.solution.q)
    for eq in joints:
        worst = min(eq.clearance(lay, qk, eq.measure.value(lay, qk)) for qk in q)
        assert worst > -1e-6 * (eq.high - eq.low)


def test_detent_ball_rides_from_notch_to_land(catalog):
    lift = np.array(sim(catalog, DETENT).series["ball_lift_mm"])
    flank = derived(catalog, DETENT, "flank_deg")
    r, h = 3.0, 2.5
    assert lift.min() == pytest.approx(0.0, abs=1e-6)  # sitting in a notch
    assert lift.max() == pytest.approx(h + r - r / math.sin(math.radians(flank)), rel=1e-6)


def test_wedge_jaws_follow_the_wedge_both_ways(catalog):
    result = sim(catalog, WEDGE)
    piston = np.array(result.series["piston_travel_mm"])
    gap = np.array(result.series["jaw_gap_mm"])
    # The springs keep the rollers on the faces: the gap is a straight function of the piston.
    slope = -2 * math.tan(math.radians(20))
    assert np.allclose(gap - gap[np.argmin(piston)], slope * (piston - piston.min()), atol=1e-6)


def test_collet_tilt_matches_the_cone_triangle(catalog):
    for params in ({}, {"taper_deg": 15, "draw_mm": 3}):
        bend = np.array(sim(catalog, COLLET, **params).series["finger_bend_deg"])
        assert np.ptp(bend) == pytest.approx(
            derived(catalog, COLLET, "bend_deg", **params), rel=1e-4
        )


def test_spring_gripper_rests_on_the_part_then_opens(catalog):
    swing = np.array(sim(catalog, SPRING_GRIP).series["jaw_swing_deg"])
    assert swing.max() == pytest.approx(0.0, abs=1e-6)  # closed on the part, not on the cam
    assert -swing.min() == pytest.approx(derived(catalog, SPRING_GRIP, "open_deg"), rel=1e-4)


def test_latch_catches_the_pin_and_lets_go_only_when_pressed(catalog):
    result = sim(catalog, LATCH)
    hook = np.array(result.series["hook_swing_deg"])
    lid = np.array(result.series["lid_angle_deg"])
    button = np.array(result.series["button_travel_mm"])
    shut = (lid < 1e-6) & (button < 1e-6)
    assert shut.any()
    assert np.allclose(hook[shut], 0.0, atol=1e-6)  # back upright, over the pin
    # On the way in, with the button let go, the striker swings the hook aside before it snaps back.
    closing = (button < 1e-6) & (lid > 1e-6)
    assert closing.any()
    assert hook[closing].min() < -10


def test_pressed_rejects_a_travel_in_the_wrong_unit(catalog):
    def edit(data):
        spring = next(j for j in data["joints"] if j.get("id") == "spring")
        spring["travel_deg"] = spring.pop("travel_mm")

    record, desc = changed(catalog, DETENT, edit)
    with pytest.raises(CompileError, match="travel_mm"):
        simulate(record, desc, {})


def test_pressed_needs_a_joint_to_slide_or_turn_on(catalog):
    def edit(data):
        spring = next(j for j in data["joints"] if j.get("id") == "spring")
        spring["between"] = ["rail", "plunger"]

    record, desc = changed(catalog, DETENT, edit)
    with pytest.raises(CompileError, match="revolute, flexure or prismatic"):
        simulate(record, desc, {})


# -- grips on contact-driven parts ----------------------------------------------


def test_tool_rises_only_while_the_balls_are_out(catalog):
    result = sim(catalog, CHANGER)
    tool = np.array(result.series["tool_lift_mm"])
    ball = np.array(result.series["ball_out_mm"])
    lifted = tool > 1e-6
    assert lifted.any()
    assert np.allclose(ball[lifted], 3.0, atol=1e-6)


def test_payload_rises_only_with_the_hooks_shut(catalog):
    result = sim(catalog, GRAPPLE)
    payload = np.array(result.series["payload_lift_mm"])
    rod = np.array(result.series["rod_travel_mm"])
    assert payload.max() == pytest.approx(24.0)
    assert np.all(rod[payload > 1e-6] < 1e-6)


# -- scroll and barrel cam -------------------------------------------------------


def test_scroll_moves_all_jaws_alike(catalog):
    result = sim(catalog, CHUCK, lead_mm=8, key_turn_deg=450)
    one = np.array(result.series["jaw_1_radius_mm"])
    two = np.array(result.series["jaw_2_radius_mm"])
    turn = np.array(result.series["scroll_turn_deg"])
    assert np.allclose(one, two, atol=1e-9)
    assert np.allclose(one[0] - one, 8 * (turn - turn[0]) / 360, atol=1e-6)


def test_scroll_jaw_must_slide_through_the_centre(catalog):
    def edit(data):
        guide = next(j for j in data["joints"] if j["type"] == "prismatic" and j["at"] == "AF")
        guide["axis"] = ["A0", "A3"]  # the jaw's side edge, off the centre line

    record, desc = changed(catalog, CHUCK, edit)
    with pytest.raises(CompileError, match="through the scroll centre"):
        simulate(record, desc, {})


def test_barrel_follower_matches_its_law_and_its_groove(catalog):
    result = sim(catalog, BARREL)
    system = result.system
    info = system.barrels[0]
    travel = np.array(result.series["follower_travel_mm"])
    turns = np.radians(np.array(result.series["drum_turn_deg"]))
    assert np.allclose(travel, [info.law(t)[0] for t in turns], atol=1e-6)
    doc, _ = motion_document(result, build_display(system), "default")
    groove = next(c for c in doc["connectors"] if c["kind"] == "groove")
    pin_x = -0.5 * 30  # G, the pin, in the reference pose
    for k in (0, 17, 40, 90):
        top = groove["frames"][k][0]  # phi = 0: the top of the drum, where the pin is
        assert top[0] == pytest.approx(pin_x + travel[k], abs=2e-3)
        assert top[1] == pytest.approx(derived(catalog, BARREL, "drum_r_mm"), abs=2e-3)


def test_barrel_follower_must_slide_along_the_drum(catalog):
    def edit(data):
        guide = next(j for j in data["joints"] if j["type"] == "prismatic")
        guide["axis"] = ["G", "G1"]

    record, desc = changed(catalog, BARREL, edit)
    with pytest.raises(CompileError, match="parallel to the drum axis"):
        simulate(record, desc, {})


def test_travel_relative_to_a_moving_body(catalog):
    result = sim(catalog, CHANGER)
    piston = np.array(result.series["piston_travel_mm"])
    stroke = derived(catalog, CHANGER, "stroke_mm")
    # Measured inside the master, which itself rises 30 mm: the piston stroke alone.
    assert piston.min() == pytest.approx(0.0, abs=1e-6)
    assert piston.max() == pytest.approx(stroke, rel=1e-6)
