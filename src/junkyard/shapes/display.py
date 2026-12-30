"""From a solved mechanism to the motion document (``motion.json``).

The motion document is the single thing every renderer reads: the website's
player, the SVG plates, the glTF export and the thumbnails (invariant J2). It
holds, for each body, outlines in the body's own frame and the body's pose on
every frame; plus the flexible connectors, the traced paths and the outputs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from junkyard.kin.constraints import GROUND_INDEX
from junkyard.kin.simulate import SimResult
from junkyard.kin.system import CompileError, System
from junkyard.shapes import profiles as P

MOTION_SCHEMA = "junkyard.motion/1"


@dataclass
class DShape:
    rings: list[
        np.ndarray
    ]  # reference-pose coordinates; first ring is the outline, the rest are holes
    style: str = "solid"  # solid | slot | pin | hub | mark | pivot | rail | thread
    extra: dict = field(default_factory=dict)


@dataclass
class DBody:
    id: str
    index: int
    role: str
    layer: int
    shapes: list[DShape] = field(default_factory=list)


@dataclass
class Display:
    system: System
    unit: float  # the visual module: bar widths and pin sizes are multiples of it
    bodies: list[DBody]
    belts: list[dict] = field(default_factory=list)
    strips: list[dict] = field(default_factory=list)
    grooves: list[dict] = field(default_factory=list)


def _extent(system: System) -> float:
    """Rough size of the drawing, from its points and round shapes."""
    pts = [p for p in system.points.values()]
    for body in system.description.bodies:
        for shape in body.all_shapes():
            if shape.kind == "gear":
                c = system.point(shape.gear.center)
                r = system.num(shape.gear.module_mm) * system.num(shape.gear.teeth) / 2
            elif shape.kind in ("disc", "pulley"):
                spec = getattr(shape, shape.kind)
                c, r = system.point(spec.center), system.num(spec.radius_mm)
            elif shape.kind == "ring":
                c, r = system.point(shape.ring.center), system.num(shape.ring.outer_mm)
            elif shape.kind == "spiral":
                c, r = system.point(shape.spiral.center), system.num(shape.spiral.outer_mm)
            elif shape.kind == "ratchet":
                c, r = system.point(shape.ratchet.center), system.num(shape.ratchet.radius_mm)
            else:
                continue
            pts += [c + np.array([r, r]), c - np.array([r, r])]
    for info in system.cams:
        if info.motion == "oscillating":
            r = float(np.linalg.norm(info.profile, axis=1).max())
        else:
            r = info.base_radius + info.law.max_lift
        pts += [info.centre + np.array([r, r]), info.centre - np.array([r, r])]
    for info in system.genevas:
        r = info.geneva.wheel_radius
        pts += [info.wheel_centre + np.array([r, r]), info.wheel_centre - np.array([r, r])]
    arr = np.array(pts) if pts else np.zeros((1, 2))
    return max(float(np.linalg.norm(arr.max(axis=0) - arr.min(axis=0))), 1.0)


def _gear_phases(system: System) -> dict[tuple[int, int, int], float]:
    """Tooth phase of every meshing gear so that teeth interleave.

    Key: (body, teeth, id of the centre point rounded). Meshes are followed in
    the order they are declared; a gear that closes a loop (a ring round several
    planets) must already agree, or the train cannot be assembled.
    """
    phases: dict[tuple, float] = {}
    rack_offsets: dict[int, float] = {}

    def key(body: int, centre: np.ndarray, teeth: int) -> tuple:
        return (body, teeth, round(float(centre[0]), 6), round(float(centre[1]), 6))

    for mesh in system.meshes:
        ka = key(mesh.a, mesh.centre_a, mesh.teeth_a)
        phases.setdefault(ka, 0.0)
        ta = 2 * math.pi / mesh.teeth_a
        if mesh.kind == "rack":
            p0, p1 = mesh.line
            u = (p1 - p0) / np.linalg.norm(p1 - p0)
            foot = p0 + u * float(u @ (mesh.centre_a - p0))
            d = foot - mesh.centre_a
            ang = math.atan2(d[1], d[0])
            ua = ((ang - phases[ka]) / ta) % 1.0
            sigma = 1.0 if (-d[1] * u[0] + d[0] * u[1]) >= 0 else -1.0
            module = 2 * float(np.linalg.norm(d)) / mesh.teeth_a
            pitch = math.pi * module
            rack_offsets[mesh.b] = float(u @ (foot - p0)) - sigma * ua * pitch + pitch / 2
            continue
        kb = key(mesh.b, mesh.centre_b, mesh.teeth_b)
        tb = 2 * math.pi / mesh.teeth_b
        if mesh.internal:
            d = mesh.centre_a - mesh.centre_b
            ang = math.atan2(d[1], d[0])
            ua = ((ang - phases[ka]) / ta) % 1.0
            wanted = ang - ua * tb
        else:
            d = mesh.centre_b - mesh.centre_a
            ang = math.atan2(d[1], d[0])
            ua = ((ang - phases[ka]) / ta) % 1.0
            wanted = ang + math.pi - tb * (0.5 - ua)
        if kb in phases:
            off = ((wanted - phases[kb]) / tb + 0.5) % 1.0 - 0.5
            if abs(off) > 0.04:
                raise CompileError(
                    f"gears on '{system.body_ids[mesh.a]}' and '{system.body_ids[mesh.b]}' cannot mesh in this "
                    f"arrangement (teeth are {abs(off):.2f} of a pitch out of step); for planets, "
                    "(sun teeth + ring teeth) must be divisible by the number of planets"
                )
        else:
            phases[kb] = wanted
    phases["racks"] = rack_offsets  # type: ignore[index]
    return phases


def build_display(system: System) -> Display:
    desc = system.description
    unit = 0.02 * _extent(system)
    bar_w, pin_r = 2.4 * unit, 0.55 * unit
    phases = _gear_phases(system)
    rack_offsets: dict[int, float] = phases.pop("racks")  # type: ignore[arg-type]

    driver_bodies = set()
    for driver in desc.drivers:
        joint = (
            desc.joints[driver.joint]
            if isinstance(driver.joint, int)
            else next(j for j in desc.joints if j.id == driver.joint)
        )
        driver_bodies.add(joint.between[1] if joint.between[1] != "ground" else joint.between[0])
    primary = next(
        (o.body for o in desc.outputs if o.primary), desc.outputs[0].body if desc.outputs else None
    )

    bodies: list[DBody] = []
    for order, body in enumerate(desc.bodies):
        index = system.index(body.id)
        role = body.role or (
            "fixed"
            if body.fixed
            else "input"
            if body.id in driver_bodies
            else "output"
            if body.id == primary
            else "moving"
        )
        dbody = DBody(body.id, index, role, body.layer if body.layer is not None else order)
        for shape in body.all_shapes():
            dbody.shapes += _shape(system, shape, index, unit, phases, rack_offsets)
        bodies.append(dbody)
    by_index = {b.index: b for b in bodies}

    # Joint furniture: pins on the second body, pivots and rails on the ground.
    for joint in desc.joints:
        a, b = (system.index(x) for x in joint.between)
        if joint.type in ("revolute", "flexure") and not (joint.type == "flexure" and joint.strips):
            at = system.point(joint.at)
            if GROUND_INDEX in (a, b):
                by_index[GROUND_INDEX].shapes.append(
                    DShape([at[None, :]], "pivot", {"r": round(2.2 * pin_r, 4)})
                )
            holder = b if b != GROUND_INDEX else a
            by_index[holder].shapes.append(DShape([P.disc(at, pin_r, 20)], "pin"))
        elif joint.type == "pin_in_slot":
            by_index[b].shapes.append(DShape([P.disc(system.point(joint.at), pin_r, 20)], "pin"))
    for info in system.genevas:
        by_index[info.driver].shapes.append(DShape([P.disc(info.pin, 0.9 * pin_r, 20)], "pin"))
    for info in system.beams:
        if info.pinned and info.tip_body in by_index:
            by_index[info.tip_body].shapes.append(DShape([P.disc(info.end, pin_r, 20)], "pin"))

    display = Display(system, unit, bodies)
    for belt in system.belts:
        display.belts.append(
            {
                "carrier": belt.carrier,
                "driver": belt.a,
                "radius": belt.radius_a,
                "style": belt.style,
                "path": P.belt_path(
                    belt.centre_a, belt.radius_a, belt.centre_b, belt.radius_b, belt.crossed
                ),
                "width": round(0.9 * unit, 4),
            }
        )
    for flex in system.flexures:
        for p, q in flex.strips:
            d = q - p
            display.strips.append(
                {
                    "a": flex.a,
                    "b": flex.b,
                    "p": p,
                    "q": q,
                    "t": d / max(np.linalg.norm(d), 1e-12),
                    "width": round(0.5 * unit, 4),
                }
            )
    for body in desc.bodies:
        for shape in body.all_shapes():
            if shape.kind != "groove":
                continue
            g = shape.groove
            info = next((x for x in system.barrels if x.joint_id == g.joint), None)
            if info is None:
                raise CompileError(f"groove shape names unknown barrel_cam joint {g.joint!r}")
            spin = system.spins[info.spin]
            display.grooves.append(
                {
                    "info": info,
                    "spin": spin,
                    "radius": system.num(g.radius_mm),
                    "width": system.num(g.width_mm),
                    "pin": system.point(g.pin),
                }
            )
    _ = bar_w
    return display


def _shape(
    system: System, shape, body: int, unit: float, phases: dict, rack_offsets: dict
) -> list[DShape]:
    kind = shape.kind
    bar_w = system.num(shape.width_mm) if shape.width_mm is not None else 2.4 * unit
    if kind == "bar":
        return [DShape([P.capsule(system.point(shape.bar[0]), system.point(shape.bar[1]), bar_w)])]
    if kind == "plate":
        return [DShape([P.rounded_hull([system.point(n) for n in shape.plate], bar_w / 2)])]
    if kind == "polygon":
        pts = []
        for item in shape.polygon:
            if isinstance(item, str) and item in system.points:
                pts.append(system.point(item))
            else:
                from junkyard import expr

                pts.append(
                    np.array(
                        expr.point(list(item) if isinstance(item, tuple) else item, system.names)
                    )
                )
        return [DShape([P.ccw(np.array(pts))])]
    if kind == "block":
        length = system.num(shape.length_mm) if shape.length_mm is not None else 5.5 * unit
        width = system.num(shape.width_mm) if shape.width_mm is not None else 3.6 * unit
        return [
            DShape(
                [P.block(system.point(shape.block[0]), system.point(shape.block[1]), length, width)]
            )
        ]
    if kind == "spiral":
        sp = shape.spiral
        c = system.point(sp.center)
        lead, r0, r1 = (system.num(v) for v in (sp.lead_mm, sp.inner_mm, sp.outer_mm))
        w = system.num(sp.width_mm)
        if not (0 < r0 < r1 and lead > 0 and 0 < w < lead):
            raise CompileError("a spiral needs 0 < inner_mm < outer_mm and 0 < width_mm < lead_mm")
        turns = (r1 - r0) / lead
        t = np.linspace(0.0, 2 * math.pi * turns, max(48, int(96 * turns)))
        r = r0 + lead * t / (2 * math.pi)
        ang = sp.hand * t
        mid = np.stack([np.cos(ang), np.sin(ang)], axis=1)
        outer = c + (r + w / 2)[:, None] * mid
        inner = c + (r - w / 2)[:, None] * mid
        return [DShape([P.ccw(np.concatenate([outer, inner[::-1]]))], "slot")]
    if kind == "groove":
        return []  # drawn per frame by motion_document
    if kind == "ring":
        c = system.point(shape.ring.center)
        outer, inner = system.num(shape.ring.outer_mm), system.num(shape.ring.inner_mm)
        if not 0 < inner < outer:
            raise CompileError("a ring needs 0 < inner_mm < outer_mm")
        return [DShape([P.disc(c, outer, 96), P.disc(c, inner, 96)[::-1]])]
    if kind in ("disc", "pulley"):
        spec = getattr(shape, kind)
        c, r = system.point(spec.center), system.num(spec.radius_mm)
        out = [DShape([P.disc(c, r, 64)])]
        hole_r = min(0.16 * r, 1.4 * unit)
        if r > 3 * unit:
            for k in range(3):
                a = math.pi / 2 + k * 2 * math.pi / 3
                out.append(
                    DShape(
                        [P.disc(c + 0.58 * r * np.array([math.cos(a), math.sin(a)]), hole_r, 16)],
                        "mark",
                    )
                )
        else:
            out.append(DShape([P.disc(c + 0.55 * r * np.array([1.0, 0.0]), 0.2 * r, 12)], "mark"))
        return out
    if kind == "gear":
        g = shape.gear
        c = system.point(g.center)
        teeth, module = system.whole(g.teeth, "gear teeth"), system.num(g.module_mm)
        key = (body, teeth, round(float(c[0]), 6), round(float(c[1]), 6))
        phase = phases.get(key, 0.0)
        if g.internal:
            rim = system.num(g.rim_mm) if g.rim_mm is not None else None
            outer, hole = P.internal_gear(c, teeth, module, phase, rim)
            return [DShape([outer, hole], extra=_fine(module))]
        r_root = module * teeth / 2 - 1.25 * module
        mark = c + 0.6 * r_root * np.array([math.cos(phase), math.sin(phase)])
        keep = None
        if g.teeth_from_deg is not None:
            if g.teeth_to_deg is None:
                raise CompileError("a gear with teeth_from_deg also needs teeth_to_deg")
            keep = (
                math.radians(system.num(g.teeth_from_deg)),
                math.radians(system.num(g.teeth_to_deg)),
            )
        return [
            DShape([P.gear(c, teeth, module, phase, keep=keep)], extra=_fine(module)),
            DShape([P.disc(mark, max(0.09 * r_root, 0.35 * unit), 12)], "mark"),
        ]
    if kind == "rack":
        p0, p1 = system.point(shape.rack.line[0]), system.point(shape.rack.line[1])
        return [
            DShape(
                [
                    P.rack(
                        p0,
                        p1,
                        system.num(shape.rack.module_mm),
                        shape.rack.side,
                        rack_offsets.get(body, 0.0),
                    )
                ],
                extra=_fine(system.num(shape.rack.module_mm)),
            )
        ]
    if kind == "slot":
        p0, p1 = system.point(shape.slot.line[0]), system.point(shape.slot.line[1])
        return [DShape([P.capsule(p0, p1, system.num(shape.slot.width_mm))], "slot")]
    if kind == "screw":
        p0, p1 = system.point(shape.screw.line[0]), system.point(shape.screw.line[1])
        d, lead = system.num(shape.screw.diameter_mm), system.num(shape.screw.lead_mm)
        mid = (p0 + p1) / 2
        rect = P.block(mid, p1, float(np.linalg.norm(p1 - p0)), d)
        return [DShape([rect], "thread", {"p0": p0, "p1": p1, "d": d, "lead": lead})]
    if kind == "ratchet":
        r = shape.ratchet
        return [
            DShape(
                [
                    P.ratchet_wheel(
                        system.point(r.center),
                        system.whole(r.teeth, "ratchet teeth"),
                        system.num(r.radius_mm),
                        system.num(r.depth_mm),
                        r.direction,
                    )
                ]
            )
        ]
    if kind == "cam":
        info = next((c for c in system.cams if c.joint_id == shape.cam.joint), None)
        if info is None:
            raise CompileError(f"cam shape names unknown cam_contact joint {shape.cam.joint!r}")
        outline = P.ccw(info.profile + info.centre)
        out = [
            DShape([outline]),
            DShape(
                [
                    P.disc(
                        info.centre + 0.45 * info.base_radius * np.array([1.0, 0.0]),
                        0.1 * info.base_radius,
                        12,
                    )
                ],
                "mark",
            ),
        ]
        return out
    if kind == "geneva":
        info = next((g for g in system.genevas if g.joint_id == shape.geneva.joint), None)
        if info is None:
            raise CompileError(
                f"geneva shape names unknown geneva_slot joint {shape.geneva.joint!r}"
            )
        g = info.geneva
        pin_r = 0.07 * g.crank_radius + 0.2 * unit
        lock_r = min(0.75 * g.crank_radius, g.crank_radius - 2.6 * pin_r)
        line = info.wheel_centre - info.driver_centre
        base = math.atan2(line[1], line[0])
        if shape.geneva.part == "wheel":
            # Canonical wheel has a slot towards the driver when the pin is on the centre line.
            turn = base + math.pi + g.wheel_angle(info.alpha0)[0]
            outline = P.geneva_wheel(
                g.slots, g.crank_radius, g.centre_distance, pin_r, lock_r * 1.03
            )
            return [DShape([_rotated(outline, turn) + info.wheel_centre])]
        turn = base + info.alpha0
        disc_ = (
            _rotated(P.geneva_lock_disc(g.crank_radius, g.centre_distance, g.slots, lock_r), turn)
            + info.driver_centre
        )
        arm = P.capsule(info.driver_centre, info.pin, 2.2 * pin_r)
        return [DShape([P.ccw(disc_)]), DShape([arm])]
    raise CompileError(f"shape kind {kind!r} is not supported yet")


def _fine(module: float) -> dict:
    """Outline width of a toothed part: thin enough that the teeth keep their shape."""
    return {"line": round(0.2 * module, 3)}


def _rotated(points: np.ndarray, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return points @ np.array([[c, s], [-s, c]])


# --- motion document ----------------------------------------------------------


def _belt_loop(loop, sol, lay, frames: int, unit: float, index_of: dict, grow) -> dict:
    """A belt over several pulleys. With every axle on one body the path is drawn
    once in that body; otherwise it is recomputed for each frame, in the plate."""
    from junkyard.kin import belt as beltlib

    rhos = [p.rho for p in loop.pulleys]
    first = loop.pulleys[0]
    ref = [p.centre for p in loop.pulleys]
    gamma_ref = beltlib.departure_angle(ref, rhos)

    def centres(k):
        return [sol.world(k, p.body, p.centre) for p in loop.pulleys]

    def feed(k, base: int) -> float:
        # Belt that has left pulley 0, measured from the reference pose (mm).
        gamma = beltlib.departure_angle(centres(k), rhos)
        turn = gamma - gamma_ref
        turn = (turn + math.pi) % (2 * math.pi) - math.pi
        return first.rho * (lay.theta(sol.q[k], first.body) - lay.theta(sol.q[k], base) - turn)

    entry = {"kind": "belt", "style": loop.style, "width": round(0.9 * unit, 4)}
    if loop.rigid:
        holder = loop.holders[0]
        origin = lay.origins[holder]
        path = beltlib.loop_path(ref, rhos)
        travel = [feed(k, holder) for k in range(frames + 1)]
        entry |= {"body": index_of[holder], "points": _pts(path - origin)}
        grow(path, True)
    else:
        paths = [beltlib.loop_path(centres(k), rhos) for k in range(frames)]
        for k, path in enumerate(paths):
            grow(path, k == 0)
        travel = [feed(k, GROUND_INDEX) for k in range(frames + 1)]
        entry |= {
            "body": index_of[GROUND_INDEX],
            "points": _pts(paths[0]),
            "frames": [_pts(path) for path in paths],
        }
    entry |= {
        "travel": [_r(t) for t in travel[:frames]],
        "net_travel": _r(travel[frames] - travel[0]),
    }
    return entry


def _groove(groove: dict, sol, lay, frames: int, grow) -> dict:
    """The barrel-cam groove on the near half of the drum, frame by frame.

    A point of the groove that is ``phi`` round from the top of the drum (the
    side the follower pin enters, phi growing towards the viewer) sits at drum
    angle ``spin - phi`` and so at the axial place the law gives for it; seen
    from the side it is ``R cos(phi)`` above the axis. At phi = 0 this is the
    follower's own travel.
    """
    spin, info, radius = groove["spin"], groove["info"], groove["radius"]
    axis = spin.end - spin.start
    u = axis / np.linalg.norm(axis)
    n = np.array([-u[1], u[0]])
    phi = np.linspace(0.0, math.pi, 49)
    per_frame = []
    for k in range(frames):
        q = sol.q[k]
        turn = float(q[lay.spin_index(spin.index)])
        start = lay.world(q, spin.carrier, spin.start)
        uu = lay.direction(q, spin.carrier, u)
        nn = lay.direction(q, spin.carrier, n)
        along = float(u @ (groove["pin"] - spin.start)) + np.array(
            [info.law(turn - p)[0] for p in phi]
        )
        pts = start[None, :] + along[:, None] * uu[None, :] + (radius * np.cos(phi))[:, None] * nn
        grow(pts, k == 0)
        per_frame.append(_pts(pts))
    return {"kind": "groove", "width": _r(groove["width"], 4), "frames": per_frame}


def _r(value: float, digits: int = 3) -> float:
    out = round(float(value), digits)
    return 0.0 if out == 0 else out


def _pts(points: np.ndarray, digits: int = 3) -> list[list[float]]:
    return [[_r(x, digits), _r(y, digits)] for x, y in points]


def _transform(
    points: np.ndarray, pose: tuple[float, float, float], origin: np.ndarray
) -> np.ndarray:
    x, y, th = pose
    c, s = math.cos(th), math.sin(th)
    local = points - origin
    return np.stack(
        [x + c * local[:, 0] - s * local[:, 1], y + s * local[:, 0] + c * local[:, 1]], axis=1
    )


def motion_document(
    result: SimResult, display: Display, variant: str = "default"
) -> tuple[dict, dict]:
    """Returns (motion document, boxes) where boxes holds the reference and swept extents."""
    system, sol = result.system, result.solution
    lay = system.layout
    frames = sol.frames
    spin_of = {s.body: s for s in system.spins}
    lo = np.array([math.inf, math.inf])
    hi = -lo
    ref_lo, ref_hi = lo.copy(), hi.copy()

    def grow(points: np.ndarray, reference: bool = False) -> None:
        nonlocal lo, hi, ref_lo, ref_hi
        if len(points) == 0:
            return
        lo, hi = np.minimum(lo, points.min(axis=0)), np.maximum(hi, points.max(axis=0))
        if reference:
            ref_lo, ref_hi = (
                np.minimum(ref_lo, points.min(axis=0)),
                np.maximum(ref_hi, points.max(axis=0)),
            )

    bodies_out = []
    index_of: dict[int, int] = {}
    rails: list[dict] = []
    for dbody in sorted(display.bodies, key=lambda b: (b.layer, b.index)):
        origin = lay.origins[dbody.index]
        poses = [sol.pose(k, dbody.index) for k in range(frames)]
        shapes_out = []
        for shape in dbody.shapes:
            if shape.style == "pivot":
                at = shape.rings[0][0]
                shapes_out.append(
                    {
                        "style": "pivot",
                        "at": [_r(at[0] - origin[0]), _r(at[1] - origin[1])],
                        "r": shape.extra["r"],
                    }
                )
                pad = np.array([2.2 * shape.extra["r"], 2.6 * shape.extra["r"]])
                grow(np.array([at - pad, at + pad]), True)
                continue
            entry = {"style": shape.style, "rings": [_pts(ring - origin) for ring in shape.rings]}
            if "line" in shape.extra:
                entry["line"] = shape.extra["line"]
            if shape.style == "thread":
                e = shape.extra
                entry |= {
                    "p0": _pts((e["p0"] - origin)[None, :])[0],
                    "p1": _pts((e["p1"] - origin)[None, :])[0],
                    "d": _r(e["d"]),
                    "lead": _r(e["lead"]),
                }
            shapes_out.append(entry)
            outline = shape.rings[0]
            grow(outline, True)
            if dbody.index != GROUND_INDEX:
                for k in range(0, frames, 2):
                    grow(_transform(outline, poses[k], origin))
        body_out = {
            "id": dbody.id,
            "role": dbody.role,
            "shapes": shapes_out,
            "x": [_r(p[0]) for p in poses],
            "y": [_r(p[1]) for p in poses],
            "a": [_r(math.degrees(p[2]), 4) for p in poses],
        }
        if dbody.index == GROUND_INDEX or all(
            abs(a - body_out["a"][0]) < 1e-9
            and abs(x - body_out["x"][0]) < 1e-9
            and abs(y - body_out["y"][0]) < 1e-9
            for a, x, y in zip(body_out["a"], body_out["x"], body_out["y"], strict=True)
        ):
            body_out["x"], body_out["y"], body_out["a"] = (
                body_out["x"][:1],
                body_out["y"][:1],
                body_out["a"][:1],
            )
        if dbody.index != GROUND_INDEX:
            net = math.degrees(sol.pose(frames, dbody.index)[2] - sol.pose(0, dbody.index)[2])
            if abs(net) > 1e-6:
                body_out["net_a"] = _r(net, 4)
        if dbody.index in spin_of:
            k_spin = spin_of[dbody.index].index
            body_out["spin"] = [_r(math.degrees(sol.spin(k, k_spin)), 3) for k in range(frames)]
            net = math.degrees(sol.spin(frames, k_spin) - sol.spin(0, k_spin))
            if abs(net) > 1e-6:
                body_out["net_spin"] = _r(net, 4)
        index_of[dbody.index] = len(bodies_out)
        bodies_out.append(body_out)

    # Rails: where a body slides on the ground, draw the guide under its travel.
    for joint in system.description.joints:
        if joint.type != "prismatic":
            continue
        a, b = (system.index(x) for x in joint.between)
        if GROUND_INDEX not in (a, b):
            continue
        slider = b if a == GROUND_INDEX else a
        at = system.point(joint.at)
        path = np.array([sol.world(k, slider, at) for k in range(frames)])
        u = system.point(joint.axis[1]) - system.point(joint.axis[0])
        u = u / np.linalg.norm(u)
        s = (path - at) @ u
        pad = 4.0 * display.unit
        p0, p1 = at + (s.min() - pad) * u, at + (s.max() + pad) * u
        rails.append({"from": _pts(p0[None, :])[0], "to": _pts(p1[None, :])[0]})
        grow(np.array([p0, p1]), True)

    connectors = []
    for belt in display.belts:
        carrier = belt["carrier"]
        origin = lay.origins[carrier]
        travel = [
            _r(
                belt["radius"]
                * (lay.theta(sol.q[k], belt["driver"]) - lay.theta(sol.q[k], carrier))
            )
            for k in range(frames)
        ]
        connectors.append(
            {
                "kind": "belt",
                "style": belt["style"],
                "body": index_of[carrier],
                "points": _pts(belt["path"] - origin),
                "width": belt["width"],
                "travel": travel,
                "net_travel": _r(
                    belt["radius"]
                    * (
                        (
                            lay.theta(sol.q[frames], belt["driver"])
                            - lay.theta(sol.q[frames], carrier)
                        )
                        - (lay.theta(sol.q[0], belt["driver"]) - lay.theta(sol.q[0], carrier))
                    )
                ),
            }
        )
        grow(belt["path"], True)
    for loop in system.belt_loops:
        connectors.append(_belt_loop(loop, sol, lay, frames, display.unit, index_of, grow))
    for strip in display.strips:
        per_frame = []
        for k in range(frames):
            q = sol.q[k]
            curve = P.hermite(
                lay.world(q, strip["a"], strip["p"]),
                lay.direction(q, strip["a"], strip["t"]),
                lay.world(q, strip["b"], strip["q"]),
                lay.direction(q, strip["b"], strip["t"]),
            )
            grow(curve, k == 0)
            per_frame.append(_pts(curve))
        connectors.append({"kind": "strip", "width": strip["width"], "frames": per_frame})

    for groove in display.grooves:
        connectors.append(_groove(groove, sol, lay, frames, grow))

    for info in system.beams:
        # The computed shape: clamp, every hinge, tip.
        per_frame = []
        for k in range(frames):
            q = sol.q[k]
            curve = np.array(
                [lay.world(q, info.chain[0], info.start)]
                + [lay.world(q, info.chain[i], h) for i, h in enumerate(info.hinges)]
                + [lay.world(q, info.chain[-1], info.end)]
            )
            grow(curve, k == 0)
            per_frame.append(_pts(curve))
        width = max(info.props.thickness, 0.35 * display.unit)
        connectors.append({"kind": "strip", "width": _r(width, 4), "frames": per_frame})

    for joint in system.description.joints:
        # A tendon's cord, through the points it is routed by (drawing only).
        if joint.type != "tendon" or not joint.route:
            continue
        # Drawn as a cable whose closed path runs out along the route and back.
        route = [(system.index(b), system.point(p)) for b, p in joint.route]
        per_frame = []
        for k in range(frames):
            curve = np.array([lay.world(sol.q[k], b, p) for b, p in route])
            grow(curve, k == 0)
            per_frame.append(_pts(np.concatenate([curve, curve[-2:0:-1]])))
        connectors.append(
            {
                "kind": "belt",
                "style": "cable",
                "width": _r(0.6 * display.unit, 4),
                "body": index_of[GROUND_INDEX],
                "points": per_frame[0],
                "frames": per_frame,
                "travel": [0.0] * frames,
                "net_travel": 0.0,
            }
        )

    traces_out = []
    for (name, body, p), path in zip(system.traces, result.traces.values(), strict=True):
        origin = lay.origins[body]
        traces_out.append(
            {
                "name": name,
                "body": index_of[body],
                "at": _pts((p - origin)[None, :])[0],
                "points": _pts(path[:frames]),
            }
        )
        grow(path)

    plate = system.description.plate
    if plate is not None:
        from junkyard import expr

        centre = np.array(
            expr.point(
                list(plate.center) if isinstance(plate.center, tuple) else plate.center,
                system.names,
            )
        )
        half = system.num(plate.size_mm) / 2
        view = [centre[0] - half, centre[1] - half, centre[0] + half, centre[1] + half]
        plate_box = np.array(view)
    else:
        centre = (lo + hi) / 2
        half = float(max(hi - lo)) / 2 * 1.08 + 1.5 * display.unit
        view = [centre[0] - half, centre[1] - half, centre[0] + half, centre[1] + half]
        plate_box = None

    program = system.programs[0]
    document = {
        "schema": MOTION_SCHEMA,
        "id": system.record.id,
        "variant": variant,
        "params": {k: _r(v, 6) for k, v in system.params.items()},
        "frames": frames,
        "cyclic": bool(program.rotate),
        "view": [_r(v) for v in view],
        "unit": _r(display.unit, 4),
        "input": {
            "name": program.name,
            "unit": program.unit,
            "values": [_r(v, 4) for v in sol.inputs[:frames, 0]],
        },
        "bodies": bodies_out,
        "rails": rails,
        "connectors": connectors,
        "traces": traces_out,
        "outputs": [
            {
                "name": name,
                "unit": "deg" if name.endswith("_deg") else "mm",
                "values": [_r(v, 4) for v in values[:frames]],
            }
            for name, values in result.series.items()
        ],
    }
    boxes = {
        "reference": np.array([ref_lo[0], ref_lo[1], ref_hi[0], ref_hi[1]]),
        "swept": np.array([lo[0], lo[1], hi[0], hi[1]]),
        "plate": plate_box,
    }
    return document, boxes
