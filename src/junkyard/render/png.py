"""A small raster thumbnail of a plate, drawn with numpy alone.

Used for link previews and anywhere an SVG is not accepted. It shows the
reference frame of the motion document in the light theme. Filling is done by
scanline with supersampling; the PNG file is written by hand (zlib + CRC).
"""

from __future__ import annotations

import math
import struct
import zlib

import numpy as np

from junkyard.render import solid, tokens

SUPERSAMPLE = 3


def _rgb(hex_colour: str) -> np.ndarray:
    h = hex_colour.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


class Canvas:
    def __init__(self, pixels: int, view: list[float], background: str) -> None:
        self.n = pixels * SUPERSAMPLE
        self.pixels = pixels
        x0, _y0, x1, y1 = view
        self.x0, self.y1 = x0, y1
        self.scale = self.n / (x1 - x0)
        self.buf = np.empty((self.n, self.n, 3), dtype=np.float32)
        self.buf[:] = _rgb(background)

    def _px(self, pts: np.ndarray) -> np.ndarray:
        return np.column_stack(
            [(pts[:, 0] - self.x0) * self.scale, (self.y1 - pts[:, 1]) * self.scale]
        )

    def fill(self, rings: list[np.ndarray], colour: str, alpha: float = 1.0) -> None:
        """Even-odd fill of one or more rings (in mechanism coordinates)."""
        edges = []
        for ring in rings:
            p = self._px(np.asarray(ring, float))
            edges.append(np.stack([p, np.roll(p, -1, axis=0)], axis=1))
        seg = np.concatenate(edges)
        ya, yb = seg[:, 0, 1], seg[:, 1, 1]
        lo = int(max(math.floor(min(ya.min(), yb.min())), 0))
        hi = int(min(math.ceil(max(ya.max(), yb.max())), self.n - 1))
        rgb = _rgb(colour)
        for row in range(lo, hi + 1):
            y = row + 0.5
            hit = (ya <= y) != (yb <= y)
            if not hit.any():
                continue
            s = seg[hit]
            xs = np.sort(
                s[:, 0, 0]
                + (y - s[:, 0, 1]) * (s[:, 1, 0] - s[:, 0, 0]) / (s[:, 1, 1] - s[:, 0, 1])
            )
            for a, b in zip(xs[0::2], xs[1::2], strict=False):
                i0, i1 = int(max(round(a), 0)), int(min(round(b), self.n))
                if i1 > i0:
                    if alpha >= 1.0:
                        self.buf[row, i0:i1] = rgb
                    else:
                        self.buf[row, i0:i1] = self.buf[row, i0:i1] * (1 - alpha) + rgb * alpha

    def stroke(self, points: np.ndarray, width: float, colour: str, closed: bool = True) -> None:
        """A polyline of given width (mm), drawn as one quad per segment."""
        pts = np.asarray(points, float)
        nxt = np.roll(pts, -1, axis=0)
        count = len(pts) if closed else len(pts) - 1
        for i in range(count):
            a, b = pts[i], nxt[i]
            d = b - a
            length = float(np.linalg.norm(d))
            if length < 1e-9:
                continue
            u = d / length
            v = np.array([-u[1], u[0]]) * width / 2
            a2, b2 = a - u * width / 2, b + u * width / 2
            self.fill([np.array([a2 - v, b2 - v, b2 + v, a2 + v])], colour)

    def png(self) -> bytes:
        s = SUPERSAMPLE
        small = self.buf.reshape(self.pixels, s, self.pixels, s, 3).mean(axis=(1, 3))
        data = np.clip(np.rint(small), 0, 255).astype(np.uint8)
        raw = b"".join(b"\0" + data[row].tobytes() for row in range(self.pixels))

        def chunk(tag: bytes, payload: bytes) -> bytes:
            return (
                struct.pack(">I", len(payload))
                + tag
                + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
            )

        header = struct.pack(">IIBBBBB", self.pixels, self.pixels, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b"")
        )


def _place(ring: list[list[float]], body: dict, frame: int = 0) -> np.ndarray:
    pts = np.asarray(ring, float)
    k = frame if len(body["a"]) > 1 else 0
    a = math.radians(body["a"][k])
    c, s = math.cos(a), math.sin(a)
    return np.column_stack(
        [body["x"][k] + c * pts[:, 0] - s * pts[:, 1], body["y"][k] + s * pts[:, 0] + c * pts[:, 1]]
    )


def thumbnail(doc: dict, pixels: int = 320) -> bytes:
    """PNG bytes for the reference frame of a motion document."""
    t = tokens.LIGHT
    view = doc["view"]
    size = view[2] - view[0]
    sw = size * 0.007
    canvas = Canvas(pixels, view, t["bg"])
    for rail in doc.get("rails", []):
        canvas.stroke(np.array([rail["from"], rail["to"]]), sw * 1.6, t["muted"], closed=False)
    for trace in doc.get("traces", []):
        canvas.stroke(np.array(trace["points"]), sw * 1.1, t["trace"], closed=doc["cyclic"])
    if "space" in doc:
        _space(canvas, doc["space"], t, sw)
        return canvas.png()
    for i, body in enumerate(doc["bodies"]):
        for shape in body["shapes"]:
            style = shape["style"]
            if style == "pivot":
                x, y = shape["at"]
                r = shape["r"]
                tri = _place([[x, y], [x - 1.5 * r, y - 2.3 * r], [x + 1.5 * r, y - 2.3 * r]], body)
                canvas.fill([tri], t["fixed"])
                canvas.stroke(tri, sw, t["ink"])
                continue
            rings = [_place(r, body) for r in shape["rings"]]
            fill = t[body["role"]] if style in ("solid", "thread") else t["bg"]
            canvas.fill(rings, fill)
            for ring in rings:
                canvas.stroke(
                    ring, min(sw, shape.get("line", sw)) if style != "mark" else sw * 0.6, t["ink"]
                )
        for connector in doc.get("connectors", []):
            if connector["kind"] == "belt" and connector["body"] == i and "frames" not in connector:
                canvas.stroke(
                    _place(connector["points"], body),
                    max(connector["width"], sw * 2),
                    t["flexible"],
                )
    for connector in doc.get("connectors", []):
        if connector["kind"] == "belt" and "frames" in connector:
            canvas.stroke(
                np.array(connector["points"]), max(connector["width"], sw * 2), t["flexible"]
            )
        if connector["kind"] == "groove":
            pts = np.array(connector["frames"][0])
            canvas.stroke(pts, connector["width"] + 2 * sw, t["ink"], closed=False)
            canvas.stroke(pts, connector["width"], t["bg"], closed=False)
        if connector["kind"] == "strip":
            canvas.stroke(
                np.array(connector["frames"][0]),
                max(connector["width"], sw * 2.2),
                t["flexible"],
                closed=False,
            )
    return canvas.png()


def _dot(centre, radius: float) -> np.ndarray:
    a = np.linspace(0.0, 2 * math.pi, 24, endpoint=False)
    return np.asarray(centre, float) + radius * np.column_stack([np.cos(a), np.sin(a)])


def _round_line(canvas: Canvas, pts: np.ndarray, width: float, colour: str) -> None:
    """A line with round ends and joints, as the SVG draws it."""
    if len(pts) > 1:
        canvas.stroke(pts, width, colour, closed=False)
    for p in pts if len(pts) < 3 else (pts[0], pts[-1]):
        canvas.fill([_dot(p, width / 2)], colour)


def _space(canvas: Canvas, space: dict, t: dict, sw: float) -> None:
    """A spatial mechanism at its first frame: the projected items, farthest first."""
    for i in space["order"][space["order_at"][0]]:
        item = space["items"][i]
        if item["kind"] == "solid":
            for role, tone, face in solid.facets(space, item, 0):
                canvas.fill([face], t["bg"] if role == "mark" else tokens.shade(t[role], tone))
                canvas.stroke(face, sw * 0.5, t["ink"])
            continue
        pts = np.array(item["frames"][0])
        if item["kind"] == "disc":
            centre, a, b = pts[0:2], pts[2:4], pts[4:6]

            def rim(count: int, centre=centre, a=a, b=b) -> np.ndarray:
                turn = 2 * math.pi * np.arange(count) / count
                return centre + np.outer(np.cos(turn), a) + np.outer(np.sin(turn), b)

            outline = rim(28)
            canvas.fill([outline], t[item["role"]])
            canvas.stroke(outline, sw, t["ink"])
            for tip in rim(item["spokes"]) if item["spokes"] else []:
                canvas.stroke(np.array([centre, tip]), sw * 0.9, t["ink"], closed=False)
        elif item["kind"] == "ring":
            canvas.fill([pts], t[item["role"]])
            canvas.stroke(pts, sw, t["ink"])
        else:
            _round_line(canvas, pts, item["width"] + 2 * sw, t["ink"])
            _round_line(canvas, pts, item["width"], t[item["role"]])
