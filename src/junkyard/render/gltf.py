"""3D export: a binary glTF 2.0 file (``.glb``) with the motion as an animation.

Each body's outlines are extruded into a thin solid, stacked by drawing layer.
The animation moves the bodies with the poses of the motion document, so the
3D view and the plate always show the same computed motion (invariant J2).
Written by hand (no 3D library): a glTF file is a JSON header plus one binary
buffer of numbers.
"""

from __future__ import annotations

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


def glb(doc: dict, seconds: float = tokens.CYCLE_SECONDS) -> bytes:
    """Binary glTF for a motion document."""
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
    for n, trace in enumerate(doc.get("traces", [])):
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
        "scenes": [{"name": doc["id"], "nodes": list(range(len(nodes)))}],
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
