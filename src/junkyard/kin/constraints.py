"""Constraint equations of the planar solver.

Every moving body has three coordinates ``(dx, dy, theta)``: its displacement
and rotation since the reference pose. A point that sat at ``p`` in the
reference pose is now at ``c + d + R(theta) (p - c)``, where ``c`` is the
body's reference origin. Spin bodies (screws, worms) add one coordinate each,
their turn about an in-plane axis.

A joint becomes one or more equations ``r(q) = 0``. Each equation knows its
own derivative, so the solver never differentiates numerically.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

GROUND_INDEX = 0


@dataclass
class Layout:
    """Where each body's coordinates sit in the coordinate vector ``q``."""

    n_bodies: int  # including ground (index 0)
    origins: np.ndarray  # (n_bodies, 2) reference origins
    n_spins: int = 0

    @property
    def size(self) -> int:
        return 3 * (self.n_bodies - 1) + self.n_spins

    def base(self, body: int) -> int:
        return 3 * (body - 1)

    def spin_index(self, spin: int) -> int:
        return 3 * (self.n_bodies - 1) + spin

    def theta(self, q: np.ndarray, body: int) -> float:
        return 0.0 if body == GROUND_INDEX else float(q[self.base(body) + 2])

    def world(self, q: np.ndarray, body: int, p: np.ndarray) -> np.ndarray:
        """Current position of the point that was at ``p`` in the reference pose."""
        if body == GROUND_INDEX:
            return np.asarray(p, dtype=float)
        b = self.base(body)
        c = self.origins[body]
        th = q[b + 2]
        cs, sn = np.cos(th), np.sin(th)
        v = p - c
        return np.array(
            [c[0] + q[b] + cs * v[0] - sn * v[1], c[1] + q[b + 1] + sn * v[0] + cs * v[1]]
        )

    def world_jac(self, q: np.ndarray, body: int, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Position and its (2, size) derivative."""
        jac = np.zeros((2, self.size))
        if body == GROUND_INDEX:
            return np.asarray(p, dtype=float), jac
        b = self.base(body)
        c = self.origins[body]
        th = q[b + 2]
        cs, sn = np.cos(th), np.sin(th)
        v = p - c
        rx, ry = cs * v[0] - sn * v[1], sn * v[0] + cs * v[1]
        jac[0, b] = 1.0
        jac[1, b + 1] = 1.0
        jac[0, b + 2] = -ry
        jac[1, b + 2] = rx
        return np.array([c[0] + q[b] + rx, c[1] + q[b + 1] + ry]), jac

    def direction(self, q: np.ndarray, body: int, v: np.ndarray) -> np.ndarray:
        """A direction fixed in ``body``, rotated to the current pose."""
        th = self.theta(q, body)
        cs, sn = np.cos(th), np.sin(th)
        return np.array([cs * v[0] - sn * v[1], sn * v[0] + cs * v[1]])


# --- measures: scalar functions of q with their gradient ------------------------


class Measure:
    def value(self, lay: Layout, q: np.ndarray) -> float:
        raise NotImplementedError

    def grad(self, lay: Layout, q: np.ndarray) -> np.ndarray:
        raise NotImplementedError


@dataclass
class Rot(Measure):
    """Rotation of ``body`` relative to ``base``, in radians."""

    body: int
    base: int = GROUND_INDEX

    def value(self, lay, q):
        return lay.theta(q, self.body) - lay.theta(q, self.base)

    def grad(self, lay, q):
        g = np.zeros(lay.size)
        if self.body != GROUND_INDEX:
            g[lay.base(self.body) + 2] += 1.0
        if self.base != GROUND_INDEX:
            g[lay.base(self.base) + 2] -= 1.0
        return g


@dataclass
class SpinTurn(Measure):
    """Turn of a spin body about its own axis, in radians."""

    spin: int

    def value(self, lay, q):
        return float(q[lay.spin_index(self.spin)])

    def grad(self, lay, q):
        g = np.zeros(lay.size)
        g[lay.spin_index(self.spin)] = 1.0
        return g


@dataclass
class Proj(Measure):
    """``v . (W_body(p) - W_base(p0))`` with ``v`` a direction fixed in ``base``, in mm.

    With ``v`` along a slide this is the travel; with ``v`` across it, the
    distance off the slide line (zero for a prismatic or pin-in-slot joint).
    """

    base: int
    body: int
    p0: np.ndarray
    p: np.ndarray
    v: np.ndarray
    offset: float = 0.0  # subtracted, so the measure is zero in the reference pose

    def value(self, lay, q):
        d = lay.world(q, self.body, self.p) - lay.world(q, self.base, self.p0)
        return float(lay.direction(q, self.base, self.v) @ d) - self.offset

    def grad(self, lay, q):
        wb, jb = lay.world_jac(q, self.body, self.p)
        w0, j0 = lay.world_jac(q, self.base, self.p0)
        v = lay.direction(q, self.base, self.v)
        g = v @ (jb - j0)
        if self.base != GROUND_INDEX:
            d = wb - w0
            g[lay.base(self.base) + 2] += -v[1] * d[0] + v[0] * d[1]
        return g


@dataclass
class Radius(Measure):
    """Distance from ``c`` (fixed in ``base``) to ``p`` (fixed in ``body``), in mm."""

    base: int
    body: int
    c: np.ndarray
    p: np.ndarray

    def value(self, lay, q):
        return float(
            np.linalg.norm(lay.world(q, self.body, self.p) - lay.world(q, self.base, self.c))
        )

    def grad(self, lay, q):
        wb, jb = lay.world_jac(q, self.body, self.p)
        wc, jc = lay.world_jac(q, self.base, self.c)
        d = wb - wc
        return (d / max(float(np.linalg.norm(d)), 1e-12)) @ (jb - jc)


@dataclass
class Bearing(Measure):
    """Angle of ``p`` (in ``body``) about ``c`` (in ``base``), seen from ``base``, in radians,
    counted from ``a0``; wrapped to (-pi, pi]."""

    base: int
    body: int
    c: np.ndarray
    p: np.ndarray
    a0: float = 0.0

    def value(self, lay, q):
        d = lay.world(q, self.body, self.p) - lay.world(q, self.base, self.c)
        a = math.atan2(d[1], d[0]) - lay.theta(q, self.base) - self.a0
        return math.remainder(a, 2 * math.pi)

    def grad(self, lay, q):
        wb, jb = lay.world_jac(q, self.body, self.p)
        wc, jc = lay.world_jac(q, self.base, self.c)
        d = wb - wc
        g = (np.array([-d[1], d[0]]) / max(float(d @ d), 1e-24)) @ (jb - jc)
        if self.base != GROUND_INDEX:
            g[lay.base(self.base) + 2] -= 1.0
        return g


# --- constraints ---------------------------------------------------------------


class Constraint:
    rows: int = 1
    label: str = ""

    def residual(self, lay: Layout, q: np.ndarray, s: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def jacobian(self, lay: Layout, q: np.ndarray, s: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    #: ``curvature(lay, q, s, mu, out)`` adds sum_i mu_i * d2 r_i / dq2 to ``out``; a
    #: constraint without it is differentiated numerically (only the elastic solver asks).
    curvature = None


@dataclass
class Coincide(Constraint):
    """Two bodies share a point (a pin)."""

    a: int
    b: int
    p: np.ndarray
    label: str = ""
    rows: int = 2

    def residual(self, lay, q, s):
        return lay.world(q, self.a, self.p) - lay.world(q, self.b, self.p)

    def jacobian(self, lay, q, s):
        return lay.world_jac(q, self.a, self.p)[1] - lay.world_jac(q, self.b, self.p)[1]

    def curvature(self, lay, q, s, mu, out):
        # world() is linear in the displacement; its second derivative in theta is -R(theta) v.
        for body, sign in ((self.a, 1.0), (self.b, -1.0)):
            if body == GROUND_INDEX:
                continue
            k = lay.base(body) + 2
            out[k, k] -= sign * float(
                mu @ (lay.world(q, body, self.p) - lay.origins[body] - q[k - 2 : k])
            )


@dataclass
class Scalar(Constraint):
    """``scale * (sum coef_i * measure_i - F(source) - s[driver]) = 0``.

    One equation covers slides, gear and belt ratios, racks, screws, worms, cam
    laws, stepping functions and drivers.
    """

    terms: list[tuple[float, Measure]]
    scale: float = 1.0
    function: Callable[[float], tuple[float, float]] | None = None  # x -> (F, dF/dx)
    source: Measure | None = None
    driver: int | None = None
    label: str = ""
    rows: int = 1
    is_driver: bool = field(default=False)
    #: Contact: only ``residual >= 0`` is required, and the row pushes, never pulls.
    one_sided: bool = False

    def residual(self, lay, q, s):
        r = sum(c * m.value(lay, q) for c, m in self.terms)
        if self.function is not None:
            r -= self.function(self.source.value(lay, q))[0]
        if self.driver is not None:
            r -= s[self.driver]
        return np.array([self.scale * r])

    def jacobian(self, lay, q, s):
        g = np.zeros(lay.size)
        for c, m in self.terms:
            g += c * m.grad(lay, q)
        if self.function is not None:
            g -= self.function(self.source.value(lay, q))[1] * self.source.grad(lay, q)
        return (self.scale * g)[None, :]
