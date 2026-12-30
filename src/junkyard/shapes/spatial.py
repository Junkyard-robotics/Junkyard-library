"""From a solved spatial mechanism to the motion document.

A spatial mechanism is drawn as a parallel projection: every bar, plate and
disc is projected onto the plate on every frame, and the document lists the
projected outlines with the order to draw them in, farthest first. The same
document carries the poses in space for the glTF model.

``space.items``   what the plate draws, in plate millimetres: lines (bars,
                  rods, tubes; one point is a ball), rings (plates) and discs
                  (per frame the centre and two radii at right angles, as six
                  numbers; spokes are counted from the first radius). A solid item
                  holds all bevel gears, each once as vertices and faces in its
                  body's frame: the renderers project it with the body's pose.
``space.order``   the distinct drawing orders; ``space.order_at`` names the
                  one in force on each frame.
``space.bodies``  each body's shapes in its own frame, with its position and
                  rotation (a quaternion) on every frame.
``space.links``   rods, cables and tubes as points in space on every frame.
"""

from __future__ import annotations

import math

import numpy as np

from junkyard.kin.simulate import SimResult
from junkyard.kin.spatial import GROUND_INDEX, SpatialSystem
from junkyard.kin.system import CompileError
from junkyard.shapes import bevel as bevels

MOTION_SCHEMA = "junkyard.motion/1"
DISC_POINTS = 28
#: Roles a solid gear can have: the plate has shaded colours for these.
SOLID_ROLES = ("input", "output", "moving")


def _r(value: float, digits: int = 3) -> float:
    out = round(float(value), digits)
    return 0.0 if out == 0 else out


def _pts(points: np.ndarray, digits: int = 3) -> list[list[float]]:
    return [[_r(v, digits) for v in p] for p in points]


def camera(system: SpatialSystem) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """(right, up, towards the viewer) unit vectors of the plate, and the angles."""
    view = system.description.view
    az = math.radians(view.azimuth_deg if view else -60.0)
    el = math.radians(view.elevation_deg if view else 25.0)
    toward = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    right = np.array([-math.sin(az), math.cos(az), 0.0])
    up = np.cross(toward, right)
    angles = {"azimuth_deg": _r(math.degrees(az)), "elevation_deg": _r(math.degrees(el))}
    return right, up, toward, angles


def _roles(system: SpatialSystem) -> dict[str, str]:
    desc = system.description
    driven = set()
    for driver in desc.drivers:
        joint = next((j for j in desc.joints if j.id == driver.joint), None)
        if joint is not None:
            a, b = joint.between
            driven.add(b if b != "ground" else a)
    primary = next(
        (o.body for o in desc.outputs if o.primary), desc.outputs[0].body if desc.outputs else None
    )
    out = {}
    for body in desc.bodies:
        out[body.id] = body.role or (
            "fixed"
            if body.fixed
            else "input"
            if body.id in driven
            else "output"
            if body.id == primary
            else "moving"
        )
    return out


def _circle(centre: np.ndarray, axis: np.ndarray, radius: float) -> np.ndarray:
    from junkyard.kin.spatial import perpendiculars

    e1, e2 = perpendiculars(axis)
    a = np.linspace(0.0, 2 * math.pi, DISC_POINTS, endpoint=False)
    return centre + radius * (np.outer(np.cos(a), e1) + np.outer(np.sin(a), e2))


def _quaternion(r: np.ndarray) -> np.ndarray:
    """(x, y, z, w) of a rotation matrix."""
    t = float(np.trace(r))
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [(r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1.0 + r[i, i] - r[j, j] - r[k, k], 0.0)) * 2
        q = [0.0, 0.0, 0.0, (r[k, j] - r[j, k]) / s]
        q[i], q[j], q[k] = s / 4, (r[j, i] + r[i, j]) / s, (r[k, i] + r[i, k]) / s
    return np.array(q)


def build(result: SimResult, variant: str = "default") -> tuple[dict, dict]:
    """Returns (motion document, boxes) for a spatial mechanism."""
    system: SpatialSystem = result.system
    sol = result.solution
    lay = system.layout
    frames = sol.frames
    desc = system.description
    if desc.plate is not None:
        raise CompileError("a spatial description has no 'plate'; set the 'view' instead")
    right, up, toward, angles = camera(system)
    roles = _roles(system)

    extent = [p for p in system.points.values()]
    unit = 0.02 * max(
        float(np.linalg.norm(np.max(extent, axis=0) - np.min(extent, axis=0))) if extent else 1.0,
        1.0,
    )
    bar_w = 2.2 * unit

    # Each item: kind, role, width, the body it belongs to and, per frame, its points in space.
    items: list[dict] = []
    solids: list[dict] = []
    tooth_phases = bevels.phases(system)
    bodies_out: list[dict] = []

    def carried(body: int, local: np.ndarray) -> list[np.ndarray]:
        """Points carried by a body on every frame (one frame if it never moves)."""
        if body == GROUND_INDEX:
            return [np.asarray(local, float)]
        return [np.array([lay.world(sol.q[k], body, p) for p in local]) for k in range(frames + 1)]

    for body in desc.bodies:
        index = system.index(body.id)
        origin = lay.origins[index]
        role = roles[body.id]
        shapes3d = []
        for shape in body.all_shapes():
            kind = shape.kind
            if kind == "bar":
                a, b = (system.point(n) for n in shape.bar)
                width = system.num(shape.width_mm) if shape.width_mm is not None else bar_w
                items.append({"kind": "line", "role": role, "width": width, "body": body.id,
                              "pts": carried(index, np.array([a, b]))})  # fmt: skip
                shapes3d.append({"bar": _pts(np.array([a, b]) - origin), "w": _r(width)})
            elif kind == "plate":
                pts = np.array([system.point(n) for n in shape.plate])
                normal = np.cross(pts[1] - pts[0], pts[2] - pts[0])
                if float(np.linalg.norm(normal)) < 1e-9:
                    raise CompileError(
                        f"body {body.id!r}: the first three points of a plate are in line"
                    )
                normal /= np.linalg.norm(normal)
                if float(np.abs((pts - pts[0]) @ normal).max()) > 1e-6 * system.scale:
                    raise CompileError(
                        f"body {body.id!r}: the points of a plate are not in one plane"
                    )
                items.append({"kind": "ring", "role": role, "width": 0.0, "body": body.id,
                              "pts": carried(index, pts)})  # fmt: skip
                shapes3d.append({"plate": _pts(pts - origin), "t": _r(0.8 * unit)})
            elif kind in ("disc", "pulley"):
                spec = getattr(shape, kind)
                centre, radius = system.point(spec.center), system.num(spec.radius_mm)
                if spec.axis is None:
                    items.append({"kind": "line", "role": role, "width": 2 * radius, "body": body.id,
                                  "pts": carried(index, np.array([centre]))})  # fmt: skip
                    shapes3d.append({"ball": _pts(np.array([centre - origin]))[0], "r": _r(radius)})
                    continue
                axis = system.point(spec.axis[1]) - system.point(spec.axis[0])
                if float(np.linalg.norm(axis)) < 1e-12:
                    raise CompileError(f"body {body.id!r}: the two points of a disc axis coincide")
                axis = axis / np.linalg.norm(axis)
                from junkyard.kin.spatial import perpendiculars

                e1, e2 = perpendiculars(axis)
                rim = _circle(centre, axis, radius)
                # Centre and the ends of two radii at right angles, carried by the body:
                # they give the outline and, as the disc turns, where its spokes are.
                items.append({"kind": "disc", "role": role, "width": 0.0, "body": body.id,
                              "pts": carried(index, rim), "spokes": spec.spokes,
                              "key": carried(index, np.array([centre, centre + radius * e1, centre + radius * e2]))})  # fmt: skip
                spokes = [
                    _pts(np.array([rim[(n * DISC_POINTS) // spec.spokes] - origin]))[0]
                    for n in range(spec.spokes)
                ]
                shapes3d.append({"disc": _pts(np.array([centre - origin]))[0], "n": _pts(axis[None, :], 5)[0],
                                 "r": _r(radius), "t": _r(0.8 * unit), "spokes": spokes})  # fmt: skip
            elif kind == "bevel":
                b = shape.bevel
                solid = bevels.bevel_gear(
                    system.point(b.center),
                    system.point(b.apex),
                    system.whole(b.teeth, "teeth"),
                    system.num(b.module_mm),
                    system.num(b.face_mm),
                    tooth_phases[(body.id, b.center)],
                    b.mark,
                )
                if role not in SOLID_ROLES:
                    raise CompileError(
                        f"body {body.id!r}: a bevel gear cannot have the role {role!r}"
                    )
                mesh = {
                    "body": len(bodies_out),
                    "role": role,
                    "v": _pts(solid.verts - origin),
                    "f": solid.faces,
                    "caps": solid.caps,
                    "marks": [list(pair) for pair in solid.marks.items()],
                }
                solids.append({"mesh": mesh, "pts": carried(index, solid.verts)})
            else:
                raise CompileError(
                    f"body {body.id!r}: a spatial body is drawn with bar, plate, disc and bevel shapes, not {kind!r}"
                )
        if index == GROUND_INDEX:
            pos, quat = [[0.0, 0.0, 0.0]], [[0.0, 0.0, 0.0, 1.0]]
        else:
            pos, quat, last = [], [], None
            for k in range(frames + 1):
                q = _quaternion(lay.R(sol.q[k], index))
                if last is not None and float(q @ last) < 0:
                    q = -q
                last = q
                pos.append([_r(v) for v in origin + lay.t(sol.q[k], index)])
                quat.append([_r(v, 6) for v in q])
        rest = [_r(v) for v in origin] if index else [0.0, 0.0, 0.0]
        bodies_out.append(
            {"id": body.id, "role": role, "origin": rest, "shapes": shapes3d, "p": pos, "q": quat}
        )

    links_out = []
    for rod in system.rods:
        cable = rod.style == "cable"
        width = rod.width if rod.width is not None else (0.5 if cable else 1.3) * unit
        pts = [
            np.array([lay.world(sol.q[k], rod.a, rod.pa), lay.world(sol.q[k], rod.b, rod.pb)])
            for k in range(frames + 1)
        ]
        role = "flexible" if cable else "moving"
        items.append({"kind": "line", "role": role, "width": width, "body": None, "pts": pts})
        links_out.append({"role": role, "width": _r(width), "frames": [_pts(p) for p in pts]})
    for arc in system.arcs:
        width = arc.width if arc.width is not None else 1.3 * unit
        pts = [arc.curve(lay, sol.q[k]) for k in range(frames + 1)]
        items.append({"kind": "line", "role": "flexible", "width": width, "body": None, "pts": pts})
        links_out.append({"role": "flexible", "width": _r(width), "frames": [_pts(p) for p in pts]})

    if solids:
        # Meshing gears reach into each other, so they are one item; its faces are
        # put in order when they are drawn.
        pts = [
            np.vstack([s["pts"][min(k, len(s["pts"]) - 1)] for s in solids])
            for k in range(frames + 1)
        ]
        items.append(
            {"kind": "solid", "role": "moving", "width": 0.0, "body": None, "pts": pts,
             "meshes": [s["mesh"] for s in solids]}
        )  # fmt: skip

    def flat(points: np.ndarray) -> np.ndarray:
        return np.column_stack([points @ right, points @ up])

    lo = np.array([math.inf, math.inf])
    hi = -lo
    ref_lo, ref_hi = lo.copy(), hi.copy()
    items_out = []
    for item in items:
        half = item["width"] / 2
        per_frame = [flat(p) for p in item["pts"]]
        for k, p in enumerate(per_frame):
            if k % 2 and k:
                continue
            lo, hi = np.minimum(lo, p.min(axis=0) - half), np.maximum(hi, p.max(axis=0) + half)
            if k == 0:
                ref_lo = np.minimum(ref_lo, p.min(axis=0) - half)
                ref_hi = np.maximum(ref_hi, p.max(axis=0) + half)
        if item["kind"] == "solid":
            items_out.append({"kind": "solid", "meshes": item["meshes"]})
            continue
        entry = {"kind": item["kind"], "role": item["role"], "frames": [_pts(p) for p in per_frame]}
        if item["kind"] == "disc":
            # Per frame: centre, then the two radii as vectors from it.
            entry["frames"] = []
            for key in item["key"]:
                c, a, b = flat(key)
                entry["frames"].append([_r(v) for v in (*c, *(a - c), *(b - c))])
            entry["spokes"] = item["spokes"]
        elif item["kind"] == "line":
            entry["width"] = _r(item["width"], 4)
        if item["body"]:
            entry["body"] = item["body"]
        items_out.append(entry)

    order, order_at = _orders(items, flat, toward, frames, system.scale)

    paths = result.extra.get("paths", {})
    traces_out = []
    for name, path in paths.items():
        p = flat(path)
        traces_out.append({"name": name, "body": -1, "points": _pts(p[:frames])})
        lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))

    centre = (lo + hi) / 2
    half = float(max(hi - lo)) / 2 * 1.08 + 1.5 * unit
    view = [centre[0] - half, centre[1] - half, centre[0] + half, centre[1] + half]
    program = system.programs[0]
    document = {
        "schema": MOTION_SCHEMA,
        "id": system.record.id,
        "variant": variant,
        "params": {k: _r(v, 6) for k, v in system.params.items()},
        "frames": frames,
        "cyclic": bool(program.rotate),
        "view": [_r(v) for v in view],
        "unit": _r(unit, 4),
        "input": {
            "name": program.name,
            "unit": program.unit,
            "values": [_r(v, 4) for v in sol.inputs[:frames, 0]],
        },
        "bodies": [],
        "rails": [],
        "connectors": [],
        "traces": traces_out,
        "outputs": [
            {
                "name": name,
                "unit": "deg" if name.endswith("_deg") else "mm",
                "values": [_r(v, 4) for v in values[:frames]],
            }
            for name, values in result.series.items()
        ],
        "space": {
            "camera": angles,
            "items": items_out,
            "order": order,
            "order_at": order_at,
            "bodies": bodies_out,
            "links": links_out,
            "traces": [
                {"name": name, "points": _pts(path[: frames + 1])} for name, path in paths.items()
            ],
        },
    }
    boxes = {
        "reference": np.array([ref_lo[0], ref_lo[1], ref_hi[0], ref_hi[1]]),
        "swept": np.array([lo[0], lo[1], hi[0], hi[1]]),
        "plate": None,
    }
    return document, boxes


def _orders(items: list[dict], flat, toward: np.ndarray, frames: int, scale: float):
    """Drawing order on every frame, farthest first.

    Two items whose pictures overlap are ordered by which is nearer the viewer:
    for a plate or disc, by the side of its plane the other lies on; otherwise
    by the depth of their middles. Among the orders that respect every such
    pair, the one closest to the previous frame's is kept, so the order changes
    only when something really passes in front of something else.
    """
    n = len(items)
    if n == 0:
        return [[]], [0] * frames
    eps = 1e-6 * scale
    orders: list[list[int]] = []
    order_at: list[int] = []
    rank = None
    for k in range(frames):
        pts = [item["pts"][min(k, len(item["pts"]) - 1)] for item in items]
        depth = np.array([float(p.mean(axis=0) @ toward) for p in pts])
        boxes = np.array(
            [
                np.concatenate(
                    [
                        flat(p).min(axis=0) - item["width"] / 2,
                        flat(p).max(axis=0) + item["width"] / 2,
                    ]
                )
                for p, item in zip(pts, items, strict=True)
            ]
        )
        overlap = (
            (boxes[:, None, 0] <= boxes[None, :, 2])
            & (boxes[None, :, 0] <= boxes[:, None, 2])
            & (boxes[:, None, 1] <= boxes[None, :, 3])
            & (boxes[None, :, 1] <= boxes[:, None, 3])
        )
        before = overlap & (depth[:, None] < depth[None, :])
        stacked = np.vstack(pts)
        starts = np.cumsum([0] + [len(p) for p in pts[:-1]])
        decided = np.zeros((n, n), dtype=bool)
        for i, item in enumerate(items):
            if item["kind"] not in ("ring", "disc"):
                continue
            p = pts[i]
            normal = np.cross(p[1] - p[0], p[2] - p[0])
            # A disc's first three rim points are close together: use points spread round it.
            if len(p) >= 6:
                normal = np.cross(p[len(p) // 3] - p[0], p[2 * len(p) // 3] - p[0])
            length = float(np.linalg.norm(normal))
            if length < 1e-12:
                continue
            normal /= length
            facing = float(normal @ toward)
            if abs(facing) < 0.08:
                continue  # seen edge on: its plane says nothing about front and back
            if facing < 0:
                normal = -normal
            side = (stacked - p.mean(axis=0)) @ normal
            low = np.minimum.reduceat(side, starts)
            high = np.maximum.reduceat(side, starts)
            for j in range(n):
                if j == i or not overlap[i, j]:
                    continue
                if low[j] >= -eps:
                    verdict = True  # j is in front of the plate
                elif high[j] <= eps:
                    verdict = False
                else:
                    continue
                if decided[i, j] and before[i, j] != verdict:
                    # Two plates that disagree: fall back on the depth of their middles.
                    before[i, j], before[j, i] = depth[i] < depth[j], depth[j] < depth[i]
                    continue
                before[i, j], before[j, i] = verdict, not verdict
                decided[i, j] = decided[j, i] = True
        priority = depth if rank is None else rank
        indegree = before.sum(axis=0).astype(float)
        remaining = np.ones(n, dtype=bool)
        out: list[int] = []
        for _ in range(n):
            ready = remaining & (indegree < 0.5)
            if ready.any():
                pick = int(np.where(ready, priority, np.inf).argmin())
            else:
                pick = int(np.where(remaining, depth, np.inf).argmin())  # a cycle: farthest first
            out.append(pick)
            remaining[pick] = False
            indegree -= before[pick]
        rank = np.empty(n)
        rank[out] = np.arange(n)
        if out not in orders:
            orders.append(out)
        order_at.append(orders.index(out))
    return orders, order_at
