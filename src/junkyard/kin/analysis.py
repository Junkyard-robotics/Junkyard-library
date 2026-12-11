"""Numbers computed from a solved motion (the ``computed`` block of every record).

Nothing here is typed by hand: every value is measured on the frames the
solver produced. Each number names its unit, either in its key or in a
``unit`` entry beside it (invariant J7). Unknown or not-applicable is ``None``.
"""

from __future__ import annotations

import math

import numpy as np

from junkyard.kin import beam as beamlib
from junkyard.kin import cam as camlib
from junkyard.kin import ratio as ratiolib
from junkyard.kin import signature as sig
from junkyard.kin.planar import Solution, input_stiffness
from junkyard.kin.system import System

DWELL_THRESHOLD = 0.02  # an output "dwells" while its speed is below 2% of its peak speed
SINGULAR_CONDITIONING = 1e-5


def _round(value: float, digits: int = 6) -> float:
    """Round to significant digits so the same motion always prints the same."""
    if value == 0 or not math.isfinite(value):
        return 0.0 if value == 0 else value
    return round(value, digits - 1 - math.floor(math.log10(abs(value))))


def _refine_extreme(x: np.ndarray, y: np.ndarray, k: int, cyclic: bool) -> tuple[float, float]:
    """Parabola through the sample at ``k`` and its neighbours: (x, y) of the turning point."""
    n = len(y)
    if cyclic:
        i0, i2 = (k - 1) % n, (k + 1) % n
        step = x[1] - x[0]
        x0, x1, x2 = x[k] - step, x[k], x[k] + step
    else:
        if k == 0 or k == n - 1:
            return float(x[k]), float(y[k])
        i0, i2 = k - 1, k + 1
        x0, x1, x2 = x[i0], x[k], x[i2]
    y0, y1, y2 = y[i0], y[k], y[i2]
    denom = (x0 - x1) * (x0 - x2) * (x1 - x2)
    if abs(denom) < 1e-300:
        return float(x1), float(y1)
    a = (x2 * (y1 - y0) + x1 * (y0 - y2) + x0 * (y2 - y1)) / denom
    b = (x2 * x2 * (y0 - y1) + x1 * x1 * (y2 - y0) + x0 * x0 * (y1 - y2)) / denom
    if abs(a) < 1e-300:
        return float(x1), float(y1)
    xv = -b / (2 * a)
    if not min(x0, x2) <= xv <= max(x0, x2):
        return float(x1), float(y1)
    c = y1 - a * x1 * x1 - b * x1
    return float(xv), float(a * xv * xv + b * xv + c)


def _rest_start(y: np.ndarray, k: int, span: float, periodic: bool) -> int | None:
    """Index where the run of samples equal to ``y[k]`` begins, if that run is a rest.

    A rest is three or more consecutive samples within a millionth of the
    stroke of the extreme. Returns ``None`` for an ordinary turning point.
    """
    n = len(y)
    tol = 1e-6 * span if span > 0 else 0.0
    if span <= 0:
        return None
    start = k
    count = 1
    while count < n:
        prev = start - 1
        if prev < 0:
            if not periodic:
                break
            prev %= n
        if abs(y[prev] - y[k]) > tol:
            break
        start, count = prev, count + 1
    end = k
    while count < n:
        nxt = end + 1
        if nxt >= n:
            if not periodic:
                break
            nxt %= n
        if abs(y[nxt] - y[k]) > tol:
            break
        end, count = nxt, count + 1
    return start if count >= 3 else None


def _rest_share(moving: np.ndarray, wraps: bool) -> float:
    """Share of frames spent in rests of three frames or more.

    A plain reversal is slow for a frame or two; that is not a dwell.
    """
    still = ~np.asarray(moving, dtype=bool)
    n = len(still)
    if still.all():
        return 1.0
    if wraps:  # start counting just after a moving frame, so no rest is cut in two
        still = np.roll(still, -int(np.argmin(still)))
    total = run = 0
    for flag in [*still, False]:
        if flag:
            run += 1
        else:
            total += run if run >= 3 else 0
            run = 0
    return total / n


def output_series(system: System, solution: Solution) -> dict[str, np.ndarray]:
    """Value of every output on every frame. Directions are unwrapped so they never jump by 360."""
    series = {}
    for spec, fn in system.outputs:
        values = np.array([fn(q) for q in solution.q])
        if spec.kind == "direction" or (spec.kind == "joint" and spec.name.endswith("_deg")):
            values = np.degrees(np.unwrap(np.radians(values)))
        series[spec.name] = values
    return series


def output_velocity(system: System, solution: Solution, index: int) -> np.ndarray | None:
    """d(output) / d(input 0) on every frame, in output units per input unit. Exact, from the Jacobian."""
    if len(system.programs) != 1:
        return None
    spec, fn = system.outputs[index]
    program = system.programs[0]
    out = np.zeros(len(solution.q))
    eps = 1e-6
    for k, q in enumerate(solution.q):
        v = solution.velocity[k]
        if spec.kind == "direction" or (spec.kind == "joint" and spec.name.endswith("_deg")):
            a, b = fn(q + eps * v), fn(q - eps * v)
            diff = (a - b + 180.0) % 360.0 - 180.0
        else:
            diff = fn(q + eps * v) - fn(q - eps * v)
        out[k] = diff / (2 * eps)
    # velocity is per internal input unit (rad or mm); convert to per user unit.
    return out * (math.pi / 180.0 if program.unit == "deg" else 1.0)


def trace_series(system: System, solution: Solution) -> dict[str, np.ndarray]:
    return {
        name: np.array([system.layout.world(q, body, p) for q in solution.q])
        for name, body, p in system.traces
    }


def _grashof(lengths: dict[str, float]) -> dict:
    ground, crank, coupler, rocker = (lengths[k] for k in ("ground", "input", "coupler", "output"))
    ordered = sorted([ground, crank, coupler, rocker])
    s, l, p, q = ordered[0], ordered[3], ordered[1], ordered[2]  # noqa: E741 (textbook symbols)
    margin = (p + q) - (s + l)
    if abs(margin) < 1e-9 * l:
        kind = "change_point"
    elif margin < 0:
        kind = "triple_rocker"
    elif s == ground:
        kind = "double_crank"
    elif s == crank:
        kind = "crank_rocker"
    elif s == rocker:
        kind = "rocker_crank"
    else:
        kind = "double_rocker"
    return {"class": kind, "grashof_margin_mm": _round(margin), "is_grashof": margin >= 0}


def compute(
    system: System, solution: Solution, series: dict[str, np.ndarray], traces: dict[str, np.ndarray]
) -> dict:
    program = system.programs[0]
    frames = solution.frames
    inputs = solution.inputs[:, 0]
    cyclic = program.rotate
    mobility = int(np.bincount(solution.mobility).argmax())
    computed: dict = {
        "mobility": mobility,
        "grubler_count": system.grubler,
        "redundant_constraints": mobility - system.grubler,
        "cycle": {
            "input": program.name,
            "unit": program.unit,
            "from": _round(program.lo),
            "to": _round(program.hi),
            "mode": "rotate" if program.rotate else "there_and_back",
            "frames": frames,
        },
    }
    if program.wave == "keyframes":
        computed["cycle"]["wave"] = "keyframes"
    if len(system.programs) > 1:
        computed["cycle"]["other_inputs"] = [
            {"input": p.name, "unit": p.unit, "from": _round(p.lo), "to": _round(p.hi)}
            | ({"wave": "keyframes"} if p.wave == "keyframes" else {})
            for p in system.programs[1:]
        ]

    outputs: dict = {}
    rests: dict[str, bool] = {}
    primary = None
    half = frames // 2 if not cyclic else frames
    # A plain there-and-back input retraces its outward half, so that half says
    # everything. A sine input, several strokes per cycle or a second input do
    # not: their extremes can fall anywhere in the cycle.
    mirrored = (
        not cyclic
        and program.wave == "linear"
        and program.cycles == 1
        and len(system.programs) == 1
        and not any(j.type in ("ratchet", "pawl") for j in system.description.joints)
    )
    # Contacts that open and close on beams make kinks (a pawl dropping off a
    # tooth): a parabola through three samples would overshoot them.
    smooth = not (system.elastic and system.nonsmooth)
    for n, (spec, _) in enumerate(system.outputs):
        y = series[spec.name]
        unit = "deg" if spec.name.endswith("_deg") else "mm"
        # For a there-and-back input only the outward half is a function of the input.
        # An output that does not return to its start after a turning input (a gear
        # that keeps turning) is not periodic: its extremes are its end values.
        periodic = cyclic and abs(float(y[frames] - y[0])) < 1e-9
        if periodic:
            xs, ys = inputs[:frames], y[:frames]
        elif cyclic:
            xs, ys = inputs[: frames + 1], y[: frames + 1]
        elif mirrored:
            xs, ys = inputs[: half + 1], y[: half + 1]
        else:
            xs, ys = inputs[: frames + 1], y[: frames + 1]
        kmin, kmax = int(np.argmin(ys)), int(np.argmax(ys))
        # An output that rests at an extreme (a cam dwell, a Geneva wheel between
        # steps) has no turning point there: report where the rest begins.
        span = float(ys[kmax] - ys[kmin])
        rest_min = _rest_start(ys, kmin, span, periodic)
        rest_max = _rest_start(ys, kmax, span, periodic)
        if rest_min is not None:
            at_min, vmin = float(xs[rest_min]), float(ys[kmin])
        elif smooth and (cyclic or mirrored):
            at_min, vmin = _refine_extreme(xs, ys, kmin, periodic)
        else:
            at_min, vmin = float(xs[kmin]), float(ys[kmin])
        if rest_max is not None:
            at_max, vmax = float(xs[rest_max]), float(ys[kmax])
        elif smooth and (cyclic or mirrored):
            at_max, vmax = _refine_extreme(xs, ys, kmax, periodic)
        else:
            at_max, vmax = float(xs[kmax]), float(ys[kmax])
        rests[spec.name] = rest_min is not None or rest_max is not None
        entry: dict = {
            "unit": unit,
            "min": _round(vmin),
            "max": _round(vmax),
            "stroke": _round(vmax - vmin),
            "at_min": _round(at_min % 360.0 if periodic else at_min),
            "at_max": _round(at_max % 360.0 if periodic else at_max),
            "net_per_cycle": _round(float(y[frames] - y[0]))
            if abs(y[frames] - y[0]) > 1e-6
            else 0.0,
        }
        if program.wave == "keyframes":
            # A keyframed input passes the same value several times: say when, not only where.
            first_min = rest_min if rest_min is not None else kmin
            first_max = rest_max if rest_max is not None else kmax
            # The last frame is the same instant as the first: report it as 0 %, not 100 %.
            entry["at_min_cycle_percent"] = _round(100.0 * (first_min % frames) / frames)
            entry["at_max_cycle_percent"] = _round(100.0 * (first_max % frames) / frames)
        vel = output_velocity(system, solution, n)
        if vel is not None:
            v = vel[:frames] if cyclic or not mirrored else vel[: half + 1]
            entry["velocity_ratio"] = {
                "unit": f"{unit}/{program.unit}",
                "min": _round(float(v.min())),
                "max": _round(float(v.max())),
                "start": _round(float(vel[0])),
                "mean": _round(float((y[frames] - y[0]) / (inputs[frames] - inputs[0])))
                if cyclic
                else _round(float((ys[-1] - ys[0]) / (xs[-1] - xs[0])))
                if abs(xs[-1] - xs[0]) > 1e-12
                else None,
            }
            peak = float(np.max(np.abs(v)))
            if mirrored or cyclic:
                moving = np.abs(v) >= DWELL_THRESHOLD * peak
            else:
                # Steps and one-way drives are not a function of the input:
                # count the frames in which the output actually changes.
                change = np.abs(np.diff(y[: frames + 1]))
                if program.wave == "keyframes":
                    # The input itself stops and starts smoothly; only a true
                    # standstill of the output counts as a rest.
                    moving = change > 1e-6 * float(np.ptp(y[: frames + 1]))
                else:
                    moving = change >= DWELL_THRESHOLD * float(change.max(initial=0.0))
                moving = moving if change.max(initial=0.0) > 1e-12 else np.zeros(1, dtype=bool)
            entry["dwell_fraction"] = _round(_rest_share(moving, cyclic)) if peak > 1e-12 else 1.0
            if unit == program.unit:
                slowest = float(np.min(np.abs(v)))
                # Where the output reverses or rests, the ideal advantage has no upper bound.
                stops = slowest <= 1e-9 * max(peak, 1e-12) or (v.min() < 0 < v.max())
                entry["mechanical_advantage"] = {
                    "unit": "ratio",
                    "min": _round(1.0 / peak) if peak > 1e-12 else None,
                    "max": None if stops else _round(1.0 / slowest),
                    "note": "ideal, without friction; max is null where the output stops while the input moves",
                }
        outputs[spec.name] = entry
    computed["outputs"] = outputs
    if system.outputs:
        primary = next(
            (spec.name for spec, _ in system.outputs if spec.primary), system.outputs[0][0].name
        )
        computed["primary_output"] = primary
        entry = outputs[primary]
        reciprocates = cyclic and abs(entry["net_per_cycle"]) < 1e-6 and entry["stroke"] > 1e-9
        # With a rest at either end there is no single reversal position, so no
        # forward-to-return time ratio and no dead point are reported.
        if reciprocates and not rests[primary]:
            forward = (entry["at_max"] - entry["at_min"]) % 360.0
            back = 360.0 - forward
            if min(forward, back) > 1e-9:
                computed["quick_return_ratio"] = _round(max(forward, back) / min(forward, back))
            computed["dead_points"] = {
                "unit": program.unit,
                "at": sorted([entry["at_min"], entry["at_max"]]),
                "note": "input positions where the primary output reverses; it cannot drive the input from here",
            }

    singular = [
        float(inputs[k]) for k in range(frames) if solution.conditioning[k] < SINGULAR_CONDITIONING
    ]
    computed["singular_inputs"] = {"unit": program.unit, "at": [_round(v) for v in singular]}

    fb = system.description.analysis.four_bar
    if fb is not None:
        pts = {
            k: system.point(getattr(fb, k))
            for k in ("input_pivot", "input_pin", "output_pin", "output_pivot")
        }
        lengths = {
            "ground": float(np.linalg.norm(pts["output_pivot"] - pts["input_pivot"])),
            "input": float(np.linalg.norm(pts["input_pin"] - pts["input_pivot"])),
            "coupler": float(np.linalg.norm(pts["output_pin"] - pts["input_pin"])),
            "output": float(np.linalg.norm(pts["output_pin"] - pts["output_pivot"])),
        }
        computed["four_bar"] = _grashof(lengths) | {
            f"{k}_mm": _round(v) for k, v in lengths.items()
        }
        computed["transmission_angle_deg"] = _transmission(system, solution, fb, frames)

    ratios = ratiolib.speed_ratios(system)
    if ratios:
        # Magnitudes, with the sense of turning given separately for bodies that
        # turn in the plate (not for screw spin or slides, which have no common sense).
        # A worm and its wheel turn about crossing axes: "same way" has no meaning there.
        crossed_axes = any(j.type == "worm_mesh" for j in system.description.joints)
        computed["ratios"] = {
            name: {"exact": ratiolib.as_text(abs(value)), "value": _round(abs(float(value)))}
            | (
                {}
                if "." in name or crossed_axes
                else {"direction": "same" if value > 0 else "opposite"}
            )
            for name, value in sorted(ratios.items())
            if value != 0
        }

    if system.cams:
        computed["cams"] = [_cam(info, solution, frames, cyclic) for info in system.cams]
    if system.genevas:
        computed["genevas"] = [
            {
                "joint": info.joint_id,
                "slots": info.geneva.slots,
                "step_deg": _round(math.degrees(info.geneva.step)),
                "motion_fraction": _round(2 * info.geneva.engagement_half_angle / (2 * math.pi)),
                "wheel_radius_mm": _round(info.geneva.wheel_radius),
            }
            for info in system.genevas
        ]
    if system.flexures:
        computed["flexures"] = _flexures(system, solution, frames, program)
    if system.elastic:
        computed["elastic"] = _elastic(system, solution, frames, program)

    if traces:
        computed["traces"] = {
            name: sig.path_stats(path[: frames + 1])
            | {"closed": bool(np.linalg.norm(path[frames] - path[0]) < 1e-6 * system.scale)}
            for name, path in traces.items()
        }
    return computed


def _cam(info, solution: Solution, frames: int, cyclic: bool) -> dict:
    if info.motion == "oscillating":
        tip0, pivot0 = info.tip - info.centre, info.pivot - info.centre
        radius = np.linalg.norm(info.profile, axis=1)
        entry = {
            "joint": info.joint_id,
            "follower": info.kind,
            "motion": "oscillating",
            "max_lift_deg": _round(math.degrees(info.law.max_lift)),
            "base_radius_mm": _round(info.base_radius),
            "arm_mm": _round(float(np.linalg.norm(info.tip - info.pivot))),
            "profile_radius_min_mm": _round(float(radius.min())),
            "profile_radius_max_mm": _round(float(radius.max())),
            "pitch_curve_min_radius_mm": _round(info.pitch_min_radius)
            if math.isfinite(info.pitch_min_radius)
            else None,
            "pressure_angle_max_deg": _round(
                camlib.pressure_angle_oscillating_deg(info.law, tip0, pivot0, info.sign)
            ),
        }
    else:
        entry = {
            "joint": info.joint_id,
            "follower": info.kind,
            "max_lift_mm": _round(info.law.max_lift),
            "base_radius_mm": _round(info.base_radius),
            "pressure_angle_max_deg": None
            if info.kind == "flat"
            else _round(camlib.pressure_angle_deg(info.law, info.tip - info.centre, info.axis)),
        }
    if cyclic and info.measure is not None:
        # Share of the turn in which the follower stands still: frame steps over
        # which its position does not change.
        lay = solution.system.layout
        y = np.array([info.measure.value(lay, q) for q in solution.q[: frames + 1]])
        span = float(y.max() - y.min())
        still = np.abs(np.diff(y)) <= 1e-6 * span if span > 0 else np.ones(frames, dtype=bool)
        entry["dwell_fraction"] = _round(float(np.count_nonzero(still)) / frames)
    return entry


def _transmission(system: System, solution: Solution, fb, frames: int) -> dict:
    """Angle between coupler and output bar at their common pin, folded to 0-90 degrees."""
    desc = system.description
    coupler = out = None
    for joint in desc.joints:
        if joint.type in ("revolute", "flexure") and joint.at == fb.output_pin:
            bodies = [system.index(b) for b in joint.between]
            for other in desc.joints:
                if other.type in ("revolute", "flexure") and other.at == fb.output_pivot:
                    out = next(
                        (b for b in bodies if b in [system.index(x) for x in other.between]), out
                    )
            coupler = next((b for b in bodies if b != out), None)
    if coupler is None or out is None:
        return {"min": None, "max": None}
    b_pt, c_pt, d_pt = (
        system.point(getattr(fb, k)) for k in ("input_pin", "output_pin", "output_pivot")
    )
    angles = []
    for k in range(frames):
        c = solution.world(k, out, c_pt)
        v1 = solution.world(k, coupler, b_pt) - c
        v2 = solution.world(k, out, d_pt) - c
        ang = math.degrees(math.atan2(abs(v1[0] * v2[1] - v1[1] * v2[0]), float(v1 @ v2)))
        angles.append(min(ang, 180.0 - ang))
    return {
        "min": _round(min(angles)),
        "max": _round(max(angles)),
        "note": "acute angle between coupler and output bar; force passes best near 90 and poorly below about 40",
    }


def _flexures(system: System, solution: Solution, frames: int, program) -> dict:
    lay = system.layout
    hinges = []
    energy = np.zeros(frames + 1)
    for info in system.flexures:
        angle = np.array([info.measure.value(lay, q) for q in solution.q])
        energy += 0.5 * info.props.stiffness_nmm_per_rad * angle**2
        peak = float(np.max(np.abs(angle)))
        factor = math.sin(peak) if info.props.model == "fixed_guided" else peak
        hinges.append(
            {
                "joint": info.label,
                "model": info.props.model,
                "stiffness_nmm_per_rad": _round(info.props.stiffness_nmm_per_rad),
                "max_angle_deg": _round(math.degrees(info.props.max_angle_rad)),
                "peak_angle_deg": _round(math.degrees(peak)),
                "peak_strain_percent": _round(100 * info.props.strain_per_rad * factor),
            }
        )
    half = frames // 2
    x = program.to_internal(solution.inputs[: half + 1, 0])
    # dE/dx = (dE/dk) / (dx/dk), frame by frame; where the input stands still
    # (the turn of a sine) the ratio is undefined and left out.
    effort = np.zeros(half + 1)
    steps = np.diff(x)
    if len(set(np.round(x, 12))) > 2 and (np.all(steps > 0) or np.all(steps < 0)):
        effort = np.gradient(energy[: half + 1], x, edge_order=2)
    elif len(set(np.round(x, 12))) > 2:
        de = np.gradient(energy[: half + 1])
        dx = np.gradient(x)
        moving = np.abs(dx) > 1e-9 * max(1.0, float(np.max(np.abs(x))))
        effort[moving] = de[moving] / dx[moving]
    unit = "nmm" if program.unit == "deg" else "n"
    return {
        "hinges": hinges,
        "peak_energy_nmm": _round(float(energy.max())),
        f"peak_input_effort_{unit}": _round(float(np.max(np.abs(effort)))),
        "note": "small-strain beam theory with the pseudo-rigid-body model; effort is the input "
        + ("torque" if unit == "nmm" else "force")
        + " needed to hold the pose",
    }


def _elastic(system: System, solution: Solution, frames: int, program) -> dict:
    lay = system.layout
    beams = []
    for info in system.beams:
        p = info.props
        turns = np.array([[m.value(lay, q) for m in info.springs] for q in solution.q])
        strain = np.array(
            [beamlib.peak_strain(row, p, not info.pinned) for row in turns[: frames + 1]]
        )
        peak = float(strain.max())
        beams.append(
            {
                "joint": info.label,
                "length_mm": _round(p.length),
                "thickness_mm": _round(p.thickness),
                "bending_stiffness_nmm2": _round(p.ei),
                "hinges_count": p.segments,
                "peak_strain_percent": _round(100 * peak),
                "strain_limit_percent": _round(100 * p.max_strain),
                "strain_use_percent": _round(100 * peak / p.max_strain),
                "peak_stress_mpa": _round(peak * p.modulus),
            }
        )
    unit = "nmm" if program.unit == "deg" else "n"
    per = "nmm_per_rad" if program.unit == "deg" else "n_per_mm"
    effort = solution.effort[: frames + 1, 0]
    stiffness = input_stiffness(system, np.zeros(lay.size), np.zeros(len(system.drivers)))
    # With no spring resisting the input at rest (a contact still open), the value
    # is rounding noise around zero: report zero.
    hinges = sum(info.props.hinge_stiffness for info in system.beams)
    reference = hinges if program.unit == "deg" else hinges / system.scale**2
    if abs(stiffness) < 1e-9 * reference:
        stiffness = 0.0
    return {
        "beams": beams,
        "peak_energy_nmm": _round(float(solution.energy.max())),
        f"input_effort_{unit}": {
            "min": _round(float(effort.min())),
            "max": _round(float(effort.max())),
            "at_min": _round(float(solution.inputs[int(effort.argmin()), 0])),
            "at_max": _round(float(solution.inputs[int(effort.argmax()), 0])),
        },
        f"peak_input_effort_{unit}": _round(float(np.max(np.abs(effort)))),
        f"input_stiffness_{per}": _round(stiffness),
        "strain_within_limit": bool(all(b["strain_use_percent"] <= 100 for b in beams)),
        "note": "least elastic energy on every frame (large deflections, Euler-Bernoulli beams, "
        "no friction, no inertia); effort is the "
        + ("torque" if unit == "nmm" else "force")
        + " the input needs to hold each pose; stiffness is at the reference pose",
    }


def motion_signature(
    system: System, series: dict[str, np.ndarray], traces: dict[str, np.ndarray], frames: int
) -> dict:
    record = system.record
    out: dict = {
        "input": record.input_motion,
        "output": record.output_motion,
        "paths": {},
        "profiles": {},
    }
    for name, path in traces.items():
        out["paths"][name] = sig.path_descriptor(path[: frames + 1])
    # An output that only repeats what a driver does describes the input, not the mechanism.
    driven = {program.name for program in system.programs}
    for name, values in series.items():
        if name in driven:
            continue
        v = values[:frames]
        out["profiles"][name] = sig.profile_descriptor(
            v - np.linspace(0, values[frames] - values[0], frames, endpoint=False)
        )
    return out
