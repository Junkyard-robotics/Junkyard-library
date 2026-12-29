"""Exact speed ratios of gear, belt, rack, worm and screw trains (solver ``ratio``).

Every toothed or wrapped connection is one linear equation between speeds.
For two gears on a carrier, ``Na (wa - wc) + Nb (wb - wc) = 0`` (the Willis
equation; the sign flips for an internal gear). Collect the equations, set the
input speed to 1, and solve. Tooth counts are whole numbers, so the solution
is an exact fraction: a planetary set with a 20-tooth sun and a fixed 60-tooth
ring gives a carrier speed of exactly 1/4.

This module reads only the joint list. It knows nothing about the positions
the planar solver computes, which makes it an independent check on them.
"""

from __future__ import annotations

from fractions import Fraction

from junkyard.kin.system import System
from junkyard.models.description import GROUND


def _frac(value: float) -> Fraction:
    return Fraction(value).limit_denominator(10**9)


def speed_ratios(system: System) -> dict[str, Fraction] | None:
    """Speed of each body per unit speed of the first input.

    Keys are ``<body>`` for turning in the plate, ``<body>.spin`` for screws and
    worms (both in turns per input turn) and ``<body>.slide`` for travel in
    millimetres per input radian. Bodies whose speed the train does not fix
    (for example the bars of a linkage) are left out. Returns ``None`` when
    the mechanism has no ratio joints or the input is not a rotation.
    """
    if getattr(system, "spatial", False):
        return None  # bevel meshes are checked through the computed speeds
    desc = system.description
    ratio_types = {"gear_mesh", "belt", "belt_loop", "rack_mesh", "worm_mesh", "screw"}
    if not any(j.type in ratio_types for j in desc.joints) or not system.programs:
        return None
    if system.programs[0].unit != "deg":
        return None

    names: list[str] = []

    def var(name: str) -> int:
        if name not in names:
            names.append(name)
        return names.index(name)

    rows: list[dict[int, Fraction]] = []
    rhs: list[Fraction] = []

    def eq(terms: dict[str, Fraction], value: Fraction = Fraction(0)) -> None:
        row: dict[int, Fraction] = {}
        for name, coef in terms.items():
            if name == GROUND:
                continue
            row[var(name)] = row.get(var(name), Fraction(0)) + coef
        rows.append(row)
        rhs.append(value)

    spin_carrier = {j.between[1]: j.between[0] for j in desc.joints if j.type == "spin"}
    for joint in desc.joints:
        a, b = joint.between
        if joint.type == "gear_mesh":
            na, nb = (Fraction(system.whole(t, "teeth")) for t in joint.teeth)
            sign = -1 if joint.internal else 1
            eq({a: na, b: sign * nb, joint.carrier: -(na + sign * nb)})
        elif joint.type == "belt":
            ra, rb = (_frac(system.num(r)) for r in joint.radii_mm)
            sign = 1 if joint.crossed else -1
            eq({a: ra, b: sign * rb, joint.carrier: -(ra + sign * rb)})
        elif joint.type == "belt_loop":
            holders = {
                next(
                    (
                        other
                        for j in desc.joints
                        if j.type == "revolute" and j.at == p.at and p.body in j.between
                        for other in j.between
                        if other != p.body
                    ),
                    p.body,  # a clamp
                )
                for p in joint.pulleys
            }
            if len(holders) != 1:
                continue  # axles that move: no constant ratio
            (holder,) = holders
            rho = [
                _frac(system.num(p.radius_mm)) * (1 if p.side == "inside" else -1)
                for p in joint.pulleys
            ]
            bodies = [p.body for p in joint.pulleys]
            for k in range(len(bodies) - 1):
                eq({bodies[k]: -rho[k], bodies[k + 1]: rho[k + 1], holder: rho[k] - rho[k + 1]})
        elif joint.type in ("prismatic", "fixed", "spin"):
            eq({b: Fraction(1), a: Fraction(-1)})  # no relative turning in the plate
        elif joint.type == "worm_mesh":
            starts = Fraction(system.whole(joint.starts, "starts"))
            teeth = Fraction(system.whole(joint.teeth, "teeth"))
            eq({b: teeth, joint.carrier: -teeth, f"{a}.spin": -starts})  # sign: see system.py
        elif joint.type == "screw":
            lead = _frac(system.num(joint.lead_mm))
            eq({f"{b}.slide": Fraction(1), f"{a}.spin": -lead / _frac(6.283185307179586)})
        elif joint.type == "rack_mesh":
            radius = _frac(system.num(joint.module_mm)) * system.whole(joint.teeth, "teeth") / 2
            eq({f"{b}.slide": Fraction(1), a: -radius, joint.carrier: radius})

    driver = desc.drivers[0]
    joint = (
        desc.joints[driver.joint]
        if isinstance(driver.joint, int)
        else next(j for j in desc.joints if j.id == driver.joint)
    )
    if joint.type == "spin":
        eq({f"{joint.between[1]}.spin": Fraction(1)}, Fraction(1))
    elif joint.type == "revolute":
        eq({joint.between[1]: Fraction(1), joint.between[0]: Fraction(-1)}, Fraction(1))
    else:
        return None

    solved = _solve(rows, rhs, len(names))
    out = {}
    for name, value in solved.items():
        key = names[name]
        if key.split(".")[0] in spin_carrier and "." not in key:
            continue  # a spin body turns in the plate only with its carrier
        out[key] = value
    return out


def _solve(rows: list[dict[int, Fraction]], rhs: list[Fraction], n: int) -> dict[int, Fraction]:
    """Exact Gauss-Jordan elimination. Returns only the variables that are fully determined."""
    m = [[row.get(j, Fraction(0)) for j in range(n)] + [rhs[i]] for i, row in enumerate(rows)]
    pivots: list[tuple[int, int]] = []
    r = 0
    for col in range(n):
        pivot = next((i for i in range(r, len(m)) if m[i][col] != 0), None)
        if pivot is None:
            continue
        m[r], m[pivot] = m[pivot], m[r]
        lead = m[r][col]
        m[r] = [v / lead for v in m[r]]
        for i in range(len(m)):
            if i != r and m[i][col] != 0:
                factor = m[i][col]
                m[i] = [vi - factor * vr for vi, vr in zip(m[i], m[r], strict=True)]
        pivots.append((r, col))
        r += 1
        if r == len(m):
            break
    pivot_cols = {c for _, c in pivots}
    out = {}
    for row, col in pivots:
        if all(m[row][j] == 0 for j in range(n) if j != col and j not in pivot_cols):
            out[col] = m[row][n]
    return out


def as_text(value: Fraction) -> str:
    """``3/4`` for a fraction with small terms, else a decimal."""
    if value.denominator == 1:
        return str(value.numerator)
    if value.denominator <= 10000 and abs(value.numerator) <= 100000:
        return f"{value.numerator}/{value.denominator}"
    return f"{float(value):.6g}"
