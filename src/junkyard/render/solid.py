"""Solid parts of a spatial plate: which faces are seen, in what order, how bright.

The motion document stores a gear once, in its body's frame, with the body's pose
on every frame. For one frame this module turns it into flat outlines, farthest
first. ``web/src/scripts/plate.js`` does the same in the browser: change both.
"""

from __future__ import annotations

import math

import numpy as np

#: Direction towards the light, in the plate's own axes (right, up, towards the viewer).
LIGHT = np.array([-0.15, 0.6, 0.786])
TONES = 6


def camera(space: dict) -> np.ndarray:
    """Rows: right, up and towards the viewer."""
    az = math.radians(space["camera"]["azimuth_deg"])
    el = math.radians(space["camera"]["elevation_deg"])
    toward = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    right = np.array([-math.sin(az), math.cos(az), 0.0])
    return np.array([right, np.cross(toward, right), toward])


def _rotation(q) -> np.ndarray:
    x, y, z, w = np.asarray(q, float) / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def facets(space: dict, item: dict, k: int) -> list[tuple[str, int, np.ndarray]]:
    """(role, tone, outline) of every face that is seen, farthest first. The role
    is ``mark`` for the small disc that shows a gear turning."""
    view = camera(space)
    seen, caps = [], []
    for m, mesh in enumerate(item["meshes"]):
        body = space["bodies"][mesh["body"]]
        pose = min(k, len(body["q"]) - 1)
        turned = np.asarray(mesh["v"]) @ _rotation(body["q"][pose]).T
        points = (np.asarray(body["p"][min(k, len(body["p"]) - 1)]) + turned) @ view.T
        marks = dict(mesh["marks"])
        for n, face in enumerate(mesh["f"]):
            if n in marks.values():
                continue
            p = points[face]
            normal = 0.5 * np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
            if normal[2] < 1e-6:
                continue  # turned away
            normal /= np.linalg.norm(normal)
            tone = int(min(TONES - 1, max(0.0, (0.95 - float(normal @ LIGHT)) / 0.17)))
            entry = {"mesh": m, "role": mesh["role"], "tone": tone, "pts": p[:, :2],
                     "mid": p.mean(axis=0), "lo": p.min(axis=0), "hi": p.max(axis=0)}  # fmt: skip
            if n in mesh["caps"]:
                entry["normal"] = normal
                entry["mark"] = points[mesh["f"][marks[n]]][:, :2] if n in marks else None
                caps.append(entry)
            else:
                seen.append(entry)
    seen.sort(key=lambda e: e["mid"][2])
    # An end face is large, so its middle says little: it goes under the first
    # face of another gear that stands in front of its plane.
    for cap in sorted(caps, key=lambda e: e["mid"][2]):
        place = len(seen)
        for i, e in enumerate(seen):
            if (
                e["mesh"] != cap["mesh"]
                and (e["lo"][:2] < cap["hi"][:2]).all()
                and (cap["lo"][:2] < e["hi"][:2]).all()
                and float((e["mid"] - cap["mid"]) @ cap["normal"]) > 1e-6
            ):
                place = i
                break
        seen.insert(place, cap)
    out = []
    for e in seen:
        out.append((e["role"], e["tone"], e["pts"]))
        if e.get("mark") is not None:
            out.append(("mark", 0, e["mark"]))
    return out
