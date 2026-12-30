"""3D export: a binary glTF 2.0 file (``.glb``) with the motion as an animation.

Each body's outlines are extruded into a thin solid, stacked by drawing layer.
The animation moves the bodies with the poses of the motion document, so the
3D view and the plate always show the same computed motion (invariant J2).
Written by hand (no 3D library): a glTF file is a JSON header plus one binary
buffer of numbers.
"""

from __future__ import annotations

import itertools
import json
import math
import struct

import numpy as np

from junkyard.render import tokens
from junkyard.render.mesh import extrude

MM = 0.001  # glTF is in metres


def _rgb(hex_colour: str) -> list[float]:
    h = hex_colour.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return [round(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4, 5) for c in srgb] + [
        1.0
    ]


class _Writer:
    def __init__(self) -> None:
        self.blob = bytearray()
        self.views: list[dict] = []
        self.accessors: list[dict] = []

    def add(
        self, array: np.ndarray, kind: str, target: int | None = None, bounds: bool = False
    ) -> int:
        data = np.ascontiguousarray(array)
        while len(self.blob) % 4:
            self.blob.append(0)
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        self.blob += data.tobytes()
        self.views.append(view)
        component = {np.dtype("float32"): 5126, np.dtype("uint32"): 5125}[data.dtype]
        accessor = {
            "bufferView": len(self.views) - 1,
            "componentType": component,
            "count": int(data.shape[0]),
            "type": kind,
        }
        if bounds:
            accessor["min"] = [float(v) for v in np.atleast_1d(data.min(axis=0))]
            accessor["max"] = [float(v) for v in np.atleast_1d(data.max(axis=0))]
        self.accessors.append(accessor)
        return len(self.accessors) - 1


MATERIALS = ["input", "output", "moving", "fixed", "flexible", "pin", "trace"]


def glb(doc: dict, seconds: float | None = None) -> bytes:
    """Binary glTF for a motion document."""
    if seconds is None:
        seconds = tokens.cycle_seconds(doc)
    w = _Writer()
    unit = doc["unit"]
    thick = 2.2 * unit
    frames = doc["frames"]
    palette = tokens.LIGHT
    materials = [
        {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": _rgb(
                    palette.get(name, palette["bg"] if name == "pin" else palette["moving"])
                ),
                "metallicFactor": 0.0,
                "roughnessFactor": 0.75,
            },
        }
        for name in MATERIALS
    ]
    nodes: list[dict] = []
    meshes: list[dict] = []
    channels: list[dict] = []
    samplers: list[dict] = []
    times = w.add(
        (np.arange(frames + 1) * seconds / frames).astype(np.float32), "SCALAR", bounds=True
    )

    def add_mesh(name: str, parts: dict[str, list[tuple[np.ndarray, np.ndarray]]]) -> int | None:
        primitives = []
        for material in MATERIALS:
            if material not in parts:
                continue
            verts, faces, offset = [], [], 0
            for v, f in parts[material]:
                verts.append(v)
                faces.append(f + offset)
                offset += len(v)
            # Split vertices per triangle so viewers shade each face flat.
            v = np.vstack(verts)[np.vstack(faces).reshape(-1)] * MM
            tri = v.reshape(-1, 3, 3)
            normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            length = np.linalg.norm(normal, axis=1, keepdims=True)
            normal = np.repeat(normal / np.maximum(length, 1e-20), 3, axis=0)
            primitives.append(
                {
                    "attributes": {
                        "POSITION": w.add(v.astype(np.float32), "VEC3", 34962, bounds=True),
                        "NORMAL": w.add(normal.astype(np.float32), "VEC3", 34962),
                    },
                    "material": MATERIALS.index(material),
                }
            )
        if not primitives:
            return None
        meshes.append({"name": name, "primitives": primitives})
        return len(meshes) - 1

    def animate(node: int, xs, ys, angles, net: float) -> None:
        if len(xs) == 1:
            return
        t = np.column_stack([[*list(xs), xs[0]], [*list(ys), ys[0]], np.zeros(frames + 1)]) * MM
        a = np.radians(np.array([*list(angles), angles[0] + net]))
        r = np.column_stack(
            [np.zeros(frames + 1), np.zeros(frames + 1), np.sin(a / 2), np.cos(a / 2)]
        )
        for path, data, kind in (("translation", t, "VEC3"), ("rotation", r, "VEC4")):
            samplers.append(
                {
                    "input": times,
                    "output": w.add(data.astype(np.float32), kind),
                    "interpolation": "LINEAR",
                }
            )
            channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": path}})

    roots = None
    if "space" in doc:
        _space(doc, nodes, add_mesh, samplers, channels, times, w)
        # The mechanism is drawn with z up; glTF has y up.
        half = math.sqrt(0.5)
        nodes.append(
            {
                "name": "z_up",
                "children": list(range(len(nodes))),
                "rotation": [-half, 0.0, 0.0, half],
            }
        )
        roots = [len(nodes) - 1]

    for layer, body in enumerate(doc["bodies"]):
        z0 = layer * thick * 1.15
        parts: dict[str, list] = {}
        for shape in body["shapes"]:
            style = shape["style"]
            if style == "pivot":
                x, y = shape["at"]
                r = shape["r"]
                tri = np.array(
                    [[x, y + 0.3 * r], [x - 1.5 * r, y - 2.3 * r], [x + 1.5 * r, y - 2.3 * r]]
                )
                parts.setdefault("fixed", []).append(extrude([tri], z0 - thick, z0))
                continue
            rings = [np.array(r) for r in shape["rings"]]
            if style in ("solid", "thread"):
                parts.setdefault(body["role"], []).append(extrude(rings, z0, z0 + thick))
            elif style == "pin":
                parts.setdefault("pin", []).append(
                    extrude(rings, z0 - 0.15 * thick, z0 + 1.2 * thick)
                )
            elif style in ("mark", "slot"):
                parts.setdefault("pin", []).append(extrude(rings, z0 + thick, z0 + 1.06 * thick))
        mesh = add_mesh(body["id"], parts)
        angle0 = math.radians(body["a"][0])
        node = {
            "name": body["id"],
            "translation": [body["x"][0] * MM, body["y"][0] * MM, 0.0],
            "rotation": [0.0, 0.0, math.sin(angle0 / 2), math.cos(angle0 / 2)],
        }
        if mesh is not None:
            node["mesh"] = mesh
        nodes.append(node)
        animate(len(nodes) - 1, body["x"], body["y"], body["a"], body.get("net_a", 0.0))

    top = len(doc["bodies"]) * thick * 1.15

    def _links(name: str, curves: np.ndarray, width: float, unit: float, z0: float, z1: float):
        """Short rigid links that follow a computed curve, one per segment; ``curves``
        is (frames, points, 2)."""
        for s in range(curves.shape[1] - 1):
            a, b = curves[:, s], curves[:, s + 1]
            length = float(np.linalg.norm(b[0] - a[0]))
            half_w = max(width, 0.4 * unit) / 2
            box = np.array(
                [
                    [-0.02 * length, -half_w],
                    [1.02 * length, -half_w],
                    [1.02 * length, half_w],
                    [-0.02 * length, half_w],
                ]
            )
            mesh = add_mesh(f"{name}_{s}", {"flexible": [extrude([box], z0, z1)]})
            ang = np.degrees(np.unwrap(np.arctan2(b[:, 1] - a[:, 1], b[:, 0] - a[:, 0])))
            nodes.append({"name": f"{name}_{s}", "mesh": mesh, "translation": [a[0, 0] * MM, a[0, 1] * MM, 0.0],
                          "rotation": [0.0, 0.0, math.sin(math.radians(ang[0]) / 2), math.cos(math.radians(ang[0]) / 2)]})  # fmt: skip
            animate(len(nodes) - 1, a[:, 0], a[:, 1], ang, 0.0)

    for n, connector in enumerate(doc.get("connectors", [])):
        if connector["kind"] == "belt" and "frames" in connector:
            # Pulleys on moving bodies: a closed chain of short links on the computed path.
            curves = np.array(connector["frames"])
            curves = np.concatenate([curves, curves[:, :1]], axis=1)
            _links(f"belt_{n}", curves, connector["width"], unit, 0.2 * thick, 0.9 * thick)
        elif connector["kind"] == "belt":
            pts = np.array(connector["points"])
            band = _ribbon(pts, connector["width"], closed=True)
            mesh = add_mesh(
                f"belt_{n}", {"flexible": [extrude([band[0], band[1]], 0.2 * thick, 0.9 * thick)]}
            )
            carrier = doc["bodies"][connector["body"]]
            angle0 = math.radians(carrier["a"][0])
            nodes.append(
                {
                    "name": f"belt_{n}",
                    "mesh": mesh,
                    "translation": [carrier["x"][0] * MM, carrier["y"][0] * MM, 0.0],
                    "rotation": [0.0, 0.0, math.sin(angle0 / 2), math.cos(angle0 / 2)],
                }
            )
            animate(
                len(nodes) - 1, carrier["x"], carrier["y"], carrier["a"], carrier.get("net_a", 0.0)
            )
        elif connector["kind"] == "strip":
            # A flexible strip as a chain of short rigid links that follow the computed curve.
            _links(f"strip_{n}", np.array(connector["frames"]), connector["width"], unit, 0.0, top)
    for n, trace in enumerate(doc.get("traces", []) if roots is None else []):
        pts = np.array(trace["points"])
        band = _ribbon(pts, 0.35 * unit, closed=doc["cyclic"])
        rings = [band[0], band[1]] if doc["cyclic"] else [np.vstack([band[0], band[1][::-1]])]
        mesh = add_mesh(
            f"trace_{n}", {"trace": [extrude(rings, top + 0.1 * thick, top + 0.25 * thick)]}
        )
        nodes.append({"name": f"trace_{trace['name']}", "mesh": mesh})

    gltf = {
        "asset": {"version": "2.0", "generator": "junkyard"},
        "scene": 0,
        "scenes": [{"name": doc["id"], "nodes": roots or list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": w.accessors,
        "bufferViews": w.views,
        "buffers": [{"byteLength": len(w.blob)}],
        "extras": {
            "id": doc["id"],
            "variant": doc["variant"],
            "params": doc["params"],
            "note": "Computed kinematics. Display geometry only.",
        },
    }
    if channels:
        gltf["animations"] = [{"name": "cycle", "channels": channels, "samplers": samplers}]
    header = json.dumps(gltf, separators=(",", ":"), sort_keys=True).encode()
    header += b" " * (-len(header) % 4)
    blob = bytes(w.blob) + b"\0" * (-len(w.blob) % 4)
    total = 12 + 8 + len(header) + 8 + len(blob)
    return b"".join(
        [
            struct.pack("<4sII", b"glTF", 2, total),
            struct.pack("<I4s", len(header), b"JSON"),
            header,
            struct.pack("<I4s", len(blob), b"BIN\0"),
            blob,
        ]
    )


def _ribbon(points: np.ndarray, width: float, closed: bool) -> tuple[np.ndarray, np.ndarray]:
    """Two offset curves either side of a polyline: (outer ring, inner ring)."""
    pts = np.asarray(points, float)
    keep = np.ones(len(pts), dtype=bool)
    keep[1:] = np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-9
    pts = pts[keep]
    if closed and np.linalg.norm(pts[0] - pts[-1]) < 1e-9:
        pts = pts[:-1]
    if closed:
        tangent = np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0)
    else:
        tangent = np.gradient(pts, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-12)
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]])
    a, b = pts + normal * width / 2, pts - normal * width / 2
    area = 0.5 * float(np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1]))
    areb = 0.5 * float(np.sum(b[:, 0] * np.roll(b[:, 1], -1) - np.roll(b[:, 0], -1) * b[:, 1]))
    return (a, b) if abs(area) >= abs(areb) else (b, a)


# --- spatial mechanisms: solids in space -------------------------------------------


def _frame_of(axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    seed = np.array([1.0, 0.0, 0.0]) if abs(axis[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = np.cross(axis, seed)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(axis, e1)


def _prism(a: np.ndarray, b: np.ndarray, radius: float, sides: int = 8):
    """A closed prism round the segment a -> b."""
    axis = b - a
    length = float(np.linalg.norm(axis))
    axis = axis / length if length > 1e-12 else np.array([0.0, 0.0, 1.0])
    e1, e2 = _frame_of(axis)
    ang = 2 * math.pi * np.arange(sides) / sides
    ring = radius * (np.outer(np.cos(ang), e1) + np.outer(np.sin(ang), e2))
    verts = np.vstack([a + ring, b + ring, a[None, :], b[None, :]])
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces += [[i, j, sides + j], [i, sides + j, sides + i]]
        faces += [[2 * sides, j, i], [2 * sides + 1, sides + i, sides + j]]
    return verts, np.array(faces)


def _slab(points: np.ndarray, thickness: float):
    """A flat convex polygon in space, thickened either side of its plane."""
    normal = np.cross(points[1] - points[0], points[2] - points[0])
    normal /= np.linalg.norm(normal)
    n = len(points)
    verts = np.vstack([points - normal * thickness / 2, points + normal * thickness / 2])
    faces = []
    for i in range(1, n - 1):
        faces += [[0, i + 1, i], [n, n + i, n + i + 1]]
    for i in range(n):
        j = (i + 1) % n
        faces += [[i, j, n + j], [i, n + j, n + i]]
    return verts, np.array(faces)


def _fan(verts: np.ndarray, face: list[int], cap: bool):
    """A face as triangles: round its middle for a large end face, else from its first corner."""
    pts = verts[face]
    n = len(pts)
    if cap:
        tris = [[n, i, (i + 1) % n] for i in range(n)]
        return np.vstack([pts, pts.mean(axis=0)]), np.array(tris)
    if n == 2 * (n // 2) and n > 4:
        # Two matching edges, as on a flank or a tooth end: a strip between them.
        half = n // 2
        quads = [(i, i + 1, n - 2 - i, n - 1 - i) for i in range(half - 1)]
        return pts, np.array([t for a, b, c, d in quads for t in ([a, b, c], [a, c, d])])
    return pts, np.array([[0, i, i + 1] for i in range(1, n - 1)])


def _ball(centre: np.ndarray, radius: float, rings: int = 6, sides: int = 10):
    verts = [centre + np.array([0.0, 0.0, radius])]
    for r in range(1, rings):
        polar = math.pi * r / rings
        for s in range(sides):
            az = 2 * math.pi * s / sides
            verts.append(
                centre
                + radius
                * np.array(
                    [
                        math.sin(polar) * math.cos(az),
                        math.sin(polar) * math.sin(az),
                        math.cos(polar),
                    ]
                )
            )
    verts.append(centre - np.array([0.0, 0.0, radius]))
    last = len(verts) - 1
    faces = []
    for s in range(sides):
        t = (s + 1) % sides
        faces.append([0, 1 + s, 1 + t])
        faces.append([last, last - sides + t, last - sides + s])
        for r in range(rings - 2):
            a, b = 1 + r * sides + s, 1 + r * sides + t
            faces += [[a, a + sides, b + sides], [a, b + sides, b]]
    return np.array(verts), np.array(faces)


def _between(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Quaternion (x, y, z, w) of the shortest rotation taking unit ``u`` to unit ``v``."""
    cross, dot = np.cross(u, v), float(u @ v)
    if dot < -1 + 1e-9:
        e1, _ = _frame_of(u)
        return np.array([*e1, 0.0])
    q = np.array([*cross, 1.0 + dot])
    return q / np.linalg.norm(q)


def _times(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Quaternion product a * b: b first, then a."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array(
        [
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz,
        ]
    )


def _space(doc: dict, nodes: list, add_mesh, samplers: list, channels: list, times: int, w) -> None:
    """Nodes for a spatial mechanism: each body with its solids, moved by its pose
    in space; rods and tubes as prisms that follow their end points."""
    space = doc["space"]
    frames = doc["frames"]
    unit = doc["unit"]

    def animate(node: int, **tracks: np.ndarray) -> None:
        for path, data in tracks.items():
            if len(data) != frames + 1:
                continue
            samplers.append(
                {
                    "input": times,
                    "output": w.add(
                        data.astype(np.float32), "VEC4" if path == "rotation" else "VEC3"
                    ),
                    "interpolation": "LINEAR",
                }
            )
            channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": path}})

    solids: dict[int, list] = {}
    for item in space["items"]:
        for mesh in item.get("meshes", []):
            solids.setdefault(mesh["body"], []).append(mesh)

    for number, body in enumerate(space["bodies"]):
        parts: dict[str, list] = {}
        for mesh in solids.get(number, []):
            verts, marks = np.array(mesh["v"]), {m for _, m in mesh["marks"]}
            for name, chosen in ((mesh["role"], False), ("pin", True)):
                faces = [_fan(verts, f, n in mesh["caps"]) for n, f in enumerate(mesh["f"])
                         if (n in marks) == chosen]  # fmt: skip
                parts.setdefault(name, []).extend(faces)
            parts = {name: solid for name, solid in parts.items() if solid}
        role = body["role"]
        for shape in body["shapes"]:
            if "bar" in shape:
                a, b = (np.array(p) for p in shape["bar"])
                parts.setdefault(role, []).append(_prism(a, b, shape["w"] / 2))
                parts.setdefault(role, []).append(_ball(a, shape["w"] / 2, 4, 8))
                parts.setdefault(role, []).append(_ball(b, shape["w"] / 2, 4, 8))
            elif "plate" in shape:
                parts.setdefault(role, []).append(_slab(np.array(shape["plate"]), shape["t"]))
            elif "disc" in shape:
                c, n = np.array(shape["disc"]), np.array(shape["n"])
                half = n * shape["t"] / 2
                parts.setdefault(role, []).append(_prism(c - half, c + half, shape["r"], 28))
                for tip in shape["spokes"]:
                    parts.setdefault("pin", []).append(
                        _prism(c + 1.2 * half, np.array(tip) + 1.2 * half, 0.25 * unit, 4)
                    )
                    parts["pin"].append(
                        _prism(c - 1.2 * half, np.array(tip) - 1.2 * half, 0.25 * unit, 4)
                    )
            elif "ball" in shape:
                parts.setdefault(role, []).append(_ball(np.array(shape["ball"]), shape["r"]))
        node = {"name": body["id"]}
        mesh = add_mesh(body["id"], parts)
        if mesh is not None:
            node["mesh"] = mesh
        pos = (np.array(body["p"]) if len(body["p"]) > 1 else np.array([body["origin"]])) * MM
        quat = np.array(body["q"])
        quat = quat / np.linalg.norm(quat, axis=1, keepdims=True)
        node["translation"] = [float(v) for v in pos[0]]
        node["rotation"] = [float(v) for v in quat[0]]
        # Shapes are stored about the body's origin: scale them, not the translation.
        nodes.append(node)
        animate(len(nodes) - 1, translation=pos, rotation=quat)

    x_axis = np.array([1.0, 0.0, 0.0])
    for n, link in enumerate(space["links"]):
        curves = np.array(link["frames"])  # (frames + 1, points, 3)
        for s in range(curves.shape[1] - 1):
            a, b = curves[:, s], curves[:, s + 1]
            vec = b - a
            lengths = np.linalg.norm(vec, axis=1)
            rest = float(max(lengths[0], 1e-9))
            mesh = add_mesh(
                f"link_{n}_{s}",
                {
                    link["role"]: [
                        _prism(np.zeros(3), np.array([rest, 0.0, 0.0]), link["width"] / 2, 6)
                    ]
                },
            )
            quats = np.zeros((len(vec), 4))
            previous, q = x_axis, np.array([0.0, 0.0, 0.0, 1.0])
            for k in range(len(vec)):
                d = vec[k] / max(lengths[k], 1e-12) if lengths[k] > 1e-12 else previous
                q = _times(_between(previous, d), q)
                q /= np.linalg.norm(q)
                quats[k], previous = q, d
            scale = np.column_stack([lengths / rest, np.ones(len(vec)), np.ones(len(vec))])
            nodes.append(
                {
                    "name": f"link_{n}_{s}",
                    "mesh": mesh,
                    "translation": [float(v) for v in a[0] * MM],
                    "rotation": [float(v) for v in quats[0]],
                    "scale": [float(v) for v in scale[0]],
                }
            )
            tracks = {"translation": a * MM, "rotation": quats}
            if float(np.ptp(lengths)) > 1e-6:
                tracks["scale"] = scale
            animate(len(nodes) - 1, **tracks)

    for trace in space["traces"]:
        pts = np.array(trace["points"])
        parts = [
            _prism(p, q, 0.18 * unit, 4)
            for p, q in itertools.pairwise(pts)
            if float(np.linalg.norm(q - p)) > 1e-9
        ]
        if parts:
            nodes.append(
                {
                    "name": f"trace_{trace['name']}",
                    "mesh": add_mesh(f"trace_{trace['name']}", {"trace": parts}),
                }
            )
