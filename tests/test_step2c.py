"""Step 2C, part 1: oscillating cam follower, keyframed drivers, belts over several
pulleys, worm hand in the exact ratios, ring and spring shapes."""

from __future__ import annotations

import math

import numpy as np
import pytest

from junkyard.catalog import load_catalog
from junkyard.kin import CompileError, gates
from junkyard.kin import cam as camlib
from junkyard.kin.simulate import simulate
from junkyard.models.description import Description

from .conftest import REPO


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(REPO)


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def changed(catalog, mid, edit):
    """The record and an edited copy of its description."""
    entry = catalog[mid]
    data = entry.description.model_dump(mode="json", exclude_none=True)
    edit(data)
    return entry.record, Description.model_validate(data)


def close(got, want, percent=0.5):
    return abs(got - want) <= percent / 100 * abs(want)


# --- 1. oscillating cam follower ------------------------------------------------

OSC = "cam_intermittent.disc_cam_oscillating_follower"


def _law(lift_deg=20.0):
    return camlib.MotionLaw.build(
        [
            (120, "cycloidal", math.radians(lift_deg)),
            (180, "dwell", None),
            (300, "cycloidal", 0.0),
            (360, "dwell", None),
        ]
    )


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_oscillating_profile_is_two_arcs_at_the_dwells(sign):
    base, roller, arm, lift = 36.0, 7.0, 70.0, 20.0
    prime = base + roller
    tip0 = np.array([0.0, prime])
    pivot0 = np.array([-sign * arm, prime])  # sign +1: lifting swings the arm counter-clockwise
    outline = camlib.profile_oscillating(_law(lift), tip0, pivot0, sign, roller)
    radius = np.linalg.norm(outline, axis=1)
    frame = math.hypot(arm, prime)
    rest = math.atan2(prime, arm)
    high = math.sqrt(frame**2 + arm**2 - 2 * frame * arm * math.cos(rest + math.radians(lift)))
    assert radius.min() == pytest.approx(base, abs=1e-6)
    assert radius.max() == pytest.approx(high - roller, abs=1e-6)
    # Samples every half degree: 300 to 360 is the low dwell, 120 to 180 the high one.
    assert np.allclose(radius[602:718], base, atol=1e-6)
    assert np.allclose(radius[242:358], high - roller, atol=1e-6)


def test_oscillating_pressure_angle_at_rest_comes_from_the_triangle():
    # With no lift at all the cam is a circle: the pressure angle is constant and is
    # 90 degrees minus the angle at the roller between arm and line to the cam centre.
    law = camlib.MotionLaw.build([(360, "dwell", None)])
    tip0, pivot0 = np.array([0.0, 40.0]), np.array([-60.0, 10.0])
    v1, v2 = pivot0 - tip0, -tip0
    at_roller = math.degrees(math.acos(float(v1 @ v2) / (np.linalg.norm(v1) * np.linalg.norm(v2))))
    got = camlib.pressure_angle_oscillating_deg(law, tip0, pivot0, 1.0)
    assert got == pytest.approx(abs(90.0 - at_roller), abs=1e-9)


@pytest.mark.parametrize(("swing", "base"), [(20, 36), (8, 28), (28, 46)])
def test_oscillating_follower_follows_the_law(catalog, swing, base):
    result = sim(catalog, OSC, swing_deg=swing, base_radius_mm=base)
    law = _law(swing)
    for cam_deg, got in zip(
        result.solution.inputs[:, 0], result.series["follower_swing_deg"], strict=True
    ):
        assert got == pytest.approx(math.degrees(law(math.radians(cam_deg))[0]), abs=1e-7)
    cam = result.computed["cams"][0]
    assert cam["motion"] == "oscillating"
    assert cam["max_lift_deg"] == pytest.approx(swing)
    assert cam["dwell_fraction"] == pytest.approx(1 / 3, abs=1e-6)
    assert cam["profile_radius_min_mm"] == pytest.approx(base, abs=1e-4)
    assert 0 < cam["pressure_angle_max_deg"] < 45
    contact = gates.contact(result)
    assert contact.passed, contact.detail


def test_oscillating_follower_errors(catalog):
    def millimetres(data):
        data["joints"][2]["segments"][0] = {"until_deg": 120, "law": "cycloidal", "lift_mm": 5}

    with pytest.raises(CompileError, match="lift_deg"):
        simulate(*changed(catalog, OSC, millimetres))

    def flat(data):
        data["joints"][2]["follower"] = "flat"

    with pytest.raises(CompileError, match="not a flat"):
        simulate(*changed(catalog, OSC, flat))

    def sharp_nose(data):
        data["joints"][2]["segments"] = [
            {"until_deg": 25, "law": "cycloidal", "lift_deg": 28},
            {"until_deg": 50, "law": "cycloidal", "lift_deg": 0},
            {"until_deg": 360, "law": "dwell"},
        ]

    with pytest.raises(CompileError, match="undercut"):
        simulate(*changed(catalog, OSC, sharp_nose))

    def off_base(data):
        data["points"]["T"] = [0, "prime_mm + 1"]

    with pytest.raises(CompileError, match="lift 0"):
        simulate(*changed(catalog, OSC, off_base))


def test_translating_cam_reports_its_dwell_share(catalog):
    result = sim(catalog, "cam_intermittent.disc_cam_roller_follower")
    cam = result.computed["cams"][0]
    assert "motion" not in cam
    assert cam["dwell_fraction"] == pytest.approx(1 / 3, abs=1e-6)


# --- 2. keyframed drivers ---------------------------------------------------------

KEYS = [[0, 0], [0.25, 1], [0.5, 1], [0.75, 0.5], [1, 0]]


def _keyed(data, keyframes=KEYS, **more):
    data["drivers"][0] |= {"wave": "keyframes", "keyframes": keyframes} | more


@pytest.mark.parametrize("ease", ["cycloidal", "poly345"])
def test_keyframes_hit_their_values_hold_and_have_continuous_speed(ease):
    from junkyard.kin.system import DriverProgram

    keys = ((0.0, 0.0), (0.25, 1.0), (0.5, 1.0), (0.75, 0.5), (1.0, 0.0))
    program = DriverProgram(
        "x_deg", "deg", 10.0, 50.0, False, "keyframes", keyframes=keys, ease=ease
    )
    v = program.values(120)
    assert len(v) == 121 and v[0] == v[-1] == 10.0
    assert v[30] == pytest.approx(50.0) and v[90] == pytest.approx(30.0)
    assert np.allclose(v[30:61], 50.0)  # the hold
    assert v.min() >= 10.0 - 1e-12 and v.max() <= 50.0 + 1e-12
    assert np.all(np.diff(v[:31]) > 0) and np.all(np.diff(v[60:91]) < 0)
    # Speed: zero at every keyframe, and no jump anywhere (fine sampling).
    for t, _ in keys:
        assert program.keyed(t)[1] == pytest.approx(0.0, abs=1e-9)
    fine = np.array([program.keyed(t)[1] for t in np.linspace(0, 1, 4001)])
    assert np.max(np.abs(np.diff(fine))) < 0.05 * np.max(np.abs(fine))
    # The rate is the derivative of the value.
    for t in (0.1, 0.2, 0.6, 0.9):
        h = 1e-6
        slope = (program.keyed(t + h)[0] - program.keyed(t - h)[0]) / (2 * h)
        assert program.keyed(t)[1] == pytest.approx(slope, rel=1e-5)
    twice = DriverProgram(
        "x_deg", "deg", 10.0, 50.0, False, "keyframes", cycles=2, keyframes=keys, ease=ease
    ).values(120)
    assert np.allclose(twice[:60], v[:120:2]) and twice[-1] == 10.0


def test_keyframed_driver_keeps_the_analysis_right(catalog):
    record, description = changed(catalog, "linkage.pin_joint", _keyed)
    result = simulate(record, description, {"arm_mm": 100, "swing_deg": 120})
    computed = result.computed
    assert computed["cycle"]["mode"] == "there_and_back"
    assert computed["cycle"]["wave"] == "keyframes"
    out = computed["outputs"]["arm_angle_deg"]
    # Extremes: the whole cycle is searched, and a held extreme reports where the hold begins.
    assert out["min"] == pytest.approx(0.0, abs=1e-9) and out["max"] == pytest.approx(120.0)
    assert out["stroke"] == pytest.approx(120.0)
    assert out["at_max"] == pytest.approx(120.0)
    assert out["at_max_cycle_percent"] == pytest.approx(25.0)
    assert out["at_min_cycle_percent"] == pytest.approx(0.0)
    # Velocity ratio is per unit of input, whatever the input does in time.
    assert out["velocity_ratio"]["min"] == pytest.approx(1.0)
    assert out["velocity_ratio"]["max"] == pytest.approx(1.0)
    assert out["velocity_ratio"]["mean"] is None
    # A quarter of the cycle is held. The slow start and end of a move are not rests.
    assert out["dwell_fraction"] == pytest.approx(0.25)
    # No reversal positions are claimed for an input that is not a steady rotation.
    assert "dead_points" not in computed and "quick_return_ratio" not in computed
    assert all(g.passed for g in gates.kinematic_gates(result))
    # The tip stops at the half-way keyframe on its way back.
    assert close(computed["traces"]["tip"]["length_mm"], 2 * 100 * math.radians(120))


def test_keyframed_crank_gives_the_same_extremes_as_a_steady_one(catalog):
    def half_turn(data):
        data["drivers"][0]["range_deg"] = [0, 180]

    def half_turn_keyed(data):
        half_turn(data)
        _keyed(data, [[0, 0], [0.2, 0], [0.5, 1], [0.7, 1], [1, 0]])

    steady = simulate(*changed(catalog, "linkage.slider_crank", half_turn)).computed
    keyed = simulate(*changed(catalog, "linkage.slider_crank", half_turn_keyed)).computed
    a, b = steady["outputs"]["slider_travel_mm"], keyed["outputs"]["slider_travel_mm"]
    for key in ("min", "max", "stroke"):
        assert b[key] == pytest.approx(a[key], rel=2e-3, abs=1e-6)
    for key in ("min", "max"):
        assert b["velocity_ratio"][key] == pytest.approx(a["velocity_ratio"][key], rel=1e-2)
    # Two holds of 20 % of the cycle each, and nothing else.
    assert b["dwell_fraction"] == pytest.approx(0.4)
    assert a["dwell_fraction"] < 0.1


def test_keyframed_driver_errors(catalog):
    from pydantic import ValidationError

    def bad(**driver):
        def edit(data):
            data["drivers"][0] |= driver

        return lambda: simulate(*changed(catalog, "linkage.pin_joint", edit))

    with pytest.raises(ValidationError, match="phase_deg has no effect"):
        bad(phase_deg=90)()
    with pytest.raises(ValidationError, match="keyframes"):
        bad(wave="keyframes")()
    with pytest.raises(ValidationError, match="keyframes"):
        bad(keyframes=KEYS)()
    with pytest.raises(CompileError, match="return to the value"):
        bad(wave="keyframes", keyframes=[[0, 0], [0.5, 1], [1, 0.5]])()
    with pytest.raises(CompileError, match="must increase"):
        bad(wave="keyframes", keyframes=[[0, 0], [0.5, 1], [0.5, 0.2], [1, 0]])()
    with pytest.raises(CompileError, match="from cycle fraction 0 to 1"):
        bad(wave="keyframes", keyframes=[[0.1, 0], [0.5, 1], [1, 0]])()
    with pytest.raises(CompileError, match="between 0 and 1"):
        bad(wave="keyframes", keyframes=[[0, 0], [0.5, 1.5], [1, 0]])()
    with pytest.raises(CompileError, match="never move"):
        bad(wave="keyframes", keyframes=[[0, 0.3], [0.5, 0.3], [1, 0.3]])()


def test_ccd_is_sequenced_by_keyframes_not_by_hidden_cams(catalog):
    entry = catalog["concept.numerical_ik_ccd"]
    assert not any(j.type in ("cam_contact", "rack_mesh") for j in entry.description.joints)
    assert [b.id for b in entry.description.bodies] == ["ground", "upper_arm", "forearm", "hand"]
    result = simulate(entry.record, entry.description)
    assert "cams" not in result.computed
    assert all(g.passed for g in gates.kinematic_gates(result))
    # One joint at a time, last joint first.
    programs = result.system.programs
    rate = np.array(
        [[abs(p.keyed(t)[1]) > 1e-9 for p in programs] for t in np.linspace(0, 1, 3601)]
    )
    assert rate.sum(axis=1).max() == 1
    first = [int(np.argmax(rate[:, d])) for d in range(3)]
    assert first[0] < first[1] < first[2]  # wrist, elbow, shoulder
