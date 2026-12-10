"""Step 2C events: one-way, slip and switched grips, intermittent gearing, body symmetry."""

from __future__ import annotations

import math

import numpy as np
import pytest

from junkyard.catalog import load_catalog
from junkyard.kin import CompileError, gates
from junkyard.kin import event as ev
from junkyard.kin.planar import SolveError
from junkyard.kin.simulate import simulate
from junkyard.models.description import Description

ROLLER = "coupling_guide.roller_ramp_clutch"
SLIP = "coupling_guide.slip_clutch"
DOG = "coupling_guide.dog_clutch"
BRAKE = "coupling_guide.spring_applied_brake"
RACK = "cam_intermittent.ratchet_linear"
INCHWORM = "actuation.piezo_inchworm_motor"
MESH = "cam_intermittent.intermittent_gearing"
EVENTS = [ROLLER, SLIP, DOG, BRAKE, RACK, INCHWORM, MESH]


@pytest.fixture(scope="module")
def catalog():
    from pathlib import Path

    return load_catalog(Path(__file__).resolve().parents[1])


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def changed(catalog, mid, edit):
    entry = catalog[mid]
    data = entry.description.model_dump(mode="json", exclude_none=True)
    edit(data)
    return entry.record, Description.model_validate(data)


# --- the couplings on their own ----------------------------------------------------


def test_roller_clutch_carries_forward_and_keeps_every_degree():
    c = ev.OneWayCoupling(0.0)
    seen = []
    for x in [0, 1, 2, 1.5, 1, 1.5, 2.5, 3]:
        seen.append(c(x)[0])
        c.commit(x)
    # Back from 2 to 1 leaves it at 2; it moves again as soon as the driver turns forward.
    assert seen == pytest.approx([0, 1, 2, 2, 2, 2.5, 3.5, 4])


def test_a_new_pawl_takes_the_tooth_ahead_and_never_jumps_back():
    c = ev.OneWayCoupling(1.0)
    catch, wheel = c.fresh(0.0, -2.25)  # driver 2.25 pitches ahead of the follower
    value, slope, _ = c.value(0.0, (catch, wheel))
    assert value == pytest.approx(-2.25) and slope == 0.0
    value, _, _ = c.value(0.75, (catch, wheel))  # reaches the next tooth face, three pitches
    assert value == pytest.approx(-2.25)
    value, slope, _ = c.value(1.25, (catch, wheel))
    assert value == pytest.approx(-1.75) and slope == 1.0


def test_slip_follows_between_stops_and_slips_past_them():
    s = ev.Slip(-1.0, 1.0)
    state, seen = 0.0, []
    for x in [0, 0.5, 2, 3, 2, 0, -3, -2, 0]:
        y, _, state = s.value(x, state)
        seen.append(y)
    assert seen == pytest.approx([0, 0.5, 1, 1, 0, -1, -1, 0, 1])


def test_a_dog_out_of_line_waits_for_the_next_gap_and_locks_without_a_jump():
    dog = ev.Follow(math.pi / 3)
    state = dog.fresh(0.5, 0.0)
    assert state[0] == "wait"
    for d in (0.6, 0.9, 1.0):
        y, slope, state = dog.value(d, state)
        assert y == 0.0 and slope == 0.0
    y, slope, state = dog.value(1.05, state)
    assert state[0] == "on" and slope == 1.0
    assert y == pytest.approx(1.05 - math.pi / 3)  # continuous: zero at the gap, then follows


def test_intermittent_mesh_moves_over_the_toothed_arc_only():
    mesh = ev.IntermittentMesh(ratio=0.5, arc=math.pi)
    values = [mesh(t)[0] for t in (0, 1, math.pi, 4, 2 * math.pi, 2 * math.pi + 1)]
    assert values == pytest.approx(
        [0, -0.5, -math.pi / 2, -math.pi / 2, -math.pi / 2, -math.pi / 2 - 0.5]
    )
    assert mesh(1.0)[1] == -0.5 and mesh(4.0)[1] == 0.0
    with pytest.raises(ev.EventError):
        ev.IntermittentMesh(1.0, 2 * math.pi)


# --- the records ----------------------------------------------------------------------


@pytest.mark.parametrize("mid", EVENTS)
def test_event_records_pass_every_kinematic_gate(catalog, mid):
    result = sim(catalog, mid)
    failed = [g for g in gates.kinematic_gates(result) if not g.passed]
    assert not failed, failed


def test_roller_clutch_hub_never_turns_back(catalog):
    hub = np.array(sim(catalog, ROLLER).series["hub_turn_deg"])
    assert np.all(np.diff(hub) >= -1e-9)
    assert hub[-1] - hub[0] == pytest.approx(120.0)


def test_slip_clutch_arm_runs_stop_to_stop_while_the_input_slips(catalog):
    result = sim(catalog, SLIP)
    arm = np.array(result.series["arm_turn_deg"])
    assert arm.min() == pytest.approx(-40.0) and arm.max() == pytest.approx(40.0)
    assert np.ptp(result.series["input_turn_deg"]) == pytest.approx(180.0)


def test_dog_clutch_hub_stands_while_disengaged_and_turns_once_while_engaged(catalog):
    hub = np.array(sim(catalog, DOG).series["hub_turn_deg"])
    frames = len(hub) - 1
    assert np.ptp(hub[: frames // 4 - 1]) == pytest.approx(0.0, abs=1e-9)
    assert np.ptp(hub[3 * frames // 4 + 1 :]) == pytest.approx(0.0, abs=1e-9)
    assert hub[-1] - hub[0] == pytest.approx(360.0)


def test_linear_ratchet_walks_out_and_back_in_whole_teeth(catalog):
    result = sim(catalog, RACK)
    rack = np.array(result.series["rack_travel_mm"])
    carrier = np.array(result.series["carrier_travel_mm"])
    pitch = math.pi * 2
    assert rack[0] == pytest.approx(rack[-1], abs=1e-9)
    assert np.ptp(rack) == pytest.approx(2 * pitch)  # two strokes of one tooth each
    # The bar never moves while the carrier stands, as when the pawl is flipped over.
    standing = np.abs(np.diff(carrier)) < 1e-12
    assert standing.any() and np.allclose(np.diff(rack)[standing], 0.0, atol=1e-9)


def test_inchworm_rod_moves_one_stretch_per_step(catalog):
    rod = np.array(sim(catalog, INCHWORM).series["rod_travel_mm"])
    levels = sorted({round(v, 6) for v in rod})
    assert levels[0] == pytest.approx(0.0) and levels[-1] == pytest.approx(4.0)
    assert {0.0, 2.0, 4.0} <= {round(v, 6) for v in rod}


def test_both_clamps_closed_while_the_stack_moves_is_refused(catalog):
    def stretch_while_clamped(data):
        stack = data["drivers"][0]
        # Start stretching while the rear clamp is still closed (it opens at 1/24 to 2/24).
        stack["keyframes"] = [
            [0, 0],
            [0.5 / 24, 0],
            [1.5 / 24, 1],
            [5 / 24, 1],
            [6 / 24, 0],
            [1, 0],
        ]

    record, description = changed(catalog, INCHWORM, stretch_while_clamped)
    with pytest.raises(SolveError) as caught:
        simulate(record, description, {})
    assert caught.value.code == "event"
    assert "pull it different ways" in caught.value.message


def test_intermittent_gearing_steps_and_dwells(catalog):
    result = sim(catalog, MESH)
    driven = np.array(result.series["driven_turn_deg"])
    assert driven[-1] - driven[0] == pytest.approx(-90.0)
    moving = np.abs(np.diff(driven)) > 1e-9
    assert 0.2 < moving.mean() < 0.3  # six teeth of 24: a quarter of the turn


def test_brake_drum_turns_only_with_the_shoes_off(catalog):
    result = sim(catalog, BRAKE)
    drum = np.array(result.series["drum_turn_deg"])
    lift = np.array(result.series["plunger_lift_mm"])
    turning = np.abs(np.diff(drum)) > 1e-9
    assert np.all(np.minimum(lift[1:], lift[:-1])[turning] >= 4.0 - 1e-6)


# --- compile-time refusals ---------------------------------------------------------


def test_a_clutch_needs_a_when():
    from junkyard.models.description import ClutchGrip

    with pytest.raises(ValueError, match="needs 'when'"):
        ClutchGrip.model_validate({"type": "clutch", "between": ["a", "b"]})


def test_grips_on_one_follower_share_a_slide_line(catalog):
    def skew(data):
        data["points"]["SK"] = [1, 1]
        data["joints"][-1]["axis"] = ["D0", "SK"]

    record, description = changed(catalog, INCHWORM, skew)
    with pytest.raises(CompileError, match="same slide line"):
        simulate(record, description, {})


def test_a_false_symmetry_fails_the_cycle_gate(catalog):
    def five(data):
        hub = next(b for b in data["bodies"] if b["id"] == "hub")
        hub["symmetry_count"] = 5

    record, description = changed(catalog, ROLLER, five)
    cycle = gates.cycle(simulate(record, description, {}))
    assert not cycle.passed and "does not look the same" in cycle.detail
