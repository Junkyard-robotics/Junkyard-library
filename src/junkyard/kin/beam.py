"""Slender beams that bend (solver ``beam``).

A beam is cut into ``n`` equal pieces of length ``l``. Each piece's bending
is gathered into a hinge at its middle, with a rotational spring of stiffness
``EI / l``: the midpoint rule for the bending energy ``1/2 EI kappa^2`` along
the beam. Between two hinges sits a rigid segment; the half-pieces at the two
ends belong to the bodies the beam is clamped to. The hinges do not stretch,
so the beam keeps its length (Euler's elastica, exact for large deflections
as ``n`` grows). For a cantilever with a tip load the tip deflection comes out
``1 - 1/(4 n^2)`` times the exact one: 0.1 % low with 16 hinges.

On every frame the solver finds the pose of least elastic energy that the
joints and the inputs allow. ``docs/kinematics/beams.md`` states the model and its error.

Units: mm, N, MPa (= N/mm^2); stiffness in N.mm/rad.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


class BeamError(ValueError):
    pass


@dataclass(frozen=True)
class BeamProps:
    length: float  # mm, along the reference curve
    thickness: float
    width: float
    modulus: float
    max_strain: float  # fraction
    segments: int

    @property
    def inertia(self) -> float:
        return self.width * self.thickness**3 / 12

    @property
    def ei(self) -> float:
        return self.modulus * self.inertia

    @property
    def piece(self) -> float:
        return self.length / self.segments

    @property
    def hinge_stiffness(self) -> float:
        """N.mm/rad of each hinge spring."""
        return self.ei / self.piece


def props(
    length: float,
    *,
    thickness: float,
    width: float,
    modulus: float,
    max_strain: float,
    segments: int,
) -> BeamProps:
    if min(thickness, width, modulus, max_strain, length) <= 0:
        raise BeamError("beam length, thickness, width, modulus and strain limit must be positive")
    if thickness > 0.25 * length:
        raise BeamError(
            f"a beam {thickness:g} mm thick and {length:g} mm long is not slender "
            "(thickness at most a quarter of the length)"
        )
    return BeamProps(length, thickness, width, modulus, max_strain, segments)


def reference_curve(
    start: np.ndarray,
    end: np.ndarray,
    rise: float = 0.0,
    samples: int = 4001,
    *,
    sweep: float | None = None,
    tangents: tuple[float, float] | None = None,
):
    """Dense points along the stress-free beam, and their arc length.

    Straight, or a cosine bow of height ``rise`` (to the left of start -> end),
    or a circular arc turning by ``sweep`` radians, or a cubic leaving start and
    reaching end in the directions ``tangents`` (radians).
    """
    d = end - start
    chord = float(np.linalg.norm(d))
    if chord < 1e-9:
        raise BeamError("a beam's start and end coincide")
    u = np.linspace(0.0, 1.0, samples)
    normal = np.array([-d[1], d[0]]) / chord
    if sweep is not None and abs(sweep) > 1e-12:
        if abs(sweep) >= 2 * np.pi - 1e-6:
            raise BeamError("an arc beam turns by less than a full circle")
        radius = chord / (2 * np.sin(abs(sweep) / 2))
        # The arc leaves start at sweep/2 clockwise of the chord when it turns anticlockwise.
        heading = np.arctan2(d[1], d[0]) - sweep / 2
        side = np.sign(sweep)
        centre = start + side * radius * np.array([-np.sin(heading), np.cos(heading)])
        a0 = np.arctan2(start[1] - centre[1], start[0] - centre[0])
        a = a0 + sweep * u
        pts = centre[None, :] + radius * np.stack([np.cos(a), np.sin(a)], axis=1)
    elif tangents is not None:
        t0 = np.array([np.cos(tangents[0]), np.sin(tangents[0])]) * chord
        t1 = np.array([np.cos(tangents[1]), np.sin(tangents[1])]) * chord
        h00, h10 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u
        h01, h11 = -2 * u**3 + 3 * u**2, u**3 - u**2
        pts = h00[:, None] * start + h10[:, None] * t0 + h01[:, None] * end + h11[:, None] * t1
    else:
        bow = rise * (1 - np.cos(2 * np.pi * u)) / 2
        pts = start[None, :] + u[:, None] * d[None, :] + bow[:, None] * normal[None, :]
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    return pts, np.concatenate([[0.0], np.cumsum(seg)])


def at_arc(pts: np.ndarray, arc: np.ndarray, s: float) -> np.ndarray:
    return np.array([np.interp(s, arc, pts[:, 0]), np.interp(s, arc, pts[:, 1])])


def hinge_points(start: np.ndarray, end: np.ndarray, rise: float, segments: int, **shape):
    """(length, hinge points (n, 2)) of a beam cut into ``segments`` pieces."""
    pts, arc = reference_curve(start, end, rise, **shape)
    length = float(arc[-1])
    piece = length / segments
    hinges = np.array([at_arc(pts, arc, (i + 0.5) * piece) for i in range(segments)])
    return length, hinges


def curvatures(angles: np.ndarray, piece: float, clamped_start: bool, clamped_end: bool):
    """Curvature at each hinge (1/mm) and at the two ends, from the hinge turns.

    The ends are extrapolated linearly from the two nearest hinges (exact when
    the bending moment varies linearly, as under end loads); a pinned end
    carries no moment.
    """
    k = np.asarray(angles) / piece
    start = 1.5 * k[0] - 0.5 * k[1] if clamped_start else 0.0
    end = 1.5 * k[-1] - 0.5 * k[-2] if clamped_end else 0.0
    return k, float(start), float(end)


def peak_strain(angles: np.ndarray, p: BeamProps, clamped_end: bool) -> float:
    """Largest surface strain along the beam (fraction)."""
    k, k0, k1 = curvatures(angles, p.piece, True, clamped_end)
    return float(max(np.max(np.abs(k)), abs(k0), abs(k1))) * p.thickness / 2


def cantilever_tip_stiffness(p: BeamProps) -> float:
    """N/mm of a straight cantilever pushed sideways at its free tip (small deflection)."""
    return 3 * p.ei / p.length**3


def guided_stiffness(p: BeamProps) -> float:
    """N/mm of a straight beam whose end moves sideways without turning (small deflection)."""
    return 12 * p.ei / p.length**3


def constant_curvature_tip(length: float, angle: float) -> tuple[float, float]:
    """Tip of an arc of ``length`` turning by ``angle`` rad: (along, across) the start direction."""
    if abs(angle) < 1e-12:
        return length, 0.0
    r = length / angle
    return r * math.sin(angle), r * (1 - math.cos(angle))
