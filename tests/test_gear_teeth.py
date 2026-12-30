"""Teeth as drawn: they interleave, and the solid bevel gears are sound."""

import math
from collections import Counter

import numpy as np
import pytest

from junkyard.build.mechanism import build_variant
from junkyard.catalog import REPO_ROOT, load_catalog
from junkyard.render import gltf, png, solid, svg, tokens
from junkyard.shapes.bevel import axes, bevel_gear, phases
from junkyard.shapes.profiles import point_in_polygon

RACKS = {
    "actuation.pneumatic_rotary_actuator": ["pinion_teeth"],
    "gear.rack_and_pinion": ["pinion_teeth"],
    "gear.double_rack_opposed": ["pinion_teeth"],
    "gripper.parallel_rack_pinion": ["pinion_teeth"],
}


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


def placed(body: dict, ring, k: int) -> np.ndarray:
    k = k if len(body["a"]) > 1 else 0
    a, p = math.radians(body["a"][k]), np.asarray(ring)
    c, s = math.cos(a), math.sin(a)
    return p @ np.array([[c, s], [-s, c]]) + [body["x"][k], body["y"][k]]


def toothed(doc: dict) -> list[tuple[dict, list]]:
    return [(b, s["rings"][0]) for b in doc["bodies"] for s in b["shapes"] if "line" in s]


@pytest.mark.parametrize("mid", sorted(RACKS))
def test_pinion_teeth_enter_the_gaps_of_the_rack(catalog, mid):
    entry = catalog[mid]
    values = entry.record.defaults()
    for name in RACKS[mid]:
        for teeth in (values[name], values[name] + 1, values[name] + 3):
            doc = build_variant(entry, "t", {name: float(teeth)}, True).motion
            parts = toothed(doc)
            assert len(parts) >= 2
            for k in range(0, doc["frames"], 7):
                rings = [(b["id"], placed(b, r, k)) for b, r in parts]
                for i, (one, p) in enumerate(rings):
                    for other, q in rings[i + 1 :]:
                        if one == other:
                            continue
                        inside = sum(point_in_polygon(v, q) for v in p)
                        inside += sum(point_in_polygon(v, p) for v in q)
                        assert inside == 0, (mid, teeth, k, one, other, inside)


@pytest.mark.parametrize("teeth,height", [(18, 36.0), (36, 18.0), (10, 25.0)])
def test_bevel_solid_is_closed_and_its_teeth_point_at_the_apex(teeth, height):
    centre, apex = np.array([0.0, 0.0, height]), np.zeros(3)
    body = bevel_gear(centre, apex, teeth, 2.0, 8.0)
    edges = Counter((f[i], f[(i + 1) % len(f)]) for f in body.faces for i in range(len(f)))
    assert set(edges.values()) == {1}
    assert all((b, a) in edges for a, b in edges)  # every edge is shared by two faces
    volume = 0.0
    for face in body.faces:
        p = body.verts[face]
        volume += sum(float(p[0] @ np.cross(p[i], p[i + 1])) for i in range(1, len(p) - 1)) / 6
    assert volume > 0  # faces look outwards
    n = len(body.verts) // 2
    assert np.allclose(np.cross(body.verts[:n], body.verts[n:]), 0.0, atol=1e-9)


def test_meshing_bevel_teeth_do_not_overlap(catalog):
    """On the shared pitch line a tooth of one gear faces a gap of the other."""
    for mid, overrides in (
        ("gear.bevel_pair", {}),
        ("gear.bevel_pair", {"pinion_teeth": 21.0, "gear_teeth": 40.0}),
        ("gear.bevel_differential", {"side_teeth": 19.0, "pinion_teeth": 11.0}),
    ):
        variant = build_variant(catalog[mid], "t", overrides, True)
        assert variant.passed, [g for g in variant.gates if not g.passed]
        system, layout = variant.result.system, variant.result.system.layout
        phase = phases(system)
        shapes = {(b.id, s.bevel.center): s.bevel for b in system.description.bodies
                  for s in b.all_shapes() if s.kind == "bevel"}  # fmt: skip
        sol = variant.result.solution
        for joint in system.description.joints:
            if joint.type != "gear_mesh":
                continue
            keys = list(zip(joint.between, joint.at, strict=True))
            carrier = system.index(joint.carrier)
            for k in range(0, sol.frames, 11):
                pitch = layout.world(sol.q[k], carrier, system.point(joint.pitch))
                parts = []
                for key in keys:
                    centre = system.point(shapes[key].center)
                    u, e1, e2 = axes(centre, system.point(shapes[key].apex))
                    body = system.index(key[0])
                    arm = pitch - layout.world(sol.q[k], body, centre)
                    e1, e2 = (layout.direction(sol.q[k], body, e) for e in (e1, e2))
                    angle = math.atan2(float(arm @ e2), float(arm @ e1)) - phase[key]
                    way = np.cross(layout.direction(sol.q[k], body, u), arm)
                    parts.append(
                        (angle * system.whole(shapes[key].teeth, "t") / (2 * math.pi), way)
                    )
                (a, go_a), (b, go_b) = parts
                same = 1.0 if go_a @ go_b > 0 else -1.0
                # Tooth of one against gap of the other: half a pitch apart.
                assert abs((a - same * b) % 1.0 - 0.5) < 0.02, (mid, joint.id, k)


def test_solid_gears_are_drawn_by_every_renderer(catalog):
    doc = build_variant(catalog["gear.bevel_pair"], "default", {}, True).motion
    item = next(i for i in doc["space"]["items"] if i["kind"] == "solid")
    faces = solid.facets(doc["space"], item, 0)
    assert len(faces) > 100
    still, moving = svg.plate_svg(doc), svg.plate_svg(doc, animated=True)
    assert still.count('class="f ') == len(faces)
    assert moving.count('attributeName="display"') == doc["frames"]
    assert 'dur="16s"' in moving  # gears start at a quarter of normal speed
    assert png.thumbnail(doc)[:8] == b"\x89PNG\r\n\x1a\n"
    assert gltf.glb(doc)[:4] == b"glTF"


def test_browser_and_python_agree_on_constants():
    text = (REPO_ROOT / "web/src/scripts/plate.js").read_text(encoding="utf-8")
    assert "const LIGHT = [" + ", ".join(f"{v:g}" for v in solid.LIGHT) + "]" in text
    assert "(4 * CYCLE_SECONDS) / turns" in text
    for family, speed in tokens.FAMILY_SPEED.items():
        assert f"{family}: {speed}" in text
