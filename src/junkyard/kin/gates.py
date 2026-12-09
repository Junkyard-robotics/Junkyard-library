"""Automatic gates (PRD 6.4). All blocking: a mechanism that fails one is not published.

A wrong mechanism written by an agent looks as convincing as a right one. The
gates are what stands between a plausible description and a published record:
each one is a property a correct mechanism must have, checked on every frame.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from junkyard import expr
from junkyard.kin import ratio as ratiolib
from junkyard.kin.simulate import SimResult

CLOSURE_TOLERANCE = 1e-8  # fraction of the mechanism size
CHECK_TOLERANCE_PERCENT = 0.5

GATES = ("mobility", "closure", "continuity", "cycle", "closed_form", "frame", "contact", "text")


@dataclass
class GateResult:
    gate: str
    passed: bool
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


def lookup(computed: dict, path: str):
    """Follow a dotted path such as ``outputs.slider_mm.stroke`` into the computed block.

    A number in the path indexes a list (``cams.0.max_lift_mm``). Keys that
    themselves contain a dot (``ratios.rack.slide.value``) are found by trying
    the longest key first.
    """
    parts = path.split(".")
    node = computed
    i = 0
    while i < len(parts):
        if isinstance(node, list):
            if not parts[i].isdigit() or int(parts[i]) >= len(node):
                raise KeyError(path)
            node = node[int(parts[i])]
            i += 1
            continue
        if not isinstance(node, dict):
            raise KeyError(path)
        for j in range(len(parts), i, -1):
            key = ".".join(parts[i:j])
            if key in node:
                node = node[key]
                i = j
                break
        else:
            raise KeyError(path)
    return node


def body_symmetry(result: SimResult, body_id: str) -> float | None:
    """Rotation, in radians, after which a body looks the same. ``None``: any rotation."""
    system = result.system
    body = next(b for b in system.description.bodies if b.id == body_id)
    orders: list[int] = []
    free = True
    for shape in body.all_shapes():
        kind = shape.kind
        if kind in ("disc", "pulley"):
            continue
        free = False
        if kind == "gear":
            orders.append(system.whole(shape.gear.teeth, "teeth"))
        elif kind == "ratchet":
            orders.append(system.whole(shape.ratchet.teeth, "teeth"))
        elif kind == "geneva" and shape.geneva.part == "wheel":
            info = next(g for g in system.genevas if g.joint_id == shape.geneva.joint)
            orders.append(info.geneva.slots)
        else:
            orders.append(1)
    if free and body.all_shapes():
        return None
    order = math.gcd(*orders) if orders else 1
    return 2 * math.pi / order


def mobility(result: SimResult) -> GateResult:
    system, sol = result.system, result.solution
    dof = system.record.dof
    drivers = len(system.drivers)
    if drivers != dof:
        return GateResult(
            "mobility",
            False,
            f"the record declares dof {dof} but the description drives {drivers} input(s)",
        )
    wrong = [k for k in range(sol.frames) if sol.mobility[k] != dof]
    if wrong:
        seen = sorted({int(sol.mobility[k]) for k in wrong})
        return GateResult(
            "mobility",
            False,
            f"the joints leave {seen} degree(s) of freedom on {len(wrong)} of {sol.frames} frames "
            f"(first at frame {wrong[0]}); the record declares {dof}",
        )
    extra = result.computed["redundant_constraints"]
    note = f"; {extra} redundant constraint(s) (overconstrained but mobile)" if extra else ""
    return GateResult("mobility", True, f"{dof} degree(s) of freedom on every frame{note}")


def closure(result: SimResult) -> GateResult:
    sol = result.solution
    worst = float(sol.residual.max())
    limit = CLOSURE_TOLERANCE * result.system.scale
    if worst > limit:
        return GateResult(
            "closure",
            False,
            f"largest joint error {worst:.3g} mm at frame {int(sol.residual.argmax())} (limit {limit:.3g} mm)",
        )
    return GateResult(
        "closure", True, f"largest joint error {worst:.2g} mm over {sol.frames} frames"
    )


def continuity(result: SimResult) -> GateResult:
    """No sudden change of direction between frames (a sign of a jump to another assembly)."""
    system, sol = result.system, result.solution
    stepping = bool(system.stateful) or any(j.type == "pawl" for j in system.description.joints)
    if stepping or len(system.programs) != 1:
        return GateResult(
            "continuity",
            True,
            "solved by continuation; direction test skipped for stepping or multi-input motion",
        )
    weights = np.ones(system.layout.size)
    for body in range(1, system.layout.n_bodies):
        weights[system.layout.base(body) + 2] = system.scale
    v = sol.velocity[: sol.frames + 1] * weights
    norms = np.linalg.norm(v, axis=1)
    worst, at = 1.0, 0
    for k in range(sol.frames):
        if norms[k] < 1e-12 or norms[k + 1] < 1e-12:
            continue
        cos = float(v[k] @ v[k + 1] / (norms[k] * norms[k + 1]))
        if result.system.programs[0].rotate is False and k + 1 == sol.frames // 2 + 1:
            continue  # the input itself reverses here
        if cos < worst:
            worst, at = cos, k
    if worst < 0.5:
        return GateResult(
            "continuity",
            False,
            f"the motion changes direction abruptly between frames {at} and {at + 1} (branch flip)",
        )
    return GateResult(
        "continuity", True, f"no jump between consecutive frames ({sol.halvings} step halvings)"
    )


def cycle(result: SimResult) -> GateResult:
    """The cycle closes: after one input cycle every body looks as it did at the start."""
    system, sol = result.system, result.solution
    lay = system.layout
    first, last = sol.q[0], sol.q[sol.frames]
    tol = 1e-6 * system.scale
    for body in range(1, lay.n_bodies):
        b = lay.base(body)
        body_id = system.body_ids[body]
        if max(abs(last[b] - first[b]), abs(last[b + 1] - first[b + 1])) > tol:
            return GateResult(
                "cycle",
                False,
                f"body '{body_id}' does not return to its starting position after one cycle",
            )
        turn = last[b + 2] - first[b + 2]
        sym = body_symmetry(result, body_id)
        if sym is None:
            continue
        off = abs((turn + sym / 2) % sym - sym / 2)
        if off > 1e-6:
            return GateResult(
                "cycle",
                False,
                f"body '{body_id}' turns {math.degrees(turn):.3f} deg per cycle, which does not bring it back onto itself "
                f"(it repeats every {math.degrees(sym):.3f} deg); change the input range so the loop is seamless",
            )
    for spin in system.spins:
        turn = last[lay.spin_index(spin.index)] - first[lay.spin_index(spin.index)]
        if abs((turn + math.pi) % (2 * math.pi) - math.pi) > 1e-6:
            return GateResult(
                "cycle",
                False,
                f"spin body '{system.body_ids[spin.body]}' does not complete whole turns per cycle",
            )
    for name, path in result.traces.items():
        if float(np.linalg.norm(path[sol.frames] - path[0])) > tol:
            return GateResult("cycle", False, f"traced path '{name}' is not closed")
    program = system.programs[0]
    what = (
        f"full {abs(program.hi - program.lo):g} deg rotation completed"
        if program.rotate
        else "there-and-back cycle completed"
    )
    return GateResult("cycle", True, f"{what}; every body and traced path closes")


def closed_form(result: SimResult) -> GateResult:
    """Computed values match the textbook formulas declared in the record, and exact ratios."""
    system = result.system
    notes = []
    for check in system.record.checks:
        try:
            got = lookup(result.computed, check.quantity)
        except KeyError:
            return GateResult(
                "closed_form",
                False,
                f"check names '{check.quantity}', which is not in the computed block",
            )
        if not isinstance(got, (int, float)) or isinstance(got, bool):
            return GateResult(
                "closed_form", False, f"check quantity '{check.quantity}' is not a number"
            )
        try:
            want = expr.number(check.formula, system.names)
        except expr.ExprError as exc:
            return GateResult("closed_form", False, f"check formula for '{check.quantity}': {exc}")
        scale = max(abs(want), 1e-12)
        error = 100 * abs(got - want) / scale
        if error > check.tolerance_percent:
            return GateResult(
                "closed_form",
                False,
                f"{check.quantity}: computed {got:.6g}, formula gives {want:.6g} ({error:.3g}% apart, limit {check.tolerance_percent}%)",
            )
        notes.append(f"{check.quantity} within {error:.2g}%")
    ratios = ratiolib.speed_ratios(system)
    if ratios:
        lay = system.layout
        sol = result.solution
        worst = 0.0
        for name, value in ratios.items():
            body, _, kind = name.partition(".")
            if body not in system.body_ids:
                continue
            index = system.index(body)
            if kind == "spin":
                spin = next((s for s in system.spins if s.body == index), None)
                if spin is None:
                    continue
                measured = sol.velocity[:, lay.spin_index(spin.index)]
            elif kind == "slide":
                b = lay.base(index)
                measured = np.hypot(sol.velocity[:, b], sol.velocity[:, b + 1])
            else:
                measured = sol.velocity[:, lay.base(index) + 2]
            want = abs(float(value))
            got = np.abs(measured[: sol.frames])
            error = (
                float(np.max(np.abs(got - want))) / max(want, 1e-12) * 100
                if want
                else float(np.max(got)) * 100
            )
            worst = max(worst, error)
            if error > CHECK_TOLERANCE_PERCENT:
                return GateResult(
                    "closed_form",
                    False,
                    f"speed of '{name}': exact train ratio {ratiolib.as_text(abs(value))}, simulation differs by {error:.3g}%",
                )
        notes.append(f"{len(ratios)} exact train ratio(s) within {worst:.2g}%")
    if not notes:
        return GateResult("closed_form", True, "no closed-form check declared for this mechanism")
    return GateResult("closed_form", True, "; ".join(notes))


def frame(
    result: SimResult,
    reference_box: np.ndarray,
    swept_box: np.ndarray,
    plate_box: np.ndarray | None,
) -> GateResult:
    """Nothing flies off: the swept motion stays in the plate frame."""
    if not np.all(np.isfinite(swept_box)):
        return GateResult("frame", False, "the motion contains non-finite positions")
    ref = float(max(reference_box[2] - reference_box[0], reference_box[3] - reference_box[1], 1e-9))
    swept = float(max(swept_box[2] - swept_box[0], swept_box[3] - swept_box[1]))
    if plate_box is not None:
        inside = (
            swept_box[0] >= plate_box[0] - 1e-6
            and swept_box[1] >= plate_box[1] - 1e-6
            and swept_box[2] <= plate_box[2] + 1e-6
            and swept_box[3] <= plate_box[3] + 1e-6
        )
        if not inside:
            return GateResult(
                "frame", False, "bodies leave the plate frame declared in the description"
            )
        return GateResult("frame", True, "bodies stay inside the declared plate frame")
    if swept > 8 * ref:
        return GateResult(
            "frame",
            False,
            f"the motion sweeps {swept:.0f} mm, more than 8 times the drawn size ({ref:.0f} mm)",
        )
    return GateResult("frame", True, f"swept extent {swept:.1f} mm fits the plate")


def contact(result: SimResult) -> GateResult:
    """Cam followers touch the synthesised cam profile on every frame."""
    system, sol = result.system, result.solution
    if not system.cams:
        return GateResult("contact", True, "no cam in this mechanism")
    lay = system.layout
    worst = 0.0
    for info in system.cams:
        outline = info.profile
        closed = np.vstack([outline, outline[:1]])
        seg_a, seg_b = closed[:-1], closed[1:]
        for k in range(sol.frames):
            q = sol.q[k]
            # Follower tip seen from the cam: undo the cam's rotation about its centre.
            centre = lay.world(q, info.cam, info.centre)
            tip = lay.world(q, info.follower, info.tip) - centre
            th = lay.theta(q, info.cam)
            c, s = math.cos(-th), math.sin(-th)
            local = np.array([c * tip[0] - s * tip[1], s * tip[0] + c * tip[1]])
            if info.kind == "flat":
                axis_world = lay.direction(q, info.carrier, info.axis)
                axis = np.array(
                    [c * axis_world[0] - s * axis_world[1], s * axis_world[0] + c * axis_world[1]]
                )
                gap = float(local @ axis) - float(np.max(outline @ axis))
            else:
                ab = seg_b - seg_a
                t = np.clip(
                    np.einsum("ij,ij->i", local - seg_a, ab)
                    / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-300),
                    0,
                    1,
                )
                nearest = seg_a + t[:, None] * ab
                gap = float(np.min(np.linalg.norm(nearest - local, axis=1))) - info.roller_radius
            worst = max(worst, abs(gap))
        limit = 0.005 * info.base_radius
        if worst > limit:
            return GateResult(
                "contact",
                False,
                f"cam '{info.joint_id}': follower is {worst:.3g} mm off the profile (limit {limit:.3g} mm)",
            )
    return GateResult(
        "contact", True, f"follower stays on the cam profile (largest gap {worst:.2g} mm)"
    )


def kinematic_gates(result: SimResult) -> list[GateResult]:
    """The gates that need only the solved motion."""
    return [
        mobility(result),
        closure(result),
        continuity(result),
        cycle(result),
        closed_form(result),
        contact(result),
    ]
