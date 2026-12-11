"""Turn a description and a set of parameter values into equations.

``compile_system`` evaluates the points, lays out the coordinates and writes
one or more constraint equations per joint. The result is everything the
solver needs and everything the renderer needs to know about the geometry.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from junkyard import expr
from junkyard.kin import beam as beamlib
from junkyard.kin import belt as beltlib
from junkyard.kin import cam as camlib
from junkyard.kin import contact as contactlib
from junkyard.kin import event as eventlib
from junkyard.kin import flexure as flexlib
from junkyard.kin.constraints import (
    GROUND_INDEX,
    Bearing,
    Coincide,
    Constraint,
    Layout,
    Measure,
    Proj,
    Radius,
    Rot,
    Scalar,
    SpinTurn,
)
from junkyard.models.description import GROUND, Description, Driver, Output
from junkyard.models.mechanism import MechanismRecord

FRAMES = 120


class CompileError(ValueError):
    """The description cannot be turned into a mechanism (bad geometry or references)."""


@dataclass
class DriverProgram:
    """How one input moves over the cycle. Values are in the user's unit (deg or mm)."""

    name: str
    unit: str
    lo: float
    hi: float
    rotate: bool  # True: round and round; False: there and back
    wave: str = "linear"
    phase_deg: float = 0.0
    cycles: int = 1
    auto: bool = False
    keyframes: tuple[tuple[float, float], ...] = ()  # (fraction of cycle, fraction of range)
    ease: str = "cycloidal"

    def values(self, frames: int = FRAMES) -> np.ndarray:
        """``frames + 1`` input values; the last closes the cycle."""
        k = np.arange(frames + 1) / frames
        if self.rotate:
            return self.lo + (self.hi - self.lo) * k
        if self.wave == "sine":
            mid, amp = (self.lo + self.hi) / 2, (self.hi - self.lo) / 2
            return mid + amp * np.sin(2 * np.pi * self.cycles * k + math.radians(self.phase_deg))
        if self.wave == "keyframes":
            t = (k * self.cycles) % 1.0
            t[-1] = 0.0
            return self.lo + (self.hi - self.lo) * np.array([self.keyed(float(x))[0] for x in t])
        tri = 1 - np.abs(1 - 2 * ((k * self.cycles) % 1.0))
        tri[-1] = 0.0
        return self.lo + (self.hi - self.lo) * tri

    def keyed(self, t: float) -> tuple[float, float]:
        """Fraction of the range, and its rate per cycle, at cycle fraction ``t`` in [0, 1].

        Neighbouring keyframes are joined by a cam law that starts and ends at
        rest, so the speed is continuous and zero at every keyframe.
        """
        for (t0, f0), (t1, f1) in pairwise(self.keyframes):
            if t <= t1:
                if f0 == f1:
                    return f0, 0.0
                f, df = camlib.law_value(self.ease, (t - t0) / (t1 - t0))
                return f0 + (f1 - f0) * f, (f1 - f0) * df / (t1 - t0)
        return self.keyframes[-1][1], 0.0

    def to_internal(self, value):
        return np.radians(value) if self.unit == "deg" else value


@dataclass
class SpinInfo:
    body: int
    carrier: int
    start: np.ndarray
    end: np.ndarray
    index: int


@dataclass
class FlexureInfo:
    joint: int
    label: str
    a: int
    b: int
    at: np.ndarray
    props: flexlib.FlexureProps
    strips: list[tuple[np.ndarray, np.ndarray]]
    measure: Measure


@dataclass
class CamInfo:
    joint_id: str
    cam: int
    follower: int
    carrier: int
    centre: np.ndarray
    tip: np.ndarray
    axis: np.ndarray
    kind: str
    roller_radius: float
    base_radius: float
    law: camlib.MotionLaw
    profile: np.ndarray  # cam frame, relative to the centre
    motion: str = "translating"  # translating | oscillating
    pivot: np.ndarray | None = None  # arm pivot of an oscillating follower
    sign: float = 1.0  # +1: a counter-clockwise swing of the arm is a positive lift
    measure: Measure | None = None  # follower position: travel in mm, or swing in radians
    pitch_min_radius: float = math.inf  # tightest convex curve of the pitch curve, mm


@dataclass
class BarrelInfo:
    joint_id: str
    spin: int  # index in System.spins
    follower: int
    law: camlib.MotionLaw


@dataclass
class GenevaInfo:
    joint_id: str
    driver: int
    wheel: int
    driver_centre: np.ndarray
    wheel_centre: np.ndarray
    pin: np.ndarray
    geneva: eventlib.Geneva
    alpha0: float


@dataclass
class MeshInfo:
    """A pair of toothed shapes that must be drawn in phase."""

    kind: str  # gear | rack
    a: int
    b: int
    centre_a: np.ndarray
    centre_b: np.ndarray | None
    teeth_a: int
    teeth_b: int | None
    internal: bool = False
    line: tuple[np.ndarray, np.ndarray] | None = None


@dataclass
class BeltInfo:
    a: int
    b: int
    centre_a: np.ndarray
    centre_b: np.ndarray
    radius_a: float
    radius_b: float
    crossed: bool
    style: str
    carrier: int


@dataclass
class BeltLoopInfo:
    pulleys: list[beltlib.Pulley]
    holders: list[int]  # body carrying each axle
    style: str
    rigid: bool  # every axle on one body: the path is fixed in that body
    rows: list = field(default_factory=list)  # its equations
    joint: int = 0  # index in the description


@dataclass
class BeamInfo:
    """A beam cut into hinges; ``chain`` lists the bodies from the clamp to the tip."""

    joint: int
    label: str
    props: beamlib.BeamProps
    start: np.ndarray
    end: np.ndarray
    hinges: np.ndarray  # (n, 2) reference positions
    chain: list[int]  # base, segment bodies..., the body after the last hinge
    tip_body: int
    pinned: bool
    springs: list[Measure] = field(default_factory=list)  # hinge turns, clamp to tip


@dataclass
class System:
    record: MechanismRecord
    description: Description
    params: dict[str, float]
    names: dict[str, object]
    points: dict[str, np.ndarray]
    body_ids: list[str]
    layout: Layout
    scale: float
    constraints: list[Constraint] = field(default_factory=list)
    drivers: list[Scalar] = field(default_factory=list)
    programs: list[DriverProgram] = field(default_factory=list)
    spins: list[SpinInfo] = field(default_factory=list)
    flexures: list[FlexureInfo] = field(default_factory=list)
    cams: list[CamInfo] = field(default_factory=list)
    genevas: list[GenevaInfo] = field(default_factory=list)
    meshes: list[MeshInfo] = field(default_factory=list)
    belts: list[BeltInfo] = field(default_factory=list)
    belt_loops: list[BeltLoopInfo] = field(default_factory=list)
    barrels: list[BarrelInfo] = field(default_factory=list)
    beams: list[BeamInfo] = field(default_factory=list)
    #: Elastic springs (linear measures and stiffness): the elastic solver minimises their energy.
    springs: list[tuple[Measure, float]] = field(default_factory=list)
    #: Bodies the description does not name (the segments of beams).
    hidden: int = 0
    #: Stiffness that makes the elastic equations about the size of the joint equations.
    elastic_scale: float = 1.0
    #: Indexes of contacts (one-sided constraints) that are open in the current pose.
    inactive: frozenset = frozenset()
    pending_inactive: frozenset = frozenset()
    #: Couplings with memory: each has commit(layout, q), snapshot(), restore(state), reset().
    stateful: list[object] = field(default_factory=list)
    #: Grips collected per follower coordinate, turned into one equation each after the joints.
    grips: dict[tuple, list] = field(default_factory=dict)
    #: A coupling whose speed jumps (intermittent gearing): continuation must not expect smoothness.
    nonsmooth: bool = False
    joint_constraint_count: list[int] = field(default_factory=list)
    outputs: list[tuple[Output, Callable[[np.ndarray], float]]] = field(default_factory=list)
    traces: list[tuple[str, int, np.ndarray]] = field(default_factory=list)

    def index(self, body: str) -> int:
        return self.body_ids.index(body)

    @property
    def elastic(self) -> bool:
        """Poses are found by least elastic energy, not by the joints alone."""
        return bool(self.beams)

    @property
    def stepping(self) -> bool:
        """Moves in phases (memory, pawls or speed jumps): smoothness tests do not apply."""
        return (
            bool(self.stateful)
            or self.nonsmooth
            or any(j.type == "pawl" for j in self.description.joints)
        )

    def point(self, name: str) -> np.ndarray:
        try:
            return self.points[name]
        except KeyError:
            raise CompileError(f"unknown point {name!r}") from None

    def num(self, expression) -> float:
        try:
            return expr.number(expression, self.names)
        except expr.ExprError as exc:
            raise CompileError(str(exc)) from exc

    def whole(self, expression, what: str) -> int:
        value = self.num(expression)
        if abs(value - round(value)) > 1e-9 or value < 1:
            raise CompileError(f"{what} must be a positive whole number, got {value:g}")
        return round(value)

    @property
    def grubler(self) -> int:
        """Mobility counted from the joints alone (Grübler-Kutzbach)."""
        return self.layout.size - sum(c.rows for c in self.constraints)


def _unit(v: np.ndarray, what: str) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise CompileError(f"{what}: the two points coincide")
    return v / n


def resolve_params(
    record: MechanismRecord, overrides: dict[str, float] | None = None
) -> dict[str, float]:
    """Defaults with overrides applied, checked against each parameter's range."""
    values = record.defaults()
    for name, value in (overrides or {}).items():
        if name not in values:
            raise CompileError(f"unknown parameter {name!r}; known: {', '.join(values) or 'none'}")
        values[name] = float(value)
    for p in record.params:
        v = values[p.name]
        lo, hi = p.range
        if not lo - 1e-9 <= v <= hi + 1e-9:
            raise CompileError(f"parameter {p.name} = {v:g} is outside its range [{lo:g}, {hi:g}]")
        if p.unit == "count" and abs(v - round(v)) > 1e-9:
            raise CompileError(f"parameter {p.name} must be a whole number, got {v:g}")
    return values


def compile_system(
    record: MechanismRecord, description: Description, overrides: dict[str, float] | None = None
) -> System:
    params = resolve_params(record, overrides)
    names: dict[str, object] = dict(params)
    try:
        for name, formula in description.derived.items():
            if name in names:
                raise CompileError(f"derived value {name!r} has the same name as a parameter")
            names[name] = expr.number(formula, names)
        points: dict[str, np.ndarray] = {}
        for name, formula in description.points.items():
            if name in names:
                raise CompileError(
                    f"point {name!r} has the same name as a parameter or derived value"
                )
            p = expr.point(list(formula) if isinstance(formula, tuple) else formula, names)
            if len(p) != 2:
                raise CompileError(
                    f"point {name!r} has three coordinates: that needs solver: spatial"
                )
            names[name] = p
            points[name] = np.array(p)
    except expr.ExprError as exc:
        raise CompileError(str(exc)) from exc

    body_ids = [GROUND] + [b.id for b in description.bodies if b.id != GROUND]
    index = {b: i for i, b in enumerate(body_ids)}
    named = len(body_ids)
    beam_plans = _plan_beams(description, names, points, body_ids)

    def pt(name: str) -> np.ndarray:
        if name not in points:
            raise CompileError(f"unknown point {name!r}")
        return points[name]

    # Reference origin of each body: the mean of the points it carries.
    carried: dict[int, list[np.ndarray]] = {i: [] for i in range(len(body_ids))}
    for body in description.bodies:
        for shape in body.all_shapes():
            for name in _shape_points(shape):
                carried[index[body.id]].append(pt(name))
    for joint in description.joints:
        at = getattr(joint, "at", None)
        if isinstance(at, str):
            for b in joint.between:
                carried[index[b]].append(pt(at))
        elif isinstance(at, tuple):
            for b, name in zip(joint.between, at, strict=True):
                carried[index[b]].append(pt(name))
    for plan in beam_plans:
        for body, pts in plan["carried"].items():
            carried[body] = pts
        for b in (plan["base"], plan["tip"]):
            carried[b].append(plan["start"] if b == plan["base"] else plan["end"])
    origins = np.zeros((len(body_ids), 2))
    for i, pts in carried.items():
        if i != GROUND_INDEX and pts:
            origins[i] = np.mean(pts, axis=0)

    all_pts = np.array(list(points.values())) if points else np.zeros((1, 2))
    scale = max(float(np.linalg.norm(all_pts.max(axis=0) - all_pts.min(axis=0))), 1.0)

    n_spins = sum(1 for j in description.joints if j.type == "spin")
    layout = Layout(len(body_ids), origins, n_spins)
    sys_ = System(record, description, params, names, points, body_ids, layout, scale)
    sys_.hidden = len(body_ids) - named
    plans_by_joint = {plan["joint"]: plan for plan in beam_plans}

    spin_of: dict[int, SpinInfo] = {}
    for joint in description.joints:
        if joint.type == "spin":
            carrier, body = (index[b] for b in joint.between)
            info = SpinInfo(body, carrier, pt(joint.axis[0]), pt(joint.axis[1]), len(sys_.spins))
            _unit(info.end - info.start, "spin axis")
            sys_.spins.append(info)
            spin_of[body] = info

    for n, joint in enumerate(description.joints):
        before = len(sys_.constraints)
        label = joint.id or f"joint {n} ({joint.type})"
        if joint.type == "beam":
            _compile_beam(sys_, n, joint, label, plans_by_joint[n])
        else:
            _compile_joint(sys_, n, joint, label, index, spin_of)
        sys_.joint_constraint_count.append(sum(c.rows for c in sys_.constraints[before:]))

    _drop_redundant_belt_rows(sys_)
    _compile_grip_groups(sys_)
    if not sys_.beams and any(getattr(c, "one_sided", False) for c in sys_.constraints):
        raise CompileError("a one-sided profile needs the elastic solver: use it with beams")
    if sys_.beams:
        if any(getattr(c, "one_sided", False) for c in sys_.constraints):
            sys_.nonsmooth = True  # contact starts and stops: no smoothness test
        if sys_.stateful or sys_.belt_loops or sys_.cams:
            raise CompileError(
                "beams cannot yet be combined with joints that remember (grips, pressed), cams or belt loops"
            )
        # Flexure hinges are springs too once poses come from least energy.
        for flex in sys_.flexures:
            sys_.springs.append((flex.measure, flex.props.stiffness_nmm_per_rad))

    for d, driver in enumerate(description.drivers):
        _compile_driver(sys_, d, driver, index, spin_of)

    for trace in description.trace:
        sys_.traces.append(
            (trace.name or f"{trace.body}_{trace.point}", index[trace.body], pt(trace.point))
        )
    for output in description.outputs:
        sys_.outputs.append((output, _output_fn(sys_, output, index, spin_of)))
    return sys_


def _plan_beams(description: Description, names, points, body_ids: list[str]) -> list[dict]:
    """Cut every beam into hinges and add its segment bodies to ``body_ids``."""
    plans = []
    index = {b: i for i, b in enumerate(body_ids)}
    for n, joint in enumerate(description.joints):
        if joint.type != "beam":
            continue
        label = joint.id or f"joint {n} (beam)"
        try:
            start = np.array(points[joint.start])
            end = np.array(points[joint.end])
        except KeyError as exc:
            raise CompileError(f"{label}: unknown point {exc.args[0]!r}") from None
        try:
            rise = 0.0 if joint.rise_mm is None else expr.number(joint.rise_mm, names)
            shape: dict = {}
            if joint.sweep_deg is not None:
                shape["sweep"] = math.radians(expr.number(joint.sweep_deg, names))
            if joint.tangents_deg is not None:
                shape["tangents"] = tuple(
                    math.radians(expr.number(t, names)) for t in joint.tangents_deg
                )
            length, hinges = beamlib.hinge_points(start, end, rise, joint.segments, **shape)
        except (expr.ExprError, beamlib.BeamError) as exc:
            raise CompileError(f"{label}: {exc}") from exc
        base, tip = (index[x] for x in joint.between)
        chain = [base]
        carried: dict[int, list[np.ndarray]] = {}
        last = joint.segments if joint.tip == "pinned" else joint.segments - 1
        for i in range(1, last + 1):
            body = len(body_ids)
            body_ids.append(f"{label}~{i}")
            chain.append(body)
            carried[body] = [hinges[i - 1], hinges[i] if i < joint.segments else end]
        chain.append(tip)
        plans.append(
            {
                "joint": n,
                "label": label,
                "start": start,
                "end": end,
                "rise": rise,
                "length": length,
                "hinges": hinges,
                "chain": chain,
                "base": base,
                "tip": tip,
                "carried": carried,
            }
        )
    return plans


def _compile_beam(sys_: System, n: int, joint, label: str, plan: dict) -> None:
    try:
        p = beamlib.props(
            plan["length"],
            thickness=sys_.num(joint.thickness_mm),
            width=sys_.num(joint.width_mm),
            modulus=sys_.num(joint.modulus_mpa),
            max_strain=sys_.num(joint.max_strain_percent) / 100,
            segments=joint.segments,
        )
    except beamlib.BeamError as exc:
        raise CompileError(f"{label}: {exc}") from exc
    pinned = joint.tip == "pinned"
    chain = plan["chain"]
    info = BeamInfo(
        n, label, p, plan["start"], plan["end"], plan["hinges"], chain, plan["tip"], pinned
    )
    k = p.hinge_stiffness
    for i in range(joint.segments):
        before, after = chain[i], chain[i + 1]
        sys_.constraints.append(
            Coincide(before, after, plan["hinges"][i], label=f"{label}: hinge {i + 1}")
        )
        measure = Rot(after, before)
        info.springs.append(measure)
        sys_.springs.append((measure, k))
    if pinned:
        sys_.constraints.append(
            Coincide(chain[-2], chain[-1], plan["end"], label=f"{label}: pinned tip")
        )
    sys_.beams.append(info)


def _profile_function(sys_: System, joint, label: str, period: float | None):
    """Height (or radius) as a function of position (or angle in radians), with its slope."""
    pts = [(sys_.num(a), sys_.num(b)) for a, b in joint.points]
    if joint.center is not None:
        pts = [(math.radians(a), b) for a, b in pts]
    xs = [x for x, _ in pts]
    if any(x1 - x0 < 1e-9 for x0, x1 in pairwise(xs)):
        raise CompileError(f"{label}: profile positions must increase")
    if period is not None and xs[-1] - xs[0] > period + 1e-9:
        raise CompileError(f"{label}: the profile points span more than one period")

    def f(x: float) -> tuple[float, float]:
        if period is not None:
            x = xs[0] + (x - xs[0]) % period
        if x <= xs[0]:
            return pts[0][1], 0.0
        for (x0, h0), (x1, h1) in pairwise(pts):
            if x <= x1:
                v, dv = camlib.law_value("cycloidal", (x - x0) / (x1 - x0))
                return h0 + (h1 - h0) * v, (h1 - h0) * dv / (x1 - x0)
        if period is not None:
            # From the last point round to the first point one period later.
            x0, h0 = pts[-1]
            x1, h1 = pts[0][0] + period, pts[0][1]
            if x1 - x0 < 1e-9:
                return h0, 0.0
            v, dv = camlib.law_value("cycloidal", (x - x0) / (x1 - x0))
            return h0 + (h1 - h0) * v, (h1 - h0) * dv / (x1 - x0)
        return pts[-1][1], 0.0

    return f


def _compile_profile(sys_: System, joint, label: str, a: int, b: int) -> None:
    pin = sys_.point(joint.at)
    if joint.line is not None:
        p0, p1 = (sys_.point(x) for x in joint.line)
        u = _unit(p1 - p0, f"{label} line")
        normal = np.array([-u[1], u[0]])
        f = _profile_function(sys_, joint, label, None)
        sys_.constraints.append(
            Scalar(
                [(1.0, Proj(a, b, p0, pin, normal))],
                function=f,
                source=Proj(a, b, p0, pin, u),
                label=f"{label}: pin on the profile",
                one_sided=joint.one_sided,
            )
        )
        return
    c = sys_.point(joint.center)
    d = pin - c
    if float(np.linalg.norm(d)) < 1e-9:
        raise CompileError(f"{label}: the pin sits on the profile's centre")
    period = None
    if joint.period_deg is not None:
        period_deg = sys_.num(joint.period_deg)
        if period_deg <= 0 or abs(360 / period_deg - round(360 / period_deg)) > 1e-9:
            raise CompileError(f"{label}: period_deg must divide 360")
        period = math.radians(period_deg)
    f = _profile_function(sys_, joint, label, period)
    sys_.constraints.append(
        Scalar(
            [(1.0, Radius(a, b, c, pin))],
            function=f,
            source=Bearing(a, b, c, pin, math.atan2(d[1], d[0])),
            label=f"{label}: pin on the profile",
            one_sided=joint.one_sided,
        )
    )


def _shape_points(shape) -> list[str]:
    kind = shape.kind
    value = getattr(shape, kind)
    if kind in ("bar", "block"):
        return list(value)
    if kind == "plate":
        return list(value)
    if kind in ("disc", "pulley", "gear", "ratchet", "ring"):
        return [value.center]
    if kind in ("rack", "slot", "screw"):
        return list(value.line)
    return []


def _joint_index(description: Description, ref) -> int:
    if isinstance(ref, int):
        return ref
    for n, joint in enumerate(description.joints):
        if joint.id == ref:
            return n
    raise CompileError(f"unknown joint {ref!r}")


def _compile_belt_loop(sys_: System, joint, label: str, index: dict[str, int]) -> None:
    pulleys, holders = [], []
    for k, p in enumerate(joint.pulleys):
        holder = next(
            (
                other
                for j in sys_.description.joints
                if j.type == "revolute" and j.at == p.at and p.body in j.between
                for other in j.between
                if other != p.body
            ),
            None,
        )
        clamp = holder is None
        if clamp:
            holder = p.body  # no axle: a clamp, the belt is fixed to this body
        radius = sys_.num(p.radius_mm)
        if radius < 0 or (radius == 0 and not clamp):
            raise CompileError(
                f"{label}: pulley radii must be positive (zero only for a clamp, "
                "a pulley without an axle)"
            )
        sign = 1.0 if p.side == "inside" else -1.0
        if k == 0 and (sign < 0 or radius == 0):
            raise CompileError(f"{label}: the first pulley must be a pulley inside the loop")
        pulleys.append(beltlib.Pulley(index[p.body], sys_.point(p.at), sign * radius))
        holders.append(index[holder])
    centres = [p.centre for p in pulleys]
    rhos = [p.rho for p in pulleys]
    for i in range(len(pulleys)):
        for j in range(i + 1, len(pulleys)):
            gap = float(np.linalg.norm(centres[j] - centres[i]))
            if gap < abs(rhos[i]) + abs(rhos[j]) - 1e-9:
                names = joint.pulleys[i].body, joint.pulleys[j].body
                raise CompileError(f"{label}: pulleys {names[0]!r} and {names[1]!r} overlap")
    try:
        spans = beltlib.loop_geometry(centres, rhos)
    except beltlib.BeltError as exc:
        raise CompileError(f"{label}: {exc}") from exc
    for p, wrap in zip(joint.pulleys, beltlib.wraps(rhos, spans), strict=True):
        if p.side == "outside" and wrap > math.pi:
            raise CompileError(
                f"{label}: pulley {p.body!r} is outside the loop but does not press on a span; "
                "move it into the span it should deflect"
            )
    crossing = beltlib.crossing_spans(centres, rhos)
    if crossing is not None:
        raise CompileError(
            f"{label}: spans {crossing[0] + 1} and {crossing[1] + 1} cross; list the pulleys "
            "counter-clockwise, in the order the belt meets them"
        )
    # The loop runs counter-clockwise round the pulleys inside it.
    path = beltlib.loop_path(centres, rhos)
    x, y = path[:, 0], path[:, 1]
    if float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)) <= 0:
        raise CompileError(
            f"{label}: list the pulleys counter-clockwise, in the order the belt meets them"
        )
    rigid = len(set(holders)) == 1
    m = len(pulleys)
    q0 = np.zeros(sys_.layout.size)
    measures = []
    for k in range(m):
        measure = beltlib.SpanLength(pulleys[k], pulleys[(k + 1) % m], spans[k][0])
        measure.offset = measure.value(sys_.layout, q0)
        measures.append(measure)
    # The equations add up to the length of the loop. With every axle on one body
    # that length is constant by geometry and one equation is redundant; other
    # layouts are tested once all joints are known (``_drop_redundant_belt_rows``).
    if rigid:
        measures.pop()
    rows = [
        Scalar([(1.0, measure)], label=f"{label}: span {k + 1}")
        for k, measure in enumerate(measures)
    ]
    sys_.constraints.extend(rows)
    sys_.belt_loops.append(BeltLoopInfo(pulleys, holders, joint.style, rigid, rows))


def _drop_redundant_belt_rows(sys_: System) -> None:
    """Leave out the last equation of a loop whose length the other joints already
    keep constant: runs that lengthen as others shorten, as in a CoreXY gantry."""
    lay = sys_.layout
    q0 = np.zeros(lay.size)
    s0 = np.zeros(max(len(sys_.drivers), 1))
    weights = np.ones(lay.size)
    for body in range(1, lay.n_bodies):
        weights[lay.base(body) + 2] = sys_.scale

    def rank(constraints) -> int:
        if not constraints:
            return 0
        jac = np.vstack([c.jacobian(lay, q0, s0) for c in constraints]) / weights
        return int(np.linalg.matrix_rank(jac, tol=1e-9 * max(1.0, float(np.abs(jac).max()))))

    for loop in sys_.belt_loops:
        if loop.rigid:
            continue
        full = rank(sys_.constraints)
        last = loop.rows[-1]
        rest = [c for c in sys_.constraints if c is not last]
        if rank(rest) == full:
            sys_.constraints = rest
            loop.rows.pop()
            sys_.joint_constraint_count[loop.joint] -= 1


def _compile_joint(sys_: System, n: int, joint, label: str, index: dict[str, int], spin_of) -> None:
    lay, L = sys_.layout, sys_.scale
    a, b = (index[x] for x in joint.between)
    add = sys_.constraints.append
    kind = joint.type

    def lock_rotation(body: int, base: int) -> None:
        add(Scalar([(1.0, Rot(body, base))], scale=L, label=f"{label}: no relative rotation"))

    if kind in ("revolute", "flexure"):
        add(Coincide(a, b, sys_.point(joint.at), label=label))
        if kind == "flexure":
            props = flexlib.properties(
                joint.model,
                thickness=sys_.num(joint.thickness_mm),
                width=sys_.num(joint.width_mm),
                modulus=sys_.num(joint.modulus_mpa),
                max_strain=sys_.num(joint.max_strain_percent) / 100,
                length=None if joint.length_mm is None else sys_.num(joint.length_mm),
                radius=None if joint.radius_mm is None else sys_.num(joint.radius_mm),
            )
            strips = [(sys_.point(p), sys_.point(q)) for p, q in joint.strips]
            sys_.flexures.append(
                FlexureInfo(n, label, a, b, sys_.point(joint.at), props, strips, Rot(b, a))
            )
    elif kind in ("prismatic", "pin_in_slot"):
        p = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} axis")
        normal = np.array([-u[1], u[0]])
        p0 = sys_.point(joint.axis[0])
        off = float(normal @ (p - p0))
        add(
            Scalar(
                [(1.0, Proj(a, b, p0, p, normal, off))], label=f"{label}: stays on the slide line"
            )
        )
        if kind == "prismatic":
            lock_rotation(b, a)
    elif kind == "fixed":
        add(Coincide(a, b, lay.origins[b] if b != GROUND_INDEX else lay.origins[a], label=label))
        lock_rotation(b, a)
    elif kind == "spin":
        add(Coincide(a, b, sys_.point(joint.axis[0]), label=label))
        lock_rotation(b, a)
    elif kind == "gear_mesh":
        c = index[joint.carrier]
        na = sys_.whole(joint.teeth[0], f"{label} teeth")
        nb = sys_.whole(joint.teeth[1], f"{label} teeth")
        ca, cb = sys_.point(joint.at[0]), sys_.point(joint.at[1])
        if joint.internal and nb <= na:
            raise CompileError(
                f"{label}: the internal gear needs more teeth than the gear inside it"
            )
        sign = -1.0 if joint.internal else 1.0
        add(Scalar([(na, Rot(a, c)), (sign * nb, Rot(b, c))], scale=L / max(na, nb), label=label))
        sys_.meshes.append(MeshInfo("gear", a, b, ca, cb, na, nb, joint.internal))
    elif kind == "rack_mesh":
        c = index[joint.carrier]
        teeth = sys_.whole(joint.teeth, f"{label} teeth")
        radius = sys_.num(joint.module_mm) * teeth / 2
        centre = sys_.point(joint.at)
        p0, p1 = sys_.point(joint.axis[0]), sys_.point(joint.axis[1])
        u = _unit(p1 - p0, f"{label} axis")
        foot = p0 + u * float(u @ (centre - p0))
        arm = foot - centre
        gap = float(np.linalg.norm(arm))
        if abs(gap - radius) > 0.005 * radius:
            raise CompileError(
                f"{label}: the rack pitch line is {gap:.3f} mm from the pinion centre, "
                f"but the pitch radius (module x teeth / 2) is {radius:.3f} mm"
            )
        k = float(np.array([-arm[1], arm[0]]) @ u)  # rack travel per radian of pinion turn
        add(Scalar([(1.0, Proj(c, b, p0, p0, u)), (-k, Rot(a, c))], label=label))
        sys_.meshes.append(MeshInfo("rack", a, b, centre, None, teeth, None, line=(p0, p1)))
    elif kind == "belt":
        c = index[joint.carrier]
        ra, rb = sys_.num(joint.radii_mm[0]), sys_.num(joint.radii_mm[1])
        if min(ra, rb) <= 0:
            raise CompileError(f"{label}: pulley radii must be positive")
        sign = 1.0 if joint.crossed else -1.0
        add(Scalar([(ra, Rot(a, c)), (sign * rb, Rot(b, c))], scale=L / max(ra, rb), label=label))
        sys_.belts.append(
            BeltInfo(
                a,
                b,
                sys_.point(joint.at[0]),
                sys_.point(joint.at[1]),
                ra,
                rb,
                joint.crossed,
                joint.style,
                c,
            )
        )
    elif kind == "belt_loop":
        _compile_belt_loop(sys_, joint, label, index)
        sys_.belt_loops[-1].joint = n
    elif kind == "screw":
        spin = spin_of.get(a)
        if spin is None:
            raise CompileError(
                f"{label}: the first body must be a spin body (add a 'spin' joint for it)"
            )
        u = _unit(spin.end - spin.start, f"{label} axis")
        hand = 1.0 if joint.hand == "right" else -1.0
        lead = sys_.num(joint.lead_mm)
        add(
            Scalar(
                [
                    (1.0, Proj(spin.carrier, b, spin.start, spin.start, u)),
                    (-hand * lead / (2 * math.pi), SpinTurn(spin.index)),
                ],
                label=label,
            )
        )
    elif kind == "barrel_cam":
        spin = spin_of.get(a)
        if spin is None:
            raise CompileError(
                f"{label}: the first body must be a spin body (add a 'spin' joint for it)"
            )
        u = _unit(spin.end - spin.start, f"{label} axis")
        guide = next(
            (
                j
                for j in sys_.description.joints
                if j.type == "prismatic" and {index[x] for x in j.between} == {spin.carrier, b}
            ),
            None,
        )
        if guide is None:
            raise CompileError(
                f"{label}: the follower needs a prismatic joint to the drum's carrier"
            )
        gu = _unit(sys_.point(guide.axis[1]) - sys_.point(guide.axis[0]), f"{label} guide axis")
        if abs(abs(float(gu @ u)) - 1.0) > 1e-9:
            raise CompileError(f"{label}: the follower must slide parallel to the drum axis")
        if any(seg.lift_deg is not None for seg in joint.segments):
            raise CompileError(f"{label}: a barrel cam takes lift_mm, not lift_deg")
        try:
            law = camlib.MotionLaw.build(
                [
                    (
                        sys_.num(seg.until_deg),
                        seg.law,
                        None if seg.lift_mm is None else sys_.num(seg.lift_mm),
                    )
                    for seg in joint.segments
                ]
            )
        except camlib.CamError as exc:
            raise CompileError(f"{label}: {exc}") from exc
        add(
            Scalar(
                [(1.0, Proj(spin.carrier, b, spin.start, spin.start, u))],
                function=law,
                source=SpinTurn(spin.index),
                label=label,
            )
        )
        sys_.barrels.append(BarrelInfo(joint.id or label, spin.index, b, law))
    elif kind == "scroll":
        c = index[joint.carrier]
        centre = sys_.point(joint.at)
        guide = next(
            (
                j
                for j in sys_.description.joints
                if j.type == "prismatic" and {index[x] for x in j.between} == {c, b}
            ),
            None,
        )
        if guide is None:
            raise CompileError(f"{label}: the jaw needs a prismatic joint to {joint.carrier!r}")
        p0 = sys_.point(guide.axis[0])
        u = _unit(sys_.point(guide.axis[1]) - p0, f"{label} jaw axis")
        miss = float(np.array([-u[1], u[0]]) @ (centre - p0))
        if abs(miss) > 1e-6 * L:
            raise CompileError(
                f"{label}: the jaw must slide on a line through the scroll centre "
                f"(it passes {abs(miss):.3f} mm away)"
            )
        jaw = sys_.point(guide.at)
        out = u if float(u @ (jaw - centre)) >= 0 else -u
        lead = sys_.num(joint.lead_mm)
        if lead <= 0:
            raise CompileError(f"{label}: lead_mm must be positive")
        # Radial travel outwards = -hand * lead * turn / (2 pi).
        add(
            Scalar(
                [
                    (1.0, Proj(c, b, centre, centre, out)),
                    (joint.hand * lead / (2 * math.pi), Rot(a, c)),
                ],
                label=label,
            )
        )
    elif kind == "profile":
        _compile_profile(sys_, joint, label, a, b)
    elif kind == "tendon":
        puller = index[joint.puller]
        at = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} axis")
        offset = sys_.num(joint.offset_mm)
        if abs(offset) < 1e-9:
            raise CompileError(f"{label}: offset_mm must not be 0")
        add(
            Scalar(
                [(1.0, Proj(a, puller, at, at, u)), (-offset, Rot(b, a))],
                label=f"{label}: tendon length",
            )
        )
    elif kind == "pressed":
        _compile_pressed(sys_, joint, label, a, b, index)
    elif kind == "worm_mesh":
        spin = spin_of.get(a)
        if spin is None:
            raise CompileError(
                f"{label}: the first body must be a spin body (add a 'spin' joint for it)"
            )
        c = index[joint.carrier]
        starts = sys_.whole(joint.starts, f"{label} starts")
        teeth = sys_.whole(joint.teeth, f"{label} teeth")
        u = _unit(spin.end - spin.start, f"{label} axis")
        to_wheel = sys_.point(joint.at) - spin.start
        side = 1.0 if (u[0] * to_wheel[1] - u[1] * to_wheel[0]) >= 0 else -1.0
        hand = 1.0 if joint.hand == "right" else -1.0
        add(
            Scalar(
                [(teeth, Rot(b, c)), (-hand * side * starts, SpinTurn(spin.index))],
                scale=L / teeth,
                label=label,
            )
        )
    elif kind == "cam_contact":
        _compile_cam(sys_, joint, label, a, b, index)
    elif kind == "geneva_slot":
        c = index[joint.carrier]
        cd, cw, pin = sys_.point(joint.at[0]), sys_.point(joint.at[1]), sys_.point(joint.pin)
        try:
            geneva = eventlib.Geneva(
                sys_.whole(joint.slots, f"{label} slots"),
                float(np.linalg.norm(pin - cd)),
                float(np.linalg.norm(cw - cd)),
            )
        except eventlib.EventError as exc:
            raise CompileError(f"{label}: {exc}") from exc
        line = cw - cd
        arm = pin - cd
        alpha0 = math.atan2(arm[1], arm[0]) - math.atan2(line[1], line[0])
        alpha0 = (alpha0 + math.pi) % (2 * math.pi) - math.pi
        add(
            Scalar(
                [(1.0, Rot(b, c))],
                scale=L,
                function=geneva.coupling(alpha0),
                source=Rot(a, c),
                label=label,
            )
        )
        sys_.genevas.append(GenevaInfo(joint.id or f"joint_{n}", a, b, cd, cw, pin, geneva, alpha0))
    elif kind == "ratchet":
        c = index[joint.carrier]
        try:
            coupling = eventlib.OneWayCoupling.ratchet(
                sys_.whole(joint.teeth, f"{label} teeth"), joint.direction
            )
        except eventlib.EventError as exc:
            raise CompileError(f"{label}: {exc}") from exc
        source = Rot(a, c)
        add(Scalar([(1.0, Rot(b, c))], scale=L, function=coupling, source=source, label=label))
        sys_.stateful.append(_Remembered(coupling, source))
    elif kind in ("one_way", "slip", "clutch"):
        _collect_grip(sys_, n, joint, label, a, b, index)
    elif kind == "intermittent_mesh":
        c = index[joint.carrier]
        z1, z2 = (sys_.whole(t, f"{label} teeth") for t in joint.teeth)
        present = sys_.whole(joint.mesh_teeth, f"{label} mesh_teeth")
        if not 0 < present < z1:
            raise CompileError(f"{label}: mesh_teeth must be between 1 and {z1 - 1}")
        p1, p2 = sys_.point(joint.at[0]), sys_.point(joint.at[1])
        try:
            mesh = eventlib.IntermittentMesh(z1 / z2, 2 * math.pi * present / z1)
        except eventlib.EventError as exc:
            raise CompileError(f"{label}: {exc}") from exc
        add(Scalar([(1.0, Rot(b, c))], scale=L, function=mesh, source=Rot(a, c), label=label))
        sys_.nonsmooth = True
        sys_.meshes.append(MeshInfo("gear", a, b, p1, p2, z1, z2))
    elif kind == "pawl":
        wheel = index[joint.wheel]
        fn = eventlib.pawl_lift(
            sys_.whole(joint.teeth, f"{label} teeth"),
            math.radians(sys_.num(joint.lift_deg)),
            joint.direction,
        )
        add(Scalar([(1.0, Rot(b, a))], scale=L, function=fn, source=Rot(wheel, a), label=label))
    else:  # pragma: no cover - the model's discriminator rules this out
        raise CompileError(f"{label}: joint type {kind!r} is not supported yet")


@dataclass
class _Remembered:
    """A coupling with memory that reads one measure (a ratchet), in the stateful protocol."""

    fn: object
    source: Measure

    def commit(self, lay, q) -> None:
        self.fn.commit(self.source.value(lay, q))

    def snapshot(self):
        return self.fn.snapshot()

    def restore(self, state) -> None:
        self.fn.restore(state)

    def reset(self) -> None:
        self.fn.reset()


def _joint_coordinate(sys_: System, ref, index: dict[str, int], label: str) -> tuple[Measure, str]:
    """The natural coordinate of a revolute, flexure or prismatic joint, and its unit."""
    n = _joint_index(sys_.description, ref)
    joint = sys_.description.joints[n]
    a, b = (index[x] for x in joint.between)
    if joint.type in ("revolute", "flexure"):
        return Rot(b, a), "deg"
    if joint.type == "prismatic":
        p = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} control axis")
        return Proj(a, b, p, p, u), "mm"
    raise CompileError(f"{label}: 'when' needs a revolute or prismatic joint, not {joint.type}")


def _collect_grip(sys_: System, n: int, joint, label: str, a: int, b: int, index) -> None:
    """Note one grip on its follower coordinate; the equation is written once all are known."""
    c = index[joint.carrier]
    if joint.axis is None:
        unit, u, p = "deg", None, None
        driver, follower = Rot(a, c), Rot(b, c)
    else:
        unit = "mm"
        p = sys_.point(joint.axis[0])
        u = _unit(sys_.point(joint.axis[1]) - p, f"{label} axis")
        driver, follower = Proj(c, a, p, p, u), Proj(c, b, p, p, u)
    to_internal = math.radians if unit == "deg" else float

    def number(value, name: str) -> float:
        return to_internal(sys_.num(value)) if value is not None else None

    try:
        if joint.type == "one_way":
            pitch_given = joint.pitch_deg if unit == "deg" else joint.pitch_mm
            other = joint.pitch_mm if unit == "deg" else joint.pitch_deg
            if other is not None:
                raise CompileError(
                    f"{label}: a {'turning' if unit == 'deg' else 'straight'} grip takes pitch_{unit}"
                )
            grip = eventlib.OneWay(
                eventlib.OneWayCoupling(number(pitch_given, "pitch") or 0.0, joint.direction)
            )
        elif joint.type == "slip":
            stops = joint.stops_deg if unit == "deg" else joint.stops_mm
            if stops is None:
                raise CompileError(
                    f"{label}: a {'turning' if unit == 'deg' else 'straight'} slip grip takes stops_{unit}"
                )
            grip = eventlib.Slip(number(stops[0], "stop"), number(stops[1], "stop"))
        else:
            if joint.dogs is not None and unit != "deg":
                raise CompileError(f"{label}: dogs belong to a turning clutch (omit axis)")
            dogs = sys_.whole(joint.dogs, f"{label} dogs") if joint.dogs is not None else 0
            grip = eventlib.Follow(2 * math.pi / dogs if dogs else 0.0)
    except eventlib.EventError as exc:
        raise CompileError(f"{label}: {exc}") from exc
    window = None
    if joint.when is not None:
        control, cunit = _joint_coordinate(sys_, joint.when.joint, index, label)
        lo = joint.when.min_deg if cunit == "deg" else joint.when.min_mm
        hi = joint.when.max_deg if cunit == "deg" else joint.when.max_mm
        if lo is None and hi is None:
            raise CompileError(
                f"{label}: 'when' on a {cunit} joint takes min_{cunit} or max_{cunit}"
            )
        conv = math.radians if cunit == "deg" else float
        window = eventlib.Window(
            control,
            None if lo is None else conv(sys_.num(lo)),
            None if hi is None else conv(sys_.num(hi)),
        )
    key = (b, c, unit)
    entries = sys_.grips.setdefault(key, [])
    if entries and unit == "mm":
        first_u = entries[0][3]
        if abs(abs(float(first_u @ u)) - 1.0) > 1e-9:
            raise CompileError(f"{label}: every grip on one follower must use the same slide line")
    entries.append((n, eventlib.GripEntry(grip, driver, window, label), follower, u))


def _compile_pressed(sys_: System, joint, label: str, c: int, f: int, index) -> None:
    if f == GROUND_INDEX:
        raise CompileError(f"{label}: the follower (second body) cannot be the ground")
    guide = next(
        (
            j
            for j in sys_.description.joints
            if j.type in ("revolute", "flexure", "prismatic")
            and {index[x] for x in j.between} == {c, f}
        ),
        None,
    )
    if guide is None:
        raise CompileError(
            f"{label}: the follower needs a revolute, flexure or prismatic joint to "
            f"{joint.between[0]!r}"
        )
    turning = guide.type != "prismatic"
    if turning != (joint.travel_deg is not None):
        raise CompileError(
            f"{label}: a {'turning' if turning else 'sliding'} follower takes "
            f"travel_{'deg' if turning else 'mm'}"
        )
    at = sys_.point(guide.at)
    if turning:
        measure: Measure = Rot(f, c)
        axis = None
        low, high = (math.radians(sys_.num(v)) for v in joint.travel_deg)
        scale = sys_.scale
    else:
        axis = _unit(sys_.point(guide.axis[1]) - sys_.point(guide.axis[0]), f"{label} axis")
        measure = Proj(c, f, at, at, axis)
        low, high = (sys_.num(v) for v in joint.travel_mm)
        scale = 1.0
    touches = []
    for t in joint.contacts:
        other = index[t.other.body]
        if other == f:
            raise CompileError(f"{label}: 'other' must be a body other than the follower")
        touches.append(
            contactlib.Touch(
                contactlib.Chain(
                    f,
                    np.array([sys_.point(p) for p in t.follower.points]),
                    sys_.num(t.follower.radius_mm),
                    t.follower.closed,
                ),
                contactlib.Chain(
                    other,
                    np.array([sys_.point(p) for p in t.other.points]),
                    sys_.num(t.other.radius_mm),
                    t.other.closed,
                ),
            )
        )
    try:
        eq = contactlib.Pressed(
            f, c, measure, turning, at, axis, joint.direction, low, high, touches, scale, label
        )
    except eventlib.EventError as exc:
        raise CompileError(str(exc)) from exc
    sys_.constraints.append(eq)
    sys_.stateful.append(eq)
    sys_.nonsmooth = True


def _compile_grip_groups(sys_: System) -> None:
    """One equation per follower coordinate that grips act on."""
    for (b, _c, unit), entries in sys_.grips.items():
        first_joint, _, follower, _u = entries[0]
        scale = sys_.scale if unit == "deg" else 1.0
        tol = 1e-6 if unit == "deg" else 1e-6 * sys_.scale
        group = eventlib.GripGroup(
            follower,
            [e for _, e, _, _ in entries],
            scale,
            tol,
            f"grips on {sys_.body_ids[b]}",
        )
        sys_.constraints.append(group)
        sys_.stateful.append(group)
        sys_.joint_constraint_count[first_joint] += 1


def _compile_cam(
    sys_: System, joint, label: str, cam: int, follower: int, index: dict[str, int]
) -> None:
    carrier = index[joint.carrier]
    centre, tip = sys_.point(joint.at), sys_.point(joint.tip)
    guide = pivot = None
    for other in sys_.description.joints:
        if {index[x] for x in other.between} != {carrier, follower}:
            continue
        if other.type == "prismatic":
            guide = other
        elif other.type == "revolute":
            pivot = other
    if guide is None and pivot is not None:
        _compile_swinging_cam(sys_, joint, label, cam, follower, carrier, pivot)
        return
    if guide is None:
        raise CompileError(
            f"{label}: the follower needs a prismatic joint (translating follower) or a "
            f"revolute joint (oscillating follower) to {joint.carrier!r}"
        )
    if any(s.lift_deg is not None for s in joint.segments):
        raise CompileError(f"{label}: a translating follower takes lift_mm, not lift_deg")
    u = _unit(sys_.point(guide.axis[1]) - sys_.point(guide.axis[0]), f"{label} guide axis")
    tip0 = tip - centre
    if float(u @ tip0) < 0:
        u = -u
    try:
        law = camlib.MotionLaw.build(
            [
                (
                    sys_.num(s.until_deg),
                    s.law,
                    None if s.lift_mm is None else sys_.num(s.lift_mm),
                )
                for s in joint.segments
            ]
        )
    except camlib.CamError as exc:
        raise CompileError(f"{label}: {exc}") from exc
    base = sys_.num(joint.base_radius_mm)
    roller = sys_.num(joint.roller_radius_mm) if joint.roller_radius_mm is not None else 0.0
    if joint.follower == "roller" and roller <= 0:
        raise CompileError(f"{label}: a roller follower needs roller_radius_mm")
    if joint.follower != "roller":
        roller = 0.0
    perp = np.array([-u[1], u[0]])
    e = float(tip0 @ perp)
    if joint.follower == "flat":
        wanted = base
    else:
        prime = base + roller
        if abs(e) >= prime:
            raise CompileError(
                f"{label}: the follower offset ({abs(e):.3f} mm) must be smaller than the prime circle"
            )
        wanted = math.sqrt(prime * prime - e * e)
    got = float(tip0 @ u)
    if abs(got - wanted) > 1e-6 * max(wanted, 1.0):
        raise CompileError(
            f"{label}: in the reference pose the follower tip must sit {wanted:.4f} mm from the cam centre "
            f"along the guide (lift 0), but it is at {got:.4f} mm"
        )
    outline = camlib.profile(law, joint.follower, tip0, u, roller)
    if joint.follower == "roller":
        pitch = camlib.profile(law, "knife", tip0, u)
        if camlib.min_curvature_radius(pitch) <= roller:
            raise CompileError(
                f"{label}: the roller is larger than the tightest curve of the pitch curve (undercut)"
            )
    if joint.follower == "flat":
        e1 = np.roll(outline, -1, axis=0) - outline
        e2 = np.roll(outline, -2, axis=0) - np.roll(outline, -1, axis=0)
        turn = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        if (turn < -1e-9).any() and (turn > 1e-9).any():
            raise CompileError(
                f"{label}: a flat follower needs a convex cam; increase base_radius_mm"
            )
    measure = Proj(carrier, follower, tip, tip, u)
    sys_.constraints.append(
        Scalar([(1.0, measure)], function=law, source=Rot(cam, carrier), label=label)
    )
    sys_.cams.append(
        CamInfo(
            joint.id or label,
            cam,
            follower,
            carrier,
            centre,
            tip,
            u,
            joint.follower,
            roller,
            base,
            law,
            outline,
            measure=measure,
        )
    )


def _compile_swinging_cam(
    sys_: System, joint, label: str, cam: int, follower: int, carrier: int, pivot_joint
) -> None:
    """A roller (or knife) follower on an arm pivoted on the carrier: the law gives the arm angle."""
    centre, tip, pivot = sys_.point(joint.at), sys_.point(joint.tip), sys_.point(pivot_joint.at)
    if joint.follower == "flat":
        raise CompileError(f"{label}: an oscillating follower is a roller or a knife, not a flat")
    if any(s.lift_mm is not None for s in joint.segments):
        raise CompileError(f"{label}: an oscillating follower takes lift_deg, not lift_mm")
    try:
        law = camlib.MotionLaw.build(
            [
                (
                    sys_.num(s.until_deg),
                    s.law,
                    None if s.lift_deg is None else math.radians(sys_.num(s.lift_deg)),
                )
                for s in joint.segments
            ]
        )
    except camlib.CamError as exc:
        raise CompileError(f"{label}: {exc}") from exc
    base = sys_.num(joint.base_radius_mm)
    roller = sys_.num(joint.roller_radius_mm) if joint.roller_radius_mm is not None else 0.0
    if joint.follower == "roller" and roller <= 0:
        raise CompileError(f"{label}: a roller follower needs roller_radius_mm")
    if joint.follower != "roller":
        roller = 0.0
    tip0, pivot0 = tip - centre, pivot - centre
    arm = tip - pivot
    length = float(np.linalg.norm(arm))
    if length < 1e-9:
        raise CompileError(f"{label}: the roller centre coincides with the follower pivot")
    got, wanted = float(np.linalg.norm(tip0)), base + roller
    if abs(got - wanted) > 1e-6 * max(wanted, 1.0):
        raise CompileError(
            f"{label}: in the reference pose the roller centre must sit {wanted:.4f} mm from the cam centre "
            f"(lift 0), but it is at {got:.4f} mm"
        )
    # A positive lift swings the roller away from the cam centre.
    away = float(arm[0] * tip0[1] - arm[1] * tip0[0])
    if abs(away) < 1e-9 * length * wanted:
        raise CompileError(
            f"{label}: the follower arm points at the cam centre, so it cannot be lifted"
        )
    sign = 1.0 if away > 0 else -1.0
    frame = float(np.linalg.norm(pivot0))
    lo = min(min(s.lift0, s.lift1) for s in law.segments)
    start = math.acos(
        max(-1.0, min(1.0, (frame**2 + length**2 - wanted**2) / (2 * frame * length)))
    )
    if start + lo <= 0 or start + law.max_lift >= math.pi:
        raise CompileError(
            f"{label}: the lift swings the follower arm through the line from the cam centre to its pivot"
        )
    pitch = camlib.profile_oscillating(law, tip0, pivot0, sign)
    tightest = camlib.min_curvature_radius(pitch)
    if joint.follower == "roller" and tightest <= roller:
        raise CompileError(
            f"{label}: the roller is larger than the tightest curve of the pitch curve (undercut)"
        )
    outline = camlib.profile_oscillating(law, tip0, pivot0, sign, roller)
    measure = Rot(follower, carrier)
    sys_.constraints.append(
        Scalar(
            [(sign, measure)],
            scale=sys_.scale,
            function=law,
            source=Rot(cam, carrier),
            label=label,
        )
    )
    sys_.cams.append(
        CamInfo(
            joint.id or label,
            cam,
            follower,
            carrier,
            centre,
            tip,
            _unit(np.array([-arm[1], arm[0]]) * sign, f"{label} arm"),
            joint.follower,
            roller,
            base,
            law,
            outline,
            motion="oscillating",
            pivot=pivot,
            sign=sign,
            measure=measure,
            pitch_min_radius=tightest,
        )
    )


def _compile_driver(sys_: System, d: int, driver: Driver, index: dict[str, int], spin_of) -> None:
    n = _joint_index(sys_.description, driver.joint)
    joint = sys_.description.joints[n]
    a, b = (index[x] for x in joint.between)
    L = sys_.scale
    auto = driver.range_deg == "auto"
    if driver.range_deg is not None:
        unit = "deg"
        lo, hi = (
            (-1.0, 1.0) if auto else (sys_.num(driver.range_deg[0]), sys_.num(driver.range_deg[1]))
        )
    else:
        unit = "mm"
        lo, hi = sys_.num(driver.range_mm[0]), sys_.num(driver.range_mm[1])
    if not lo < hi:
        raise CompileError(f"driver {d}: range must be [low, high] with low < high")
    if joint.type in ("revolute", "flexure"):
        if unit != "deg":
            raise CompileError(f"driver {d}: a {joint.type} joint is driven with range_deg")
        con = Scalar([(1.0, Rot(b, a))], scale=L, driver=d, label=f"driver {d}", is_driver=True)
    elif joint.type == "prismatic":
        if unit != "mm":
            raise CompileError(f"driver {d}: a prismatic joint is driven with range_mm")
        p = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), "driver axis")
        con = Scalar([(1.0, Proj(a, b, p, p, u))], driver=d, label=f"driver {d}", is_driver=True)
    elif joint.type == "spin":
        if unit != "deg":
            raise CompileError(f"driver {d}: a spin joint is driven with range_deg")
        con = Scalar(
            [(1.0, SpinTurn(spin_of[b].index))],
            scale=L,
            driver=d,
            label=f"driver {d}",
            is_driver=True,
        )
    else:
        raise CompileError(
            f"driver {d}: a {joint.type} joint cannot be driven; drive a revolute, prismatic or spin joint"
        )
    if auto and not sys_.flexures:
        raise CompileError(
            f"driver {d}: range 'auto' needs at least one flexure joint to set the limit"
        )
    keyframes: list[tuple[float, float]] = []
    if driver.wave == "keyframes":
        keyframes = [(sys_.num(t), sys_.num(f)) for t, f in driver.keyframes]
        times = [t for t, _ in keyframes]
        if abs(times[0]) > 1e-12 or abs(times[-1] - 1.0) > 1e-12:
            raise CompileError(f"driver {d}: keyframes run from cycle fraction 0 to 1")
        keyframes[0], keyframes[-1] = (0.0, keyframes[0][1]), (1.0, keyframes[-1][1])
        if any(t1 - t0 < 1e-9 for t0, t1 in pairwise(times)):
            raise CompileError(f"driver {d}: keyframe times must increase")
        if any(not -1e-12 <= f <= 1 + 1e-12 for _, f in keyframes):
            raise CompileError(
                f"driver {d}: keyframe values are fractions of the range, between 0 and 1"
            )
        if abs(keyframes[0][1] - keyframes[-1][1]) > 1e-12:
            raise CompileError(
                f"driver {d}: the last keyframe must return to the value of the first"
            )
        if len({round(f, 12) for _, f in keyframes}) < 2:
            raise CompileError(f"driver {d}: the keyframes never move the input")
    span = hi - lo
    whole_turns = unit == "deg" and not auto and abs(span / 360 - round(span / 360)) < 1e-9
    rotate = whole_turns and driver.wave == "linear"
    name = driver.name or f"{joint.between[1]}_{'angle_deg' if unit == 'deg' else 'travel_mm'}"
    sys_.drivers.append(con)
    sys_.programs.append(
        DriverProgram(
            name,
            unit,
            lo,
            hi,
            rotate,
            driver.wave,
            driver.phase_deg,
            driver.cycles,
            auto,
            tuple(keyframes),
            driver.ease,
        )
    )


def _output_fn(
    sys_: System, out: Output, index: dict[str, int], spin_of
) -> Callable[[np.ndarray], float]:
    lay = sys_.layout
    body = index[out.body]
    kind = out.kind
    if kind == "rotation":
        base = index[out.relative_to] if out.relative_to else GROUND_INDEX
        return lambda q: math.degrees(lay.theta(q, body) - lay.theta(q, base))
    if kind == "spin":
        if body not in spin_of:
            raise CompileError(f"output {out.name}: {out.body!r} is not a spin body")
        k = lay.spin_index(spin_of[body].index)
        return lambda q: math.degrees(q[k])
    if kind == "direction":
        p0, p1 = sys_.point(out.points[0]), sys_.point(out.points[1])

        def direction(q: np.ndarray) -> float:
            v = lay.world(q, body, p1) - lay.world(q, body, p0)
            return math.degrees(math.atan2(v[1], v[0]))

        return direction
    if kind == "distance":
        other = index[out.other] if out.other else GROUND_INDEX
        p0, p1 = sys_.point(out.points[0]), sys_.point(out.points[1])
        return lambda q: float(np.linalg.norm(lay.world(q, other, p1) - lay.world(q, body, p0)))
    p = sys_.point(out.point)
    if kind == "travel":
        u = _unit(sys_.point(out.axis[1]) - sys_.point(out.axis[0]), f"output {out.name} axis")
        if out.relative_to:
            base = index[out.relative_to]

            def travel(q: np.ndarray) -> float:
                c, s = math.cos(lay.theta(q, base)), math.sin(lay.theta(q, base))
                d = lay.world(q, body, p) - lay.world(q, base, p)
                return float(u @ np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]]))

            return travel
        return lambda q: float(u @ (lay.world(q, body, p) - p))
    axis = 0 if kind == "x" else 1
    return lambda q: float(lay.world(q, body, p)[axis])
