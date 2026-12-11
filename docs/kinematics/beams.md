# Beams: the elastic solver

The planar solver moves rigid bodies so that every joint holds. A `beam`
joint adds a body that bends. This page states the model, its error, and the
choices the solver makes.

## Model

A beam of length L between `start` and `end` is cut into N equal pieces
(`segments`, 8 to 48, default 24), each of length l = L/N. Hinges sit at the
middles of the pieces, at s = (i - ½) l; between two hinges is a rigid hidden
body. The half pieces at the ends belong to the bodies the beam joins. Each
hinge is a rotational spring of stiffness k = EI/l, with E the modulus and
I = w t³/12 for width w and thickness t; its rest angle is the bend of the
stress-free shape there (straight, a cosine bow, a circular arc or a cubic).

The strip keeps its length: the elastica, with no stretching or shear. The
stored energy is ½ Σ k (φᵢ - φᵢ⁰)².

Error of the discretisation, small deflection: a cantilever pushed at its
tip is too soft by 1/(4N²) of its compliance (0.04 % at N = 24); a guided
beam (end moved sideways without turning) is too stiff by about 1/N²
(0.17 %). Peak strain is t/2 times the largest curvature; at a clamped end
the curvature is extrapolated from the first two hinges (1.5 κ₁ - 0.5 κ₂).

## Equilibrium

With q the coordinates of every body and r(q, s) = 0 the joints and the
inputs at input value s, the solver finds a stationary point of the energy
on the constraint set:

    ∇E(q) + J(q)ᵀ λ = 0,   r(q, s) = 0,

by Newton's method on these equations together (the KKT system), with the
curvature of the constraints, Σ λⱼ ∇²rⱼ, included (exact for coincident
points, by finite differences otherwise). The effort on each input is minus
its multiplier; the input stiffness comes from the same system linearised at
the reference pose.

**Stability.** After each converged step the solver looks at the energy's
second derivative on the motions the joints allow. If it has a negative
eigenvalue the pose is unstable: the solver nudges along that mode both ways,
descends to a stable pose (Newton with the stiffness shifted up, so that
every step lowers the energy), and keeps the stable pose of lower energy. When
no equilibrium exists near the last pose (a shape that ceases to exist), the
step fails as for a rigid mechanism.

## Contacts

A `profile` with `one_sided: true` is a contact: its row is active while the
pin presses on the profile and dropped while it would pull. An open contact
closes when its pin would cross the profile. The set of closed contacts is
updated after each converged solve until it settles, and committed with the
accepted step.

## What it leaves out

Stretching, shear and twisting of the strip; its mass (no dynamics); friction
at contacts; buckling out of the plane; creep and stress relaxation; the
strip's width in contact (contact is at a point of a body, not along the
strip).
