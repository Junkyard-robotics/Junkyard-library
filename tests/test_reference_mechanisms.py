"""Step 2A acceptance: the reference mechanisms build and match closed-form values within 0.5 %."""

from __future__ import annotations

import math
from math import gcd

import pytest

from junkyard.catalog import load_catalog
from junkyard.kin.simulate import simulate

from .conftest import REFERENCE, REPO


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(REPO)


def sim(catalog, mid, **params):
    entry = catalog[mid]
    return simulate(entry.record, entry.description, params)


def close(got, want, percent=0.5):
    return abs(got - want) <= percent / 100 * abs(want)


@pytest.mark.parametrize("mid", REFERENCE)
def test_reference_mechanism_is_ready(built, mid):
    build = built[1][mid]
    assert build.ready, build.failures()
    assert {g["gate"] for g in build.gate_summary() if g["passed"]} >= {
        "mobility", "closure", "continuity", "cycle", "closed_form", "frame", "text",
    }  # fmt: skip


@pytest.mark.parametrize("mid", REFERENCE)
def test_reference_mechanism_declares_closed_form_checks(catalog, mid):
    assert catalog[mid].record.checks, "a reference mechanism needs at least one closed-form check"


@pytest.mark.parametrize(("crank", "rod"), [(30, 100), (10, 70), (40, 140), (25, 75)])
def test_slider_crank_stroke_and_position(catalog, crank, rod):
    result = sim(catalog, "linkage.slider_crank", crank_mm=crank, rod_mm=rod)
    out = result.computed["outputs"]["slider_travel_mm"]
    assert close(out["stroke"], 2 * crank)
    # Position against the textbook formula x = r cos(t) + sqrt(l^2 - r^2 sin(t)^2), frame by frame.
    theta = [math.radians(60 + v) for v in result.solution.inputs[:, 0]]
    x0 = crank * math.cos(theta[0]) + math.sqrt(rod**2 - (crank * math.sin(theta[0])) ** 2)
    for t, travel in zip(theta, result.series["slider_travel_mm"], strict=True):
        want = crank * math.cos(t) + math.sqrt(rod**2 - (crank * math.sin(t)) ** 2) - x0
        assert abs(travel - want) < 1e-6


@pytest.mark.parametrize(
    ("a", "b", "c", "d"), [(100, 30, 90, 70), (115, 15, 80, 60), (85, 40, 110, 90)]
)
def test_crank_rocker_limits_and_class(catalog, a, b, c, d):
    result = sim(
        catalog, "linkage.four_bar_crank_rocker", ground_mm=a, crank_mm=b, coupler_mm=c, rocker_mm=d
    )
    out = result.computed["outputs"]["rocker_angle_deg"]

    def limit(reach):
        return 180 - math.degrees(math.acos((a * a + d * d - reach * reach) / (2 * a * d)))

    assert close(out["max"], limit(c - b))
    assert close(out["min"], limit(c + b))
    assert result.computed["four_bar"]["class"] == "crank_rocker"
    assert result.computed["four_bar"]["is_grashof"] is True
    assert result.computed["mobility"] == 1
    assert result.computed["traces"]["coupler_point"]["closed"] is True


@pytest.mark.parametrize(("pinion", "gear"), [(12, 30), (10, 40), (20, 20)])
def test_spur_pair_ratio(catalog, pinion, gear):
    result = sim(catalog, "gear.spur_pair", pinion_teeth=pinion, gear_teeth=gear)
    assert result.computed["ratios"]["gear"]["value"] == pytest.approx(pinion / gear, rel=1e-5)
    # The simulated turn of the gear, not only the exact ratio: opposite sense, pinion/gear of the input.
    turned = result.series["gear_turn_deg"][-1] - result.series["gear_turn_deg"][0]
    inputs = result.solution.inputs[:, 0]
    assert close(turned / (inputs[-1] - inputs[0]), -pinion / gear)
    # The loop closes in the fewest whole turns of both gears.
    assert close(turned, -360 * pinion / gcd(pinion, gear))


@pytest.mark.parametrize(("sun", "planet"), [(18, 18), (12, 24), (24, 12)])
def test_planetary_ratio(catalog, sun, planet):
    result = sim(catalog, "gear.planetary_set", sun_teeth=sun, planet_teeth=planet)
    ring = sun + 2 * planet
    want = sun / (sun + ring)
    assert result.computed["ratios"]["carrier"]["value"] == pytest.approx(want, rel=1e-5)
    inputs = result.solution.inputs[:, 0]
    carrier = result.series["carrier_turn_deg"]
    assert close((carrier[-1] - carrier[0]) / (inputs[-1] - inputs[0]), want)
    assert close(carrier[-1] - carrier[0], 360)


def test_pin_joint_arc(catalog):
    result = sim(catalog, "linkage.pin_joint", arm_mm=100, swing_deg=120)
    assert close(result.computed["outputs"]["arm_angle_deg"]["stroke"], 120)
    assert close(result.computed["traces"]["tip"]["length_mm"], 2 * 100 * math.radians(120))


def test_a_wrong_formula_fails_the_gate(repo_copy):
    """The closed-form gate is live: a record claiming a wrong stroke is not ready."""
    from junkyard.build import build

    path = repo_copy / "mechanisms/linkage/slider_crank/mechanism.yaml"
    path.write_text(path.read_text().replace("formula: 2 * crank_mm", "formula: 2.1 * crank_mm"))
    _, builds, _ = build(repo_copy, only=["linkage.slider_crank"], use_cache=False)
    assert not builds[0].ready
    assert {f["gate"] for f in builds[0].failures()} == {"closed_form"}


def test_a_non_grashof_crank_fails_the_gate(repo_copy):
    """A crank that cannot turn fully is caught, not animated."""
    from junkyard.build import build

    path = repo_copy / "mechanisms/linkage/four_bar_crank_rocker/mechanism.yaml"
    text = path.read_text().replace("default: 30, range: [15, 40]", "default: 75, range: [15, 80]")
    path.write_text(text)
    _, builds, _ = build(repo_copy, only=["linkage.four_bar_crank_rocker"], use_cache=False)
    assert not builds[0].ready
