"""A belt, chain or cable over any number of pulleys, some of which may move.

Each pulley has a signed radius ``rho``: positive when the loop runs
counter-clockwise round it (the pulley is inside the loop), negative when it
runs clockwise (a back-side idler, outside the loop). With signed radii every
span is the same "outer" tangent of two circles:

- ``d = C_j - C_i``, ``D = |d|``, ``beta = atan2(d)``;
- normal of the span ``gamma = beta - acos((rho_i - rho_j) / D)``;
- span length ``sqrt(D**2 - (rho_i - rho_j)**2)``;
- the span leaves pulley ``i`` at ``C_i + rho_i n(gamma)`` and reaches pulley
  ``j`` at ``C_j + rho_j n(gamma)``.

A mark on each pulley turns with it. The belt does not slip and does not
stretch, so the length of belt between the marks of two neighbouring pulleys
never changes:

    (rho_i - rho_j) * gamma + span - rho_i * theta_i + rho_j * theta_j = const

One such equation per span. Their sum is the length of the loop; when every
axle sits on the same body that length is constant by geometry, and one of
the equations is left out (see ``system.py``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from junkyard.kin.constraints import GROUND_INDEX, Layout, Measure


class BeltError(ValueError):
    """Pulleys too close or overlapping for a belt to pass between them."""


def _wrap_pi(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def span(ci, rho_i: float, cj, rho_j: float) -> tuple[float, float]:
    """Normal angle and length of the span from pulley ``i`` to pulley ``j``."""
    d = np.asarray(cj, float) - np.asarray(ci, float)
    dist = float(np.hypot(d[0], d[1]))
    drho = rho_i - rho_j
    if dist <= abs(drho) + 1e-9:
        raise BeltError(
            f"pulleys at {np.round(ci, 3).tolist()} and {np.round(cj, 3).tolist()} "
            "are too close for a belt to pass between them"
        )
    gamma = math.atan2(d[1], d[0]) - math.acos(drho / dist)
    return gamma, math.sqrt(dist * dist - drho * drho)


def _normal(a: float) -> np.ndarray:
    return np.array([math.cos(a), math.sin(a)])


@dataclass
class Pulley:
    body: int  # the body that turns with the pulley
    centre: np.ndarray  # axle, in the reference pose, as a point of ``body``
    rho: float  # signed radius, mm


@dataclass
class SpanLength(Measure):
    """Belt length between the marks of pulleys ``i`` and ``j``, less its reference value."""

    i: Pulley
    j: Pulley
    gamma0: float
    offset: float = 0.0

    def _parts(self, lay: Layout, q: np.ndarray):
        ci, ji = lay.world_jac(q, self.i.body, self.i.centre)
        cj, jj = lay.world_jac(q, self.j.body, self.j.centre)
        gamma, length = span(ci, self.i.rho, cj, self.j.rho)
        # Keep the angle continuous with the reference pose.
        gamma = self.gamma0 + _wrap_pi(gamma - self.gamma0)
        return ci, cj, ji, jj, gamma, length

    def value(self, lay, q):
        _ci, _cj, _ji, _jj, gamma, length = self._parts(lay, q)
        ri, rj = self.i.rho, self.j.rho
        return (
            (ri - rj) * gamma
            + length
            - ri * lay.theta(q, self.i.body)
            + rj * lay.theta(q, self.j.body)
            - self.offset
        )

    def grad(self, lay, q):
        ci, cj, ji, jj, _gamma, length = self._parts(lay, q)
        d = cj - ci
        d2 = float(d @ d)
        drho = self.i.rho - self.j.rho
        # d/dd of (drho * gamma + length) = (drho * perp(d) + length * d) / D**2
        dd = (drho * np.array([-d[1], d[0]]) + length * d) / d2
        g = dd @ (jj - ji)
        if self.i.body != GROUND_INDEX:
            g[lay.base(self.i.body) + 2] -= self.i.rho
        if self.j.body != GROUND_INDEX:
            g[lay.base(self.j.body) + 2] += self.j.rho
        return g


def _arc(centre, rho: float, start: float, sweep: float, n: int) -> np.ndarray:
    a = start + sweep * np.linspace(0.0, 1.0, n)
    return np.asarray(centre, float) + rho * np.column_stack([np.cos(a), np.sin(a)])


def loop_geometry(centres: list[np.ndarray], rhos: list[float]) -> list[tuple[float, float]]:
    """(normal angle, length) of each span, span ``k`` running from pulley ``k`` to ``k+1``."""
    n = len(centres)
    return [span(centres[k], rhos[k], centres[(k + 1) % n], rhos[(k + 1) % n]) for k in range(n)]


def wraps(rhos: list[float], spans: list[tuple[float, float]]) -> list[float]:
    """Angle of contact on each pulley, radians, in [0, 2 pi)."""
    n = len(rhos)
    out = []
    for k in range(n):
        g_in, g_out = spans[k - 1][0], spans[k][0]
        sign = 1.0 if rhos[k] > 0 else -1.0
        out.append((sign * (g_out - g_in)) % (2 * math.pi))
    return out


def loop_length(centres: list[np.ndarray], rhos: list[float]) -> float:
    spans = loop_geometry(centres, rhos)
    return sum(length for _g, length in spans) + sum(
        abs(r) * w for r, w in zip(rhos, wraps(rhos, spans), strict=True)
    )


def loop_path(centres: list[np.ndarray], rhos: list[float], n: int = 16) -> np.ndarray:
    """Closed centre line of the belt, in the running direction, starting where it
    leaves pulley 0. Always ``n`` points per pulley, so paths of several poses can
    be interpolated point by point."""
    m = len(centres)
    spans = loop_geometry(centres, rhos)
    wrap = wraps(rhos, spans)
    parts = []
    for step in range(1, m + 1):
        k = step % m
        sign = 1.0 if rhos[k] > 0 else -1.0
        parts.append(_arc(centres[k], rhos[k], spans[k - 1][0], sign * wrap[k], n))
    return np.vstack(parts)


def departure_angle(centres: list[np.ndarray], rhos: list[float]) -> float:
    """Normal angle where the belt leaves pulley 0 (the start of ``loop_path``)."""
    return span(centres[0], rhos[0], centres[1 % len(centres)], rhos[1 % len(rhos)])[0]


def span_segments(
    centres: list[np.ndarray], rhos: list[float]
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Straight spans as (start, end) points, span ``k`` from pulley ``k`` to ``k+1``."""
    m = len(centres)
    out = []
    for k, (gamma, _length) in enumerate(loop_geometry(centres, rhos)):
        j = (k + 1) % m
        n = _normal(gamma)
        out.append((centres[k] + rhos[k] * n, centres[j] + rhos[j] * n))
    return out


def _cross(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def crossing_spans(centres: list[np.ndarray], rhos: list[float]) -> tuple[int, int] | None:
    """The first two spans that cut each other, if any."""
    seg = span_segments(centres, rhos)
    m = len(seg)
    for i in range(m):
        for j in range(i + 1, m):
            # Neighbours too: they join through an arc, never inside both spans.
            p, r = seg[i][0], seg[i][1] - seg[i][0]
            q, t = seg[j][0], seg[j][1] - seg[j][0]
            den = _cross(r, t)
            if abs(den) < 1e-12:
                continue
            u = _cross(q - p, t) / den
            v = _cross(q - p, r) / den
            if 1e-9 < u < 1 - 1e-9 and 1e-9 < v < 1 - 1e-9:
                return i, j
    return None
