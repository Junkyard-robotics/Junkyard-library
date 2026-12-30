"""Straight bevel gears as solids with real teeth.

The teeth are laid out on the back cone (Tredgold's approximation): seen square
to the cone, a bevel gear of ``z`` teeth and pitch angle ``d`` looks like a spur
gear of ``z / cos(d)`` teeth. Every tooth narrows towards the apex, where the
pitch cones of two meshing gears meet, so the inner end is the outer end scaled
about that point.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from junkyard.kin.spatial import perpendiculars
from junkyard.kin.system import CompileError
from junkyard.shapes.profiles import BACKLASH, PRESSURE_ANGLE, _involute

#: Heights of the points of a flank over the pitch cone, in modules (root to tip).
HEIGHTS = (-1.25, -0.55, 0.2, 1.0)
MARK_POINTS = 12


@dataclass
class Solid:
    """Vertices in space and flat faces, each listed counter-clockwise from outside.

    ``caps`` are the two large end faces, which are ordered by their plane when
    drawn; ``marks`` maps a cap to a small disc on it that shows the turning.
    """

    verts: np.ndarray
    faces: list[list[int]]
    caps: list[int]
    marks: dict[int, int] = field(default_factory=dict)


def axes(centre: np.ndarray, apex: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Unit axis from the apex to the gear, and two directions square to it (right-handed)."""
    u = centre - apex
    length = float(np.linalg.norm(u))
    if length < 1e-9:
        raise CompileError("a bevel gear's centre and apex coincide")
    u = u / length
    e1, _ = perpendiculars(u)
    return u, e1, np.cross(u, e1)


def _half_widths(teeth: int, module: float, cos_cone: float) -> list[float]:
    """Half the tooth thickness (mm) at each height, from the equivalent spur gear."""
    r = module * teeth / cos_cone / 2
    rb = r * math.cos(PRESSURE_ANGLE)
    at_pitch = (math.pi * module / 2) * (1.0 - BACKLASH) / (2 * r)
    out = []
    for h in HEIGHTS:
        radius = r + h * module
        angle = at_pitch + _involute(PRESSURE_ANGLE)
        if radius > rb:
            angle -= _involute(math.acos(rb / radius))
        out.append(max(radius * angle, 0.04 * module))
    return out


def bevel_gear(
    centre: np.ndarray,
    apex: np.ndarray,
    teeth: int,
    module: float,
    face: float,
    phase: float = 0.0,
    mark: bool = False,
) -> Solid:
    """``centre`` is the middle of the pitch circle at the large end of the teeth.
    A tooth is centred at angle ``phase``, counted from ``axes()[1]``."""
    u, e1, e2 = axes(centre, apex)
    height = float(np.linalg.norm(centre - apex))
    r = module * teeth / 2
    cone = math.hypot(r, height)
    if not 0 < face < cone:
        raise CompileError("a bevel gear's face width must be less than its cone distance")
    cos_cone, sin_cone = height / cone, r / cone
    inner = (cone - face) / cone
    widths = _half_widths(teeth, module, cos_cone)
    rows = len(HEIGHTS)

    ring = []  # the outer end of every tooth: up one flank, down the other
    for k in range(teeth):
        middle = phase + 2 * math.pi * k / teeth
        for side, order in ((-1, range(rows)), (1, range(rows - 1, -1, -1))):
            for j in order:
                h = HEIGHTS[j] * module
                rho = r + h * cos_cone
                a = middle + side * min(widths[j] / rho, 0.98 * math.pi / teeth)
                radial = math.cos(a) * e1 + math.sin(a) * e2
                ring.append((height - h * sin_cone) * u + rho * radial)
    outer = np.array(ring)
    verts = [apex + outer, apex + inner * outer]
    n, per = len(outer), 2 * rows

    faces: list[list[int]] = []
    for k in range(teeth):
        b = k * per
        left, right = list(range(b, b + rows)), list(range(b + rows, b + per))
        faces.append(left[::-1] + [i + n for i in left])  # flank
        faces.append([left[-1], left[-1] + n, right[0] + n, right[0]])  # top land
        faces.append(right[::-1] + [i + n for i in right])  # flank
        after = ((k + 1) % teeth) * per
        faces.append([right[-1], right[-1] + n, after + n, after])  # root land
        faces.append(left + right)  # outer end
        faces.append([i + n for i in (left + right)[::-1]])  # inner end
    roots = [i for k in range(teeth) for i in (k * per, k * per + per - 1)]
    caps = [len(faces), len(faces) + 1]
    faces.append(roots)
    faces.append([i + n for i in roots[::-1]])
    marks = {}
    if mark:
        root = r - 1.25 * module * cos_cone
        size = max(0.1 * root, 0.6 * module)
        for cap, scale, lift in ((caps[0], 1.0, 1.0), (caps[1], inner, -1.0)):
            axial = (height + 1.25 * module * sin_cone) * scale + lift * 0.02 * module
            start = sum(len(v) for v in verts)
            spin = 2 * math.pi * np.arange(MARK_POINTS) / MARK_POINTS * lift
            hub = 0.62 * root * scale
            verts.append(
                apex
                + axial * u
                + np.outer(hub * math.cos(phase) + size * scale * np.cos(spin), e1)
                + np.outer(hub * math.sin(phase) + size * scale * np.sin(spin), e2)
            )
            marks[cap] = len(faces)
            faces.append(list(range(start, start + MARK_POINTS)))
    return Solid(np.vstack(verts), faces, caps, marks)


def phases(system) -> dict[tuple[str, str], float]:
    """Where the teeth of every bevel gear stand in the reference pose, so that the
    tooth of one gear faces the gap of the next. Keyed by body and centre point."""
    shapes = {
        (body.id, shape.bevel.center): shape.bevel
        for body in system.description.bodies
        for shape in body.all_shapes()
        if shape.kind == "bevel"
    }
    out: dict[tuple[str, str], float] = {}

    def look(key, pitch):
        """Angle of the pitch point round the gear, and which way the rim moves there."""
        centre = system.point(shapes[key].center)
        u, e1, e2 = axes(centre, system.point(shapes[key].apex))
        arm = pitch - centre
        return math.atan2(float(arm @ e2), float(arm @ e1)), np.cross(u, arm)

    for joint in system.description.joints:
        if joint.type != "gear_mesh":
            continue
        ka, kb = ((b, c) for b, c in zip(joint.between, joint.at, strict=True))
        if ka not in shapes or kb not in shapes:
            continue
        if ka not in out and kb in out:
            ka, kb = kb, ka
        pitch = system.point(joint.pitch)
        (at_a, go_a), (at_b, go_b) = look(ka, pitch), look(kb, pitch)
        ta, tb = (2 * math.pi / system.whole(shapes[k].teeth, "teeth") for k in (ka, kb))
        out.setdefault(ka, at_a)
        past = ((at_a - out[ka]) / ta) % 1.0  # how far the pitch point is past a tooth of a
        same = 1.0 if float(go_a @ go_b) > 0 else -1.0
        wanted = at_b - same * past * tb + tb / 2
        if kb in out:
            off = ((wanted - out[kb]) / tb + 0.5) % 1.0 - 0.5
            if abs(off) > 0.04:
                raise CompileError(
                    f"bevel gears on '{ka[0]}' and '{kb[0]}' cannot mesh in this arrangement "
                    f"(teeth are {abs(off):.2f} of a pitch out of step)"
                )
        else:
            out[kb] = wanted
    for key in shapes:
        out.setdefault(key, 0.0)
    return out
