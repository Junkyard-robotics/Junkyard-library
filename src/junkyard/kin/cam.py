"""Disc cams: motion laws and profile synthesis (solver ``cam``).

A cam is designed backwards. The designer chooses how the follower should move
during one turn (rise, dwell, return), each stretch following a standard
*motion law*. The cam profile is then the shape that produces exactly that
motion; it is computed here, never drawn by hand.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

TWO_PI = 2 * math.pi


class CamError(ValueError):
    pass


def _law(name: str, u: float) -> tuple[float, float]:
    """Normalised displacement and its derivative for ``u`` in [0, 1]."""
    if name == "harmonic":
        return (1 - math.cos(math.pi * u)) / 2, math.pi * math.sin(math.pi * u) / 2
    if name == "cycloidal":
        return u - math.sin(TWO_PI * u) / TWO_PI, 1 - math.cos(TWO_PI * u)
    if name == "poly345":
        return 10 * u**3 - 15 * u**4 + 6 * u**5, 30 * u**2 - 60 * u**3 + 30 * u**4
    if name == "uniform":
        return u, 1.0
    raise CamError(f"unknown motion law {name!r}")


def law_value(name: str, u: float) -> tuple[float, float]:
    """Normalised displacement and its derivative of a named law, ``u`` clamped to [0, 1]."""
    return _law(name, min(1.0, max(0.0, u)))


@dataclass(frozen=True)
class Segment:
    start: float  # rad
    end: float  # rad
    lift0: float
    lift1: float
    law: str


@dataclass(frozen=True)
class MotionLaw:
    """Follower position as a periodic function of the cam angle."""

    segments: tuple[Segment, ...]

    @classmethod
    def build(cls, segments: list[tuple[float, str, float | None]]) -> MotionLaw:
        """``segments``: (until_deg, law, lift at the end or None for a dwell)."""
        out: list[Segment] = []
        start, lift = 0.0, 0.0
        for until_deg, law, target in segments:
            end = math.radians(until_deg)
            if end <= start:
                raise CamError("cam segments must have increasing 'until_deg'")
            if law == "dwell":
                if target is not None and abs(target - lift) > 1e-9:
                    raise CamError("a dwell segment cannot change the lift")
                target = lift
            elif target is None:
                raise CamError(f"a {law} segment needs a lift")
            out.append(Segment(start, end, lift, target, law))
            start, lift = end, target
        if abs(start - TWO_PI) > 1e-9:
            raise CamError("the last cam segment must end at 360 degrees")
        if abs(lift) > 1e-9:
            raise CamError("the follower must return to lift 0 at 360 degrees")
        return cls(tuple(out))

    def __call__(self, theta: float) -> tuple[float, float]:
        """Lift and d(lift)/d(theta) at cam angle ``theta`` (rad, any real value)."""
        t = theta % TWO_PI
        for seg in self.segments:
            if t <= seg.end or seg is self.segments[-1]:
                if seg.law == "dwell":
                    return seg.lift0, 0.0
                span = seg.end - seg.start
                f, df = _law(seg.law, (t - seg.start) / span)
                rise = seg.lift1 - seg.lift0
                return seg.lift0 + rise * f, rise * df / span
        raise AssertionError("unreachable")

    @property
    def max_lift(self) -> float:
        return max(max(s.lift0, s.lift1) for s in self.segments)


def _rot(points: np.ndarray, angle: np.ndarray) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return np.stack(
        [c * points[:, 0] - s * points[:, 1], s * points[:, 0] + c * points[:, 1]], axis=1
    )


def profile(
    law: MotionLaw,
    follower: str,
    tip0: np.ndarray,
    axis: np.ndarray,
    roller_radius: float = 0.0,
    samples: int = 720,
) -> np.ndarray:
    """Cam outline in the cam's own frame (centre at the origin, cam angle 0).

    ``tip0`` is the follower tip (knife edge, roller centre or middle of the
    flat face) relative to the cam centre when the lift is zero; ``axis`` is
    the unit direction of positive lift. Kinematic inversion: hold the cam
    still and carry the follower around it backwards.
    """
    theta = np.linspace(0.0, TWO_PI, samples, endpoint=False)
    lift = np.array([law(t)[0] for t in theta])
    dlift = np.array([law(t)[1] for t in theta])
    if follower == "flat":
        # Envelope of the face line x . n = h, with n the lift direction seen from the cam.
        h = float(tip0 @ axis) + lift
        perp = np.array([-axis[1], axis[0]])
        world = h[:, None] * axis[None, :] - dlift[:, None] * perp[None, :]
        return _rot(world, -theta)
    pitch = _rot(tip0[None, :] + lift[:, None] * axis[None, :], -theta)
    if follower == "knife" or roller_radius == 0:
        return pitch
    return _inside(pitch, roller_radius)


def _inside(pitch: np.ndarray, roller_radius: float) -> np.ndarray:
    """Roller: the profile is the pitch curve moved inwards by the roller radius."""
    tangent = np.roll(pitch, -1, axis=0) - np.roll(pitch, 1, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.stack([tangent[:, 1], -tangent[:, 0]], axis=1)
    area = 0.5 * float(
        np.sum(pitch[:, 0] * np.roll(pitch[:, 1], -1) - np.roll(pitch[:, 0], -1) * pitch[:, 1])
    )
    if area < 0:  # clockwise curve: the outward normal is on the other side
        normal = -normal
    return pitch - roller_radius * normal


def _swing(law: MotionLaw, tip0: np.ndarray, pivot0: np.ndarray, sign: float, theta: np.ndarray):
    """Roller centre of a swinging follower at each cam angle, relative to the cam centre."""
    phi = sign * np.array([law(float(t))[0] for t in theta])
    return pivot0[None, :] + _rot(np.repeat((tip0 - pivot0)[None, :], len(theta), axis=0), phi)


def profile_oscillating(
    law: MotionLaw,
    tip0: np.ndarray,
    pivot0: np.ndarray,
    sign: float,
    roller_radius: float = 0.0,
    samples: int = 720,
) -> np.ndarray:
    """Cam outline for a swinging (pivoted) knife or roller follower, in the cam's own frame.

    ``law`` gives the arm angle in radians; ``tip0`` and ``pivot0`` are the
    roller centre and the arm pivot relative to the cam centre at lift zero;
    ``sign`` is +1 when a counter-clockwise swing of the arm is a positive
    lift. Kinematic inversion as for ``profile``: the roller centre is carried
    backwards round the still cam (the pitch curve), and the profile is the
    inner envelope of the roller, one roller radius inside it.
    """
    theta = np.linspace(0.0, TWO_PI, samples, endpoint=False)
    pitch = _rot(_swing(law, tip0, pivot0, sign, theta), -theta)
    if roller_radius == 0:
        return pitch
    return _inside(pitch, roller_radius)


def pressure_angle_oscillating_deg(
    law: MotionLaw, tip0: np.ndarray, pivot0: np.ndarray, sign: float, samples: int = 720
) -> float:
    """Largest pressure angle of a swinging knife or roller follower.

    The pressure angle lies between the path of the roller centre (square to
    the arm) and the common normal at the contact. Seen from the cam, the
    roller centre moves along ``v = phi' perp(T - D) - perp(T - O)`` per radian
    of cam turn; the normal is square to ``v``, so ``sin(alpha) = |v . t| / |v|``
    with ``t`` the unit vector square to the arm.
    """
    theta = np.linspace(0.0, TWO_PI, samples, endpoint=False)
    tips = _swing(law, tip0, pivot0, sign, theta)
    worst = 0.0
    for t, tip in zip(theta, tips, strict=True):
        arm = tip - pivot0
        across = np.array([-arm[1], arm[0]])
        v = sign * law(float(t))[1] * across - np.array([-tip[1], tip[0]])
        speed = float(np.linalg.norm(v))
        if speed < 1e-12:
            return 90.0
        s = abs(float(v @ across)) / (speed * float(np.linalg.norm(across)))
        worst = max(worst, math.degrees(math.asin(min(1.0, s))))
    return worst


def min_curvature_radius(curve: np.ndarray) -> float:
    """Smallest radius of curvature of a closed curve (convex parts only)."""
    d1 = (np.roll(curve, -1, axis=0) - np.roll(curve, 1, axis=0)) / 2
    d2 = np.roll(curve, -1, axis=0) - 2 * curve + np.roll(curve, 1, axis=0)
    cross = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    speed = np.linalg.norm(d1, axis=1)
    orientation = np.sign(np.sum(cross))
    kappa = orientation * cross / np.maximum(speed, 1e-12) ** 3
    convex = kappa > 1e-9
    return float(1.0 / kappa[convex].max()) if convex.any() else math.inf


def pressure_angle_deg(
    law: MotionLaw, tip0: np.ndarray, axis: np.ndarray, samples: int = 720
) -> float:
    """Largest pressure angle of a translating knife or roller follower.

    The pressure angle lies between the follower's direction of travel and the
    common normal at the contact. For a follower offset by ``e`` from the cam
    centre, ``tan(alpha) = (ds/dtheta - e) / (sqrt(Rp^2 - e^2) + s)``.
    """
    perp = np.array([-axis[1], axis[0]])
    e = float(tip0 @ perp)
    d0 = float(tip0 @ axis)
    worst = 0.0
    for t in np.linspace(0.0, TWO_PI, samples, endpoint=False):
        s, ds = law(float(t))
        worst = max(worst, abs(math.degrees(math.atan2(ds + e, d0 + s))))
    return worst
