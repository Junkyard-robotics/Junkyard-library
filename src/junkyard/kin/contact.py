"""Spring-held contact: a follower pressed one way against the outlines of other bodies.

A latch falls into its notch, a detent ball rides over the teeth of a wheel, a
jaw closes on an object or rests on a cam. In each case a spring (or gravity)
pushes one coordinate of the follower one way, and the outlines it meets push
it back. Quasi-static and rigid: the follower always sits as far as it can go
towards the spring without overlapping anything, *reached from where it was*.
That last clause matters: a latch resting on a pin from above stays above it,
even where it could also hang below it.

Outlines are chains of points thickened by a radius (a disc, a rounded bar, a
rounded outline), so every distance is a distance between segments.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .constraints import GROUND_INDEX, Layout, Measure
from .event import EventError


@dataclass
class Chain:
    body: int
    points: np.ndarray  # (k, 2) reference positions
    radius: float
    closed: bool


@dataclass
class Touch:
    mine: Chain  # on the follower
    theirs: Chain  # on another body


def _segments(points: np.ndarray, closed: bool) -> tuple[np.ndarray, np.ndarray]:
    if len(points) == 1:
        return points, points
    if closed:
        return points, np.roll(points, -1, axis=0)
    return points[:-1], points[1:]


def _point_segment(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Distances from points ``p`` (n, 2) to segments ``a``-``b`` (m, 2): (n, m)."""
    ab = b - a
    ap = p[:, None, :] - a[None, :, :]
    len2 = np.einsum("ij,ij->i", ab, ab)
    t = np.where(len2 > 0, np.einsum("nmj,mj->nm", ap, ab) / np.where(len2 > 0, len2, 1.0), 0.0)
    t = np.clip(t, 0.0, 1.0)
    d = ap - t[:, :, None] * ab[None, :, :]
    return np.sqrt(np.einsum("nmj,nmj->nm", d, d))


def _cross(o, a, b):
    return (a[..., 0] - o[..., 0]) * (b[..., 1] - o[..., 1]) - (a[..., 1] - o[..., 1]) * (
        b[..., 0] - o[..., 0]
    )


def _crossing(a0, a1, b0, b1) -> bool:
    """Does any segment of the first set cross any of the second?"""
    A0, A1 = a0[:, None, :], a1[:, None, :]
    B0, B1 = b0[None, :, :], b1[None, :, :]
    d1, d2 = _cross(B0, B1, A0), _cross(B0, B1, A1)
    d3, d4 = _cross(A0, A1, B0), _cross(A0, A1, B1)
    return bool(np.any((d1 * d2 < 0) & (d3 * d4 < 0)))


def _inside(points: np.ndarray, polygon: np.ndarray) -> bool:
    """Is any of ``points`` strictly inside the closed ``polygon`` (even-odd rule)?"""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    x0, y0 = polygon[:, 0][None, :], polygon[:, 1][None, :]
    x1, y1 = np.roll(polygon[:, 0], -1)[None, :], np.roll(polygon[:, 1], -1)[None, :]
    up = (y0 <= y) != (y1 <= y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xs = x0 + (y - y0) * (x1 - x0) / np.where(y1 != y0, y1 - y0, 1.0)
    hits = up & (x < xs)
    return bool(np.any(np.sum(hits, axis=1) % 2 == 1))


def gap(
    a: np.ndarray, ra: float, closed_a: bool, b: np.ndarray, rb: float, closed_b: bool
) -> float:
    """Clearance between two thickened chains; negative when they overlap."""
    a0, a1 = _segments(a, closed_a)
    b0, b1 = _segments(b, closed_b)
    d = min(
        float(_point_segment(a, b0, b1).min()),
        float(_point_segment(b, a0, a1).min()),
    )
    if (len(a) > 1 and len(b) > 1 and _crossing(a0, a1, b0, b1)) or (
        (closed_b and len(b) > 2 and _inside(a, b)) or (closed_a and len(a) > 2 and _inside(b, a))
    ):
        return -(d + ra + rb)
    return d - ra - rb


class Pressed:
    """The equation of a spring-held follower, and the memory of where it was.

    ``x`` is the follower coordinate (radians or mm, zero in the reference
    pose); the spring pushes it towards ``direction`` and it may lie in
    ``[low, high]``.
    """

    rows = 1

    def __init__(
        self,
        follower: int,
        carrier: int,
        measure: Measure,
        turning: bool,
        at: np.ndarray,
        axis: np.ndarray | None,
        direction: int,
        low: float,
        high: float,
        touches: list[Touch],
        scale: float,
        label: str,
        steps: int = 480,
    ):
        if not low < high:
            raise EventError(f"{label}: the travel of a pressed follower must be low < high")
        self.follower, self.carrier, self.measure = follower, carrier, measure
        self.turning, self.at, self.axis = turning, at, axis
        self.direction, self.low, self.high = direction, low, high
        self.touches, self.scale, self.label, self.steps = touches, scale, label, steps
        self.others = sorted({t.theirs.body for t in touches} | {carrier} - {GROUND_INDEX})
        self.reset()

    # -- memory --------------------------------------------------------------
    def reset(self) -> None:
        self.prev = 0.0

    def snapshot(self):
        return self.prev

    def restore(self, state) -> None:
        self.prev = state

    def commit(self, lay: Layout, q: np.ndarray) -> None:
        x = self.measure.value(lay, q)
        if self.clearance(lay, q, x) < -1e-6 * (self.high - self.low):
            raise EventError(
                f"{self.label}: the follower is pushed past the end of its travel; "
                "the outlines overlap wherever it goes"
            )
        self.prev = x

    # -- geometry ------------------------------------------------------------
    def _posed(self, lay: Layout, q: np.ndarray, x: float) -> np.ndarray:
        """``q`` with the follower moved to coordinate ``x`` on its joint."""
        q2 = q.copy()
        f = self.follower
        b = lay.base(f)
        c = lay.origins[f]
        th = lay.theta(q, self.carrier) + (x if self.turning else 0.0)
        target = lay.world(q, self.carrier, self.at)
        if not self.turning:
            target = target + x * lay.direction(q, self.carrier, self.axis)
        cs, sn = math.cos(th), math.sin(th)
        v = self.at - c
        q2[b] = target[0] - c[0] - (cs * v[0] - sn * v[1])
        q2[b + 1] = target[1] - c[1] - (sn * v[0] + cs * v[1])
        q2[b + 2] = th
        return q2

    def _world(self, lay: Layout, q: np.ndarray, chain: Chain) -> np.ndarray:
        return np.array([lay.world(q, chain.body, p) for p in chain.points])

    def clearance(self, lay: Layout, q: np.ndarray, x: float) -> float:
        q2 = self._posed(lay, q, x)
        return min(
            gap(
                self._world(lay, q2, t.mine),
                t.mine.radius,
                t.mine.closed,
                self._world(lay, q2, t.theirs),
                t.theirs.radius,
                t.theirs.closed,
            )
            for t in self.touches
        )

    def _first(self, lay, q, x0: float, x1: float, free: bool) -> float | None:
        """Walking from ``x0`` to ``x1``, the last free coordinate before the first
        overlap (``free``: we start free) or the first free one (we start inside)."""
        span = self.high - self.low
        n = max(1, math.ceil(abs(x1 - x0) / span * self.steps))
        prev = x0
        for k in range(1, n + 1):
            x = x0 + (x1 - x0) * k / n
            ok = self.clearance(lay, q, x) >= 0.0
            if ok != free:
                a, b = (prev, x) if free else (x, prev)  # a: free side, b: blocked side
                for _ in range(60):
                    m = 0.5 * (a + b)
                    if self.clearance(lay, q, m) >= 0.0:
                        a = m
                    else:
                        b = m
                return a
            prev = x
        return None

    def target(self, lay: Layout, q: np.ndarray) -> tuple[float, bool]:
        """Where the follower settles, and whether a contact holds it there."""
        stop = self.low if self.direction < 0 else self.high
        far = self.high if self.direction < 0 else self.low
        x0 = min(self.high, max(self.low, self.prev))
        if self.clearance(lay, q, x0) >= 0.0:
            x = self._first(lay, q, x0, stop, True)
            return (stop, False) if x is None else (x, True)
        x = self._first(lay, q, x0, far, False)
        # Nowhere free: go to the far end; ``commit`` reports it if a solved step ends there.
        return (far, False) if x is None else (x, True)

    # -- the equation ----------------------------------------------------------
    def residual(self, lay, q, s):
        x, _ = self.target(lay, q)
        return np.array([self.scale * (self.measure.value(lay, q) - x)])

    def jacobian(self, lay, q, s):
        x, held = self.target(lay, q)
        g = self.measure.grad(lay, q)
        if held:
            # The contact holds: clearance(q, x) = 0 fixes x as a function of the others.
            h = (self.high - self.low) * 1e-7
            dx = (self.clearance(lay, q, x + h) - self.clearance(lay, q, x - h)) / (2 * h)
            if abs(dx) > 1e-12:
                eps = 1e-7
                for body in self.others:
                    for j in range(lay.base(body), lay.base(body) + 3):
                        qp, qm = q.copy(), q.copy()
                        qp[j] += eps
                        qm[j] -= eps
                        dq = (self.clearance(lay, qp, x) - self.clearance(lay, qm, x)) / (2 * eps)
                        g[j] += dq / dx
        return (self.scale * g)[None, :]
