"""Flexure hinges as pivots with a spring (solver ``flexure``).

A flexure hinge is a thin strip or neck that bends instead of sliding. For
motion purposes it behaves like a pin at a known place (the pseudo-rigid-body
model); what it adds is a restoring torque and a limit: bend it too far and
the material strain exceeds what it can take. Each model below gives the
rotational stiffness and the strain per radian from Euler-Bernoulli beam
theory. ``docs/kinematics/flexures.md`` derives every formula.

Units: mm, N, MPa (= N/mm^2); stiffness in N.mm/rad; angles in rad.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


class FlexureError(ValueError):
    pass


#: Pseudo-rigid-body constants of a fixed-guided beam (characteristic radius
#: factor and stiffness coefficient).
PRBM_GAMMA = 0.8517
PRBM_K_THETA = 2.65


@dataclass(frozen=True)
class FlexureProps:
    model: str
    stiffness_nmm_per_rad: float
    strain_per_rad: float  # peak surface strain per radian of hinge rotation (small angles)
    max_angle_rad: float  # rotation at which the strain limit is reached


def properties(
    model: str,
    *,
    thickness: float,
    width: float,
    modulus: float,
    max_strain: float,
    length: float | None = None,
    radius: float | None = None,
) -> FlexureProps:
    t, w, e = thickness, width, modulus
    if min(t, w, e, max_strain) <= 0:
        raise FlexureError("flexure thickness, width, modulus and strain limit must be positive")
    inertia = w * t**3 / 12
    if model == "notch_circular":
        if not radius or radius <= 0:
            raise FlexureError("a circular notch hinge needs radius_mm")
        # Paros-Weisbord thin-neck approximation (t << R).
        k = 2 * e * w * t**2.5 / (9 * math.pi * math.sqrt(radius))
        strain = 4 / (3 * math.pi) * math.sqrt(t / radius)
        return FlexureProps(model, k, strain, max_strain / strain)
    if not length or length <= 0:
        raise FlexureError(f"a {model} flexure needs length_mm")
    if model == "leaf":
        # Strip bent by a pure moment: constant curvature theta / L.
        k, strain = e * inertia / length, t / (2 * length)
    elif model == "cross_strip":
        # Two strips crossing at mid-length, each in nearly pure bending.
        k, strain = 2 * e * inertia / length, t / (2 * length)
    elif model == "cartwheel":
        # Four spokes of length L meeting at the centre: two pairs in series,
        # each spoke a beam whose tip turns without translating (4EI/L).
        k, strain = 4 * e * inertia / length, t / length
    elif model == "fixed_guided":
        # One of the two pseudo-rigid pivots of a fixed-guided beam of length L.
        k = 2 * PRBM_GAMMA * PRBM_K_THETA * e * inertia / length
        strain = 3 * t * PRBM_GAMMA / length  # per unit sin(theta)
        limit = max_strain / strain
        return FlexureProps(model, k, strain, math.asin(min(limit, 1.0)))
    else:
        raise FlexureError(f"unknown flexure model {model!r}")
    return FlexureProps(model, k, strain, max_strain / strain)
