"""Triangles from outlines: what the 3D export and the thumbnail need."""

from __future__ import annotations

import numpy as np


def _area(points: np.ndarray) -> float:
    x, y = points[:, 0], points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _bridge(outer: np.ndarray, hole: np.ndarray) -> np.ndarray:
    """Join a hole to the outline through the closest pair of vertices."""
    d = np.linalg.norm(outer[:, None, :] - hole[None, :, :], axis=2)
    i, j = np.unravel_index(int(np.argmin(d)), d.shape)
    return np.vstack([outer[: i + 1], hole[j:], hole[: j + 1], outer[i:]])


def triangulate(rings: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Ear clipping. Returns (vertices (n, 2), triangles (m, 3)).

    The first ring is the outline; further rings are holes.
    """
    outer = np.asarray(rings[0], float)
    if _area(outer) < 0:
        outer = outer[::-1]
    poly = outer
    for hole in rings[1:]:
        hole = np.asarray(hole, float)
        if _area(hole) > 0:
            hole = hole[::-1]
        poly = _bridge(poly, hole)
    n = len(poly)
    index = list(range(n))
    triangles: list[tuple[int, int, int]] = []
    guard = 0
    while len(index) > 3 and guard < 4 * n * n:
        m = len(index)
        ids = np.array(index)
        pts = poly[ids]
        prev, nxt = np.roll(pts, 1, axis=0), np.roll(pts, -1, axis=0)
        cross = (pts[:, 0] - prev[:, 0]) * (nxt[:, 1] - pts[:, 1]) - (pts[:, 1] - prev[:, 1]) * (
            nxt[:, 0] - pts[:, 0]
        )
        convex = cross > 1e-12
        clipped = False
        for k in np.argsort(-cross):  # widest corners first: fewer slivers
            if not convex[k]:
                break
            a, b, c = pts[k - 1], pts[k], pts[(k + 1) % m]
            others = np.ones(m, dtype=bool)
            others[[k - 1, k, (k + 1) % m]] = False
            cand = pts[others & ~convex]
            if len(cand):
                d1 = (cand[:, 0] - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (cand[:, 1] - b[1])
                d2 = (cand[:, 0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (cand[:, 1] - c[1])
                d3 = (cand[:, 0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (cand[:, 1] - a[1])
                inside = ~(
                    ((d1 < -1e-12) | (d2 < -1e-12) | (d3 < -1e-12))
                    & ((d1 > 1e-12) | (d2 > 1e-12) | (d3 > 1e-12))
                )
                # Vertices that coincide with a corner of the ear (bridge duplicates) do not block it.
                same = (
                    (np.linalg.norm(cand - a, axis=1) < 1e-9)
                    | (np.linalg.norm(cand - b, axis=1) < 1e-9)
                    | (np.linalg.norm(cand - c, axis=1) < 1e-9)
                )
                if np.any(inside & ~same):
                    continue
            triangles.append((index[k - 1], index[k], index[(k + 1) % m]))
            del index[k]
            clipped = True
            break
        if not clipped:
            # Degenerate remainder (collinear points): drop the flattest corner and go on.
            k = int(np.argmin(np.abs(cross)))
            del index[k]
        guard += 1
    if len(index) == 3:
        triangles.append((index[0], index[1], index[2]))
    return poly, np.array(triangles, dtype=np.int32).reshape(-1, 3)


def extrude(rings: list[np.ndarray], z0: float, z1: float) -> tuple[np.ndarray, np.ndarray]:
    """A prism from outlines: caps from ``triangulate`` plus side walls. Returns (vertices (n, 3), triangles)."""
    flat, tris = triangulate(rings)
    n = len(flat)
    bottom = np.column_stack([flat, np.full(n, z0)])
    top = np.column_stack([flat, np.full(n, z1)])
    verts = [bottom, top]
    faces = [tris[:, ::-1], tris + n]
    offset = 2 * n
    for ring in rings:
        ring = np.asarray(ring, float)
        m = len(ring)
        lo = np.column_stack([ring, np.full(m, z0)])
        hi = np.column_stack([ring, np.full(m, z1)])
        verts += [lo, hi]
        i = np.arange(m)
        j = (i + 1) % m
        a, b, c, d = offset + i, offset + j, offset + m + j, offset + m + i
        wall = np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)])
        if _area(ring) < 0:
            wall = wall[:, ::-1]
        faces.append(wall)
        offset += 2 * m
    return np.vstack(verts), np.vstack(faces).astype(np.int32)
