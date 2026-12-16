"""The spatial constraint solver (solver ``spatial``).

Rigid bodies in space, each with six coordinates, joined by revolute,
prismatic, spherical and fixed joints, rods, bevel gear meshes, declared
couplings and pre-curved tubes. As in the plane, the input is moved step by
step and Newton's method closes the joints from the previous pose, so the
mechanism stays on the assembly it was drawn in. See
``docs/kinematics/spatial.md``.

A pose is stored as a flat vector with twelve numbers per moving body: the
displacement of its reference origin, then its rotation matrix by rows.
Newton steps and velocities live in the tangent space, six numbers per body:
a translation and a small rotation vector, both in the world frame.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from junkyard import expr
from junkyard.kin.planar import SolveError
from junkyard.kin.system import FRAMES, CompileError, DriverProgram, resolve_params
from junkyard.models.description import GROUND, Description, Output
from junkyard.models.mechanism import MechanismRecord

GROUND_INDEX = 0
TOLERANCE = 1e-10
MAX_HALVINGS = 9
#: Largest move of a body in one accepted step: this fraction of the size, or this turn.
MOVE_CAP = 0.2
TURN_CAP = 0.5
RANK_TOLERANCE = 1e-7

SPATIAL_JOINTS = (
    "revolute",
    "prismatic",
    "spherical",
    "fixed",
    "rod",
    "gear_mesh",
    "couple",
    "arc",
)
SPATIAL_OUTPUTS = ("x", "y", "z", "distance", "travel", "joint", "angle")


# --- rotations -------------------------------------------------------------------


def skew(v: np.ndarray) -> np.ndarray:
    return np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])


def rot_exp(w: np.ndarray) -> np.ndarray:
    """Rotation matrix of the rotation vector ``w`` (Rodrigues)."""
    angle = float(np.linalg.norm(w))
    k = skew(w)
    if angle < 1e-9:
        return np.eye(3) + k + 0.5 * k @ k
    return np.eye(3) + math.sin(angle) / angle * k + (1 - math.cos(angle)) / angle**2 * k @ k


def rot_log(r: np.ndarray) -> np.ndarray:
    """Rotation vector of a rotation matrix (angle below 180 degrees)."""
    cos = min(1.0, max(-1.0, (float(np.trace(r)) - 1.0) / 2.0))
    angle = math.acos(cos)
    axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    if angle < 1e-7:
        return axis / 2.0
    return axis * angle / (2.0 * math.sin(angle))


def perpendiculars(u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors that make a right-handed frame (e1, e2, u)."""
    seed = np.array([1.0, 0.0, 0.0]) if abs(u[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = np.cross(u, seed)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(u, e1)


# --- poses -----------------------------------------------------------------------


class Layout:
    """Where each body's numbers sit in the pose vector and in the tangent vector."""

    def __init__(self, n_bodies: int, origins: np.ndarray) -> None:
        self.n_bodies = n_bodies
        self.origins = origins
        self.size = 12 * (n_bodies - 1)
        self.tsize = 6 * (n_bodies - 1)

    def zero(self) -> np.ndarray:
        q = np.zeros(self.size)
        for body in range(1, self.n_bodies):
            q[12 * (body - 1) + 3 : 12 * body] = np.eye(3).reshape(-1)
        return q

    def R(self, q: np.ndarray, body: int) -> np.ndarray:
        if body == GROUND_INDEX:
            return np.eye(3)
        b = 12 * (body - 1)
        return q[b + 3 : b + 12].reshape(3, 3)

    def t(self, q: np.ndarray, body: int) -> np.ndarray:
        if body == GROUND_INDEX:
            return np.zeros(3)
        b = 12 * (body - 1)
        return q[b : b + 3]

    def arm(self, q: np.ndarray, body: int, p: np.ndarray) -> np.ndarray:
        """The vector from the body's origin to its point ``p``, in the world."""
        return self.R(q, body) @ (p - self.origins[body])

    def world(self, q: np.ndarray, body: int, p: np.ndarray) -> np.ndarray:
        if body == GROUND_INDEX:
            return np.asarray(p, float)
        return self.origins[body] + self.t(q, body) + self.arm(q, body, p)

    def direction(self, q: np.ndarray, body: int, d: np.ndarray) -> np.ndarray:
        return self.R(q, body) @ d

    def step(self, q: np.ndarray, delta: np.ndarray) -> np.ndarray:
        """The pose after the tangent step ``delta``."""
        out = q.copy()
        for body in range(1, self.n_bodies):
            b, d = 12 * (body - 1), 6 * (body - 1)
            out[b : b + 3] += delta[d : d + 3]
            r = rot_exp(delta[d + 3 : d + 6]) @ q[b + 3 : b + 12].reshape(3, 3)
            out[b + 3 : b + 12] = r.reshape(-1)
        return out

    def rate(self, q: np.ndarray, delta: np.ndarray) -> np.ndarray:
        """The tangent vector ``delta`` as a rate of change of the pose vector."""
        out = np.zeros(self.size)
        for body in range(1, self.n_bodies):
            b, d = 12 * (body - 1), 6 * (body - 1)
            out[b : b + 3] = delta[d : d + 3]
            out[b + 3 : b + 12] = (skew(delta[d + 3 : d + 6]) @ self.R(q, body)).reshape(-1)
        return out

    # Rows of a Jacobian, in tangent coordinates.
    def add_point(self, row: np.ndarray, body: int, arm: np.ndarray, g: np.ndarray) -> None:
        """Add the derivative of ``g . x`` for a point of the body at ``arm`` from its origin."""
        if body == GROUND_INDEX:
            return
        d = 6 * (body - 1)
        row[d : d + 3] += g
        row[d + 3 : d + 6] += np.cross(arm, g)

    def add_dir(self, row: np.ndarray, body: int, direction: np.ndarray, g: np.ndarray) -> None:
        """Add the derivative of ``g . d`` for a direction ``d`` carried by the body."""
        if body == GROUND_INDEX:
            return
        d = 6 * (body - 1)
        row[d + 3 : d + 6] += np.cross(direction, g)


# --- measures: joint coordinates ---------------------------------------------------


class Measure:
    """A scalar read from a pose, zero in the reference pose, with its gradient."""

    turning = False

    def raw(self, lay: Layout, q: np.ndarray) -> float:
        raise NotImplementedError

    def row(self, lay: Layout, q: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def value(self, lay: Layout, q: np.ndarray) -> float:
        return self.raw(lay, q)

    def commit(self, lay: Layout, q: np.ndarray) -> None:
        pass

    def reset(self) -> None:
        pass


class Turn(Measure):
    """Angle of body ``b`` relative to body ``a`` about the axis ``u`` carried by ``a``,
    in radians. Whole turns are counted from the last accepted pose."""

    turning = True

    def __init__(self, a: int, b: int, u: np.ndarray) -> None:
        self.a, self.b, self.u = a, b, u
        self.e = perpendiculars(u)[0]
        self.last = 0.0

    def raw(self, lay: Layout, q: np.ndarray) -> float:
        u = lay.direction(q, self.a, self.u)
        ea, eb = lay.direction(q, self.a, self.e), lay.direction(q, self.b, self.e)
        return math.atan2(float(np.cross(ea, eb) @ u), float(ea @ eb))

    def value(self, lay: Layout, q: np.ndarray) -> float:
        return self.last + math.remainder(self.raw(lay, q) - self.last, 2 * math.pi)

    def row(self, lay: Layout, q: np.ndarray) -> np.ndarray:
        row = np.zeros(lay.tsize)
        u = lay.direction(q, self.a, self.u)
        if self.b != GROUND_INDEX:
            row[6 * (self.b - 1) + 3 : 6 * self.b] += u
        if self.a != GROUND_INDEX:
            row[6 * (self.a - 1) + 3 : 6 * self.a] -= u
        return row

    def commit(self, lay: Layout, q: np.ndarray) -> None:
        self.last = self.value(lay, q)

    def reset(self) -> None:
        self.last = 0.0


class Slide(Measure):
    """Displacement of body ``b`` along the axis ``u`` carried by ``a``, in millimetres."""

    def __init__(self, a: int, b: int, p: np.ndarray, u: np.ndarray) -> None:
        self.a, self.b, self.p, self.u = a, b, p, u

    def raw(self, lay: Layout, q: np.ndarray) -> float:
        u = lay.direction(q, self.a, self.u)
        return float(u @ (lay.world(q, self.b, self.p) - lay.world(q, self.a, self.p)))

    def row(self, lay: Layout, q: np.ndarray) -> np.ndarray:
        row = np.zeros(lay.tsize)
        u = lay.direction(q, self.a, self.u)
        gap = lay.world(q, self.b, self.p) - lay.world(q, self.a, self.p)
        lay.add_point(row, self.b, lay.arm(q, self.b, self.p), u)
        lay.add_point(row, self.a, lay.arm(q, self.a, self.p), -u)
        lay.add_dir(row, self.a, u, gap)
        return row


class Stretch(Measure):
    """Change of the distance between a point of ``a`` and a point of ``b``."""

    def __init__(self, a: int, pa: np.ndarray, b: int, pb: np.ndarray) -> None:
        self.a, self.pa, self.b, self.pb = a, pa, b, pb
        self.length = float(np.linalg.norm(pb - pa))

    def raw(self, lay: Layout, q: np.ndarray) -> float:
        gap = lay.world(q, self.b, self.pb) - lay.world(q, self.a, self.pa)
        return float(np.linalg.norm(gap)) - self.length

    def row(self, lay: Layout, q: np.ndarray) -> np.ndarray:
        row = np.zeros(lay.tsize)
        gap = lay.world(q, self.b, self.pb) - lay.world(q, self.a, self.pa)
        n = gap / max(float(np.linalg.norm(gap)), 1e-300)
        lay.add_point(row, self.b, lay.arm(q, self.b, self.pb), n)
        lay.add_point(row, self.a, lay.arm(q, self.a, self.pa), -n)
        return row


# --- constraints -------------------------------------------------------------------


class Constraint:
    rows = 1
    label = ""

    def residual(self, lay: Layout, q: np.ndarray, s: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def jacobian(self, lay: Layout, q: np.ndarray, s: np.ndarray) -> np.ndarray:
        raise NotImplementedError


class PointGap(Constraint):
    """A point of ``a`` and a point of ``b`` coincide."""

    rows = 3

    def __init__(self, a: int, pa: np.ndarray, b: int, pb: np.ndarray, label: str) -> None:
        self.a, self.pa, self.b, self.pb, self.label = a, pa, b, pb, label

    def residual(self, lay, q, s):
        return lay.world(q, self.b, self.pb) - lay.world(q, self.a, self.pa)

    def jacobian(self, lay, q, s):
        jac = np.zeros((3, lay.tsize))
        ra, rb = lay.arm(q, self.a, self.pa), lay.arm(q, self.b, self.pb)
        for k in range(3):
            g = np.zeros(3)
            g[k] = 1.0
            lay.add_point(jac[k], self.b, rb, g)
            lay.add_point(jac[k], self.a, ra, -g)
        return jac


class DirDot(Constraint):
    """A direction of ``a`` and a direction of ``b`` keep their scalar product."""

    def __init__(self, a, da, b, db, scale: float, label: str) -> None:
        self.a, self.da, self.b, self.db, self.scale, self.label = a, da, b, db, scale, label
        self.target = float(da @ db)

    def residual(self, lay, q, s):
        da, db = lay.direction(q, self.a, self.da), lay.direction(q, self.b, self.db)
        return np.array([self.scale * (float(da @ db) - self.target)])

    def jacobian(self, lay, q, s):
        jac = np.zeros((1, lay.tsize))
        da, db = lay.direction(q, self.a, self.da), lay.direction(q, self.b, self.db)
        lay.add_dir(jac[0], self.a, da, self.scale * db)
        lay.add_dir(jac[0], self.b, db, self.scale * da)
        return jac


class LineOff(Constraint):
    """A point of ``b`` stays in the plane through a point of ``a`` square to a direction of ``a``."""

    def __init__(self, a, e, pa, b, pb, label: str) -> None:
        self.a, self.e, self.pa, self.b, self.pb, self.label = a, e, pa, b, pb, label

    def residual(self, lay, q, s):
        e = lay.direction(q, self.a, self.e)
        return np.array(
            [float(e @ (lay.world(q, self.b, self.pb) - lay.world(q, self.a, self.pa)))]
        )

    def jacobian(self, lay, q, s):
        jac = np.zeros((1, lay.tsize))
        e = lay.direction(q, self.a, self.e)
        gap = lay.world(q, self.b, self.pb) - lay.world(q, self.a, self.pa)
        lay.add_point(jac[0], self.b, lay.arm(q, self.b, self.pb), e)
        lay.add_point(jac[0], self.a, lay.arm(q, self.a, self.pa), -e)
        lay.add_dir(jac[0], self.a, e, gap)
        return jac


class Scalar(Constraint):
    """A weighted sum of measures equals a driver's value (or zero)."""

    def __init__(self, terms, scale: float, label: str, driver: int | None = None) -> None:
        self.terms, self.scale, self.label, self.driver = terms, scale, label, driver

    def residual(self, lay, q, s):
        total = sum(c * m.value(lay, q) for c, m in self.terms)
        if self.driver is not None:
            total -= s[self.driver]
        return np.array([self.scale * total])

    def jacobian(self, lay, q, s):
        row = np.zeros(lay.tsize)
        for c, m in self.terms:
            row += c * m.row(lay, q)
        return (self.scale * row)[None, :]


class ArcLink(Constraint):
    """The tip of a pre-curved tube: where a circular arc of given radius, fed out
    by ``extend`` and rolled by ``turn``, puts the body it carries."""

    rows = 6

    def __init__(self, base, tip, start, end, frame, radius, length, extend, turn, scale, label):
        self.base, self.tip, self.start, self.end = base, tip, start, end
        self.frame = frame  # columns: bending side, binormal, guide axis (in the base body)
        self.radius, self.length = radius, length
        self.extend, self.turn = extend, turn
        self.scale, self.label = scale, label
        self.bodies = sorted(
            {base, tip, extend.a, extend.b, *((turn.a, turn.b) if turn else ())} - {GROUND_INDEX}
        )

    def shape(self, lay, q) -> tuple[float, float]:
        """Arc length and roll angle in this pose."""
        s = self.length + self.extend.value(lay, q)
        return s, (self.turn.value(lay, q) if self.turn else 0.0)

    def local(self, s: float, roll: float, fraction: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
        """Position and rotation, in the guide frame, at ``fraction`` of an arc of length ``s``."""
        bend = fraction * s / self.radius
        cr, sr = math.cos(roll), math.sin(roll)
        rz = np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]])
        cb, sb = math.cos(bend), math.sin(bend)
        ry = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]])
        return rz @ np.array([self.radius * (1 - cb), 0.0, self.radius * sb]), rz @ ry

    def curve(self, lay, q, points: int = 17) -> np.ndarray:
        s, roll = self.shape(lay, q)
        base = lay.R(q, self.base) @ self.frame
        origin = lay.world(q, self.base, self.start)
        return np.array(
            [origin + base @ self.local(s, roll, f)[0] for f in np.linspace(0.0, 1.0, points)]
        )

    def residual(self, lay, q, s):
        length, roll = self.shape(lay, q)
        pos, rot = self.local(length, roll)
        _, rot0 = self.local(self.length, 0.0)
        base = lay.R(q, self.base) @ self.frame
        want_p = lay.world(q, self.base, self.start) + base @ pos
        want_r = base @ rot @ rot0.T @ self.frame.T
        gap = lay.world(q, self.tip, self.end) - want_p
        twist = rot_log(lay.R(q, self.tip) @ want_r.T)
        return np.concatenate([gap, self.scale * twist])

    def jacobian(self, lay, q, s):
        jac = np.zeros((6, lay.tsize))
        eps = 1e-6
        for body in self.bodies:
            for k in range(6):
                delta = np.zeros(lay.tsize)
                col = 6 * (body - 1) + k
                h = eps * (self.scale if k < 3 else 1.0)
                delta[col] = h
                plus = self.residual(lay, lay.step(q, delta), s)
                minus = self.residual(lay, lay.step(q, -delta), s)
                jac[:, col] = (plus - minus) / (2 * h)
        return jac


# --- the compiled system ---------------------------------------------------------


@dataclass
class RodInfo:
    a: int
    pa: np.ndarray
    b: int
    pb: np.ndarray
    style: str
    width: float | None
    free: bool


@dataclass
class MeshInfo:
    label: str
    ratio: float  # turn of the second gear per turn of the first, about their own axes


@dataclass
class SpatialSystem:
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
    measures: dict[str, Measure] = field(default_factory=dict)  # by joint id
    rods: list[RodInfo] = field(default_factory=list)
    arcs: list[ArcLink] = field(default_factory=list)
    gear_meshes: list[MeshInfo] = field(default_factory=list)
    traces: list[tuple[str, int, np.ndarray]] = field(default_factory=list)
    outputs: list[tuple[Output, object]] = field(default_factory=list)
    joint_constraint_count: list[int] = field(default_factory=list)

    spatial = True
    # What the shared analysis asks of any system.
    elastic = False
    stepping = False
    nonsmooth = False
    hidden = 0
    spins: tuple = ()
    cams: tuple = ()
    genevas: tuple = ()
    flexures: tuple = ()
    beams: tuple = ()
    belt_loops: tuple = ()

    def index(self, body: str) -> int:
        return self.body_ids.index(body)

    def point(self, name: str) -> np.ndarray:
        if name not in self.points:
            raise CompileError(f"unknown point {name!r}")
        return self.points[name]

    def num(self, expression) -> float:
        try:
            return expr.number(expression, self.names)
        except expr.ExprError as exc:
            raise CompileError(str(exc)) from exc

    def whole(self, expression, what: str) -> int:
        value = self.num(expression)
        if abs(value - round(value)) > 1e-9:
            raise CompileError(f"{what} must be a whole number, got {value:g}")
        return round(value)

    @property
    def grubler(self) -> int:
        return 6 * (self.layout.n_bodies - 1) - sum(self.joint_constraint_count)

    @property
    def turns(self) -> list[Measure]:
        return [m for m in self._all_measures if m.turning]

    @property
    def _all_measures(self) -> list[Measure]:
        seen: dict[int, Measure] = {}
        for con in (*self.constraints, *self.drivers):
            for _, m in getattr(con, "terms", ()):
                seen[id(m)] = m
            for m in (getattr(con, "extend", None), getattr(con, "turn", None)):
                if m is not None:
                    seen[id(m)] = m
        for m in self.measures.values():
            seen[id(m)] = m
        return list(seen.values())


def _unit(v: np.ndarray, what: str) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise CompileError(f"{what}: the two points coincide")
    return v / n


def compile_spatial(
    record: MechanismRecord, description: Description, overrides: dict[str, float] | None = None
) -> SpatialSystem:
    params = resolve_params(record, overrides)
    names: dict[str, object] = dict(params)
    points: dict[str, np.ndarray] = {}
    try:
        for name, formula in description.derived.items():
            if name in names:
                raise CompileError(f"derived value {name!r} has the same name as a parameter")
            names[name] = expr.number(formula, names)
        for name, formula in description.points.items():
            if name in names:
                raise CompileError(
                    f"point {name!r} has the same name as a parameter or derived value"
                )
            p = expr.point(list(formula) if isinstance(formula, tuple) else formula, names)
            if len(p) != 3:
                raise CompileError(
                    f"point {name!r}: a spatial description writes its points as [x, y, z]"
                )
            names[name] = p
            points[name] = np.array(p)
    except expr.ExprError as exc:
        raise CompileError(str(exc)) from exc

    body_ids = [GROUND] + [b.id for b in description.bodies if b.id != GROUND]
    index = {b: i for i, b in enumerate(body_ids)}

    def pt(name: str) -> np.ndarray:
        if name not in points:
            raise CompileError(f"unknown point {name!r}")
        return points[name]

    carried: dict[int, list[np.ndarray]] = {i: [] for i in range(len(body_ids))}
    for body in description.bodies:
        for shape in body.all_shapes():
            for name in shape_points(shape):
                carried[index[body.id]].append(pt(name))
    for joint in description.joints:
        at = getattr(joint, "at", None)
        if isinstance(at, str):
            for b in joint.between:
                carried[index[b]].append(pt(at))
        elif isinstance(at, tuple):
            for b, name in zip(joint.between, at, strict=True):
                carried[index[b]].append(pt(name))
    origins = np.zeros((len(body_ids), 3))
    for i, pts in carried.items():
        if i != GROUND_INDEX and pts:
            origins[i] = np.mean(pts, axis=0)

    all_pts = np.array(list(points.values())) if points else np.zeros((1, 3))
    scale = max(float(np.linalg.norm(all_pts.max(axis=0) - all_pts.min(axis=0))), 1.0)
    sys_ = SpatialSystem(
        record, description, params, names, points, body_ids, Layout(len(body_ids), origins), scale
    )

    # Joints that others refer to come first in the file or later: compile in two
    # passes, the plain joints, then those that name other joints.
    later = []
    counts: dict[int, int] = {}
    for n, joint in enumerate(description.joints):
        label = joint.id or f"joint {n} ({joint.type})"
        if joint.type not in SPATIAL_JOINTS:
            raise CompileError(
                f"{label}: a spatial mechanism is made of {', '.join(SPATIAL_JOINTS)} joints"
            )
        if joint.type in ("couple", "arc"):
            later.append((n, joint, label))
            continue
        before = len(sys_.constraints)
        _compile_joint(sys_, joint, label, index)
        counts[n] = sum(c.rows for c in sys_.constraints[before:])
    for n, joint, label in later:
        before = len(sys_.constraints)
        _compile_linked(sys_, joint, label, index)
        counts[n] = sum(c.rows for c in sys_.constraints[before:])
    sys_.joint_constraint_count = [counts[n] for n in range(len(description.joints))]

    for d, driver in enumerate(description.drivers):
        _compile_driver(sys_, d, driver)
    for trace in description.trace:
        sys_.traces.append(
            (trace.name or f"{trace.body}_{trace.point}", index[trace.body], pt(trace.point))
        )
    for output in description.outputs:
        sys_.outputs.append((output, _output_fn(sys_, output, index)))
    return sys_


def shape_points(shape) -> list[str]:
    kind = shape.kind
    value = getattr(shape, kind)
    if kind in ("bar", "plate"):
        return list(value)
    if kind in ("disc", "pulley", "bevel"):
        return [value.center]
    raise CompileError(
        f"a spatial body is drawn with bar, plate, disc and bevel shapes, not {kind!r}"
    )


def _measure_of(sys_: SpatialSystem, ref, label: str) -> Measure:
    if ref not in sys_.measures:
        raise CompileError(
            f"{label}: {ref!r} is not the id of a revolute or prismatic joint or of a rod"
        )
    return sys_.measures[ref]


def _compile_joint(sys_: SpatialSystem, joint, label: str, index: dict[str, int]) -> None:
    a, b = (index[x] for x in joint.between)
    L = sys_.scale
    add = sys_.constraints.append
    if joint.type == "revolute":
        if joint.axis is None:
            raise CompileError(f"{label}: a spatial revolute joint needs its 'axis'")
        p = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} axis")
        e1, e2 = perpendiculars(u)
        add(PointGap(a, p, b, p, label))
        add(DirDot(a, u, b, e1, L, label))
        add(DirDot(a, u, b, e2, L, label))
        if joint.id:
            sys_.measures[joint.id] = Turn(a, b, u)
    elif joint.type == "prismatic":
        p = sys_.point(joint.at)
        u = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} axis")
        e1, e2 = perpendiculars(u)
        add(LineOff(a, e1, p, b, p, label))
        add(LineOff(a, e2, p, b, p, label))
        add(DirDot(a, e1, b, e2, L, label))
        add(DirDot(a, e2, b, u, L, label))
        add(DirDot(a, u, b, e1, L, label))
        if joint.id:
            sys_.measures[joint.id] = Slide(a, b, p, u)
    elif joint.type == "spherical":
        p = sys_.point(joint.at)
        add(PointGap(a, p, b, p, label))
    elif joint.type == "fixed":
        p = sys_.layout.origins[b] if b != GROUND_INDEX else sys_.layout.origins[a]
        x, y, z = np.eye(3)
        add(PointGap(a, p, b, p, label))
        add(DirDot(a, x, b, y, L, label))
        add(DirDot(a, y, b, z, L, label))
        add(DirDot(a, z, b, x, L, label))
    elif joint.type == "rod":
        pa, pb = sys_.point(joint.at[0]), sys_.point(joint.at[1])
        _unit(pb - pa, f"{label}")
        measure = Stretch(a, pa, b, pb)
        width = sys_.num(joint.width_mm) if joint.width_mm is not None else None
        sys_.rods.append(RodInfo(a, pa, b, pb, joint.style, width, joint.free))
        if joint.id:
            sys_.measures[joint.id] = measure
        driven = any(d.joint == joint.id for d in sys_.description.drivers) and joint.id
        if joint.free and driven:
            raise CompileError(f"{label}: a free rod constrains nothing and cannot be driven")
        if not joint.free and not driven:
            add(Scalar([(1.0, measure)], 1.0, label))
    elif joint.type == "gear_mesh":
        _compile_mesh(sys_, joint, label, a, b, index)


def _compile_mesh(sys_: SpatialSystem, joint, label: str, a: int, b: int, index) -> None:
    if joint.axes is None or joint.pitch is None:
        raise CompileError(f"{label}: a spatial gear mesh needs 'axes' and the 'pitch' point")
    carrier = index[joint.carrier]
    pitch = sys_.point(joint.pitch)
    turns, speeds, radii = [], [], []
    for body, centre, axis in zip((a, b), joint.at, joint.axes, strict=True):
        c = sys_.point(centre)
        u = _unit(sys_.point(axis[1]) - sys_.point(axis[0]), f"{label} axis")
        arm = pitch - c
        arm = arm - (arm @ u) * u
        if float(np.linalg.norm(arm)) < 1e-9 * sys_.scale:
            raise CompileError(f"{label}: the pitch point lies on a gear axis")
        turns.append(Turn(carrier, body, u))
        speeds.append(np.cross(u, arm))  # speed of the gear's pitch point per unit turn rate
        radii.append(float(np.linalg.norm(arm)))
    na, nb = (sys_.whole(t, "teeth") for t in joint.teeth)
    if abs(radii[0] * nb - radii[1] * na) > 1e-6 * max(radii) * max(na, nb):
        raise CompileError(
            f"{label}: the pitch point is {radii[0]:.6g} and {radii[1]:.6g} mm from the two axes, "
            f"which does not match {na} and {nb} teeth"
        )
    cos = float(speeds[0] @ speeds[1]) / (radii[0] * radii[1])
    if abs(abs(cos) - 1.0) > 1e-6:
        raise CompileError(
            f"{label}: at the pitch point the two gears do not move along the same line"
        )
    sign = 1.0 if cos > 0 else -1.0
    # No slip at the pitch point: r_a * turn_a = sign * r_b * turn_b.
    sys_.constraints.append(
        Scalar([(radii[0], turns[0]), (-sign * radii[1], turns[1])], 1.0, label)
    )
    sys_.gear_meshes.append(MeshInfo(label, sign * na / nb))


def _compile_linked(sys_: SpatialSystem, joint, label: str, index: dict[str, int]) -> None:
    if joint.type == "couple":
        terms = [(sys_.num(c), _measure_of(sys_, ref, label)) for ref, c in joint.terms]
        size = max(abs(c) for c, _ in terms)
        if size < 1e-12:
            raise CompileError(f"{label}: every coefficient is zero")
        turning = all(m.turning for _, m in terms)
        sys_.constraints.append(Scalar(terms, sys_.scale / size if turning else 1.0, label))
        return
    base, tip = (index[x] for x in joint.between)
    start, end = sys_.point(joint.start), sys_.point(joint.end)
    w = _unit(sys_.point(joint.axis[1]) - sys_.point(joint.axis[0]), f"{label} axis")
    side = sys_.point(joint.toward) - start
    side = side - (side @ w) * w
    u = _unit(side, f"{label}: 'toward' must lie off the guide axis;")
    frame = np.column_stack([u, np.cross(w, u), w])
    radius, length = sys_.num(joint.radius_mm), sys_.num(joint.length_mm)
    if radius <= 0 or length < 0:
        raise CompileError(f"{label}: radius_mm must be positive and length_mm not negative")
    extend = _measure_of(sys_, joint.extend, label)
    turn = _measure_of(sys_, joint.turn, label) if joint.turn else None
    if extend.turning or (turn is not None and not turn.turning):
        raise CompileError(f"{label}: 'extend' names a sliding joint and 'turn' a turning one")
    arc = ArcLink(base, tip, start, end, frame, radius, length, extend, turn, sys_.scale, label)
    arc.width = sys_.num(joint.width_mm) if joint.width_mm is not None else None
    sys_.constraints.append(arc)
    sys_.arcs.append(arc)


def _compile_driver(sys_: SpatialSystem, d: int, driver) -> None:
    if isinstance(driver.joint, int):
        raise CompileError(f"driver {d}: name the joint by its id in a spatial description")
    measure = _measure_of(sys_, driver.joint, f"driver {d}")
    if driver.range_deg == "auto":
        raise CompileError(f"driver {d}: range 'auto' is for flexures")
    if driver.range_deg is not None:
        unit = "deg"
        lo, hi = sys_.num(driver.range_deg[0]), sys_.num(driver.range_deg[1])
    else:
        unit = "mm"
        lo, hi = sys_.num(driver.range_mm[0]), sys_.num(driver.range_mm[1])
    if measure.turning != (unit == "deg"):
        raise CompileError(
            f"driver {d}: a turning joint is driven with range_deg, a slide or a rod with range_mm"
        )
    if not lo < hi:
        raise CompileError(f"driver {d}: range must be [low, high] with low < high")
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
    whole_turns = unit == "deg" and abs(span / 360 - round(span / 360)) < 1e-9
    rotate = whole_turns and driver.wave == "linear"
    name = driver.name or f"{driver.joint}_{'angle_deg' if unit == 'deg' else 'travel_mm'}"
    sys_.drivers.append(
        Scalar([(1.0, measure)], sys_.scale if unit == "deg" else 1.0, f"driver {d}", driver=d)
    )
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
            False,
            tuple(keyframes),
            driver.ease,
        )
    )


def _output_fn(sys_: SpatialSystem, out: Output, index: dict[str, int]):
    lay = sys_.layout
    kind = out.kind
    if kind not in SPATIAL_OUTPUTS:
        raise CompileError(
            f"output {out.name}: a spatial mechanism measures {', '.join(SPATIAL_OUTPUTS)}"
        )
    if kind == "joint":
        measure = _measure_of(sys_, out.joint, f"output {out.name}")
        if measure.turning != out.name.endswith("_deg"):
            raise CompileError(
                f"output {out.name}: a turning joint is measured in _deg, a slide or rod in _mm"
            )
        factor = 180.0 / math.pi if measure.turning else 1.0
        if out.minus is not None:
            other = _measure_of(sys_, out.minus, f"output {out.name}")
            if other.turning != measure.turning:
                raise CompileError(f"output {out.name}: 'minus' names a joint of the other kind")
            return lambda q: factor * (measure.raw(lay, q) - other.raw(lay, q))
        return lambda q: factor * measure.raw(lay, q)
    body = index[out.body]
    if kind == "distance":
        other = index[out.other] if out.other else GROUND_INDEX
        p0, p1 = sys_.point(out.points[0]), sys_.point(out.points[1])
        return lambda q: float(np.linalg.norm(lay.world(q, other, p1) - lay.world(q, body, p0)))
    if kind == "angle":
        base = index[out.relative_to] if out.relative_to else GROUND_INDEX
        v = _unit(sys_.point(out.points[1]) - sys_.point(out.points[0]), f"output {out.name}")
        w = _unit(sys_.point(out.axis[1]) - sys_.point(out.axis[0]), f"output {out.name} axis")

        def angle(q: np.ndarray) -> float:
            a, b = lay.direction(q, body, v), lay.direction(q, base, w)
            return math.degrees(math.atan2(float(np.linalg.norm(np.cross(a, b))), float(a @ b)))

        return angle
    p = sys_.point(out.point)
    if kind == "travel":
        u = _unit(sys_.point(out.axis[1]) - sys_.point(out.axis[0]), f"output {out.name} axis")
        base = index[out.relative_to] if out.relative_to else GROUND_INDEX
        return lambda q: float(
            lay.direction(q, base, u) @ (lay.world(q, body, p) - lay.world(q, base, p))
        )
    axis = "xyz".index(kind)
    return lambda q: float(lay.world(q, body, p)[axis])


# --- solving ---------------------------------------------------------------------


@dataclass
class Solution:
    system: SpatialSystem
    inputs: np.ndarray  # (frames + 1, n_drivers), user units
    q: np.ndarray  # (frames + 1, size)
    residual: np.ndarray
    mobility: np.ndarray
    conditioning: np.ndarray
    velocity: np.ndarray  # (frames + 1, size): rate of the pose vector per unit of input 0
    tangent: np.ndarray  # (frames + 1, tsize): the same rate as translations and turn rates
    halvings: int = 0
    notes: list[str] = field(default_factory=list)
    effort: np.ndarray | None = None
    energy: np.ndarray | None = None

    @property
    def frames(self) -> int:
        return len(self.q) - 1

    def world(self, frame: int, body: int, p: np.ndarray) -> np.ndarray:
        return self.system.layout.world(self.q[frame], body, p)


def _weights(system: SpatialSystem) -> np.ndarray:
    """Turn rotations into lengths so every tangent coordinate has the same unit."""
    w = np.ones(system.layout.tsize)
    for body in range(1, system.layout.n_bodies):
        w[6 * (body - 1) + 3 : 6 * body] = 1.0 / system.scale
    return w


def _assemble(system: SpatialSystem, q, s, with_drivers: bool = True):
    lay = system.layout
    cons = system.constraints + (system.drivers if with_drivers else [])
    if not cons:
        return np.zeros(0), np.zeros((0, lay.tsize))
    r = np.concatenate([c.residual(lay, q, s) for c in cons])
    jac = np.vstack([c.jacobian(lay, q, s) for c in cons])
    return r, jac


def _newton(system: SpatialSystem, q0, s, weights, max_iter: int = 30):
    lay = system.layout
    q = q0
    tol = TOLERANCE * system.scale
    cap = 0.5 * system.scale
    for _ in range(max_iter):
        r, jac = _assemble(system, q, s)
        if not np.all(np.isfinite(r)):
            return q, False
        if np.max(np.abs(r), initial=0.0) < tol:
            return q, True
        step = np.linalg.lstsq(jac * weights, -r, rcond=None)[0]
        biggest = float(np.max(np.abs(step), initial=0.0))
        if biggest > cap:
            step *= cap / biggest
        q = lay.step(q, step * weights)
    r, _ = _assemble(system, q, s)
    return q, bool(np.max(np.abs(r), initial=0.0) < tol)


def _moved(system: SpatialSystem, q0, q1) -> tuple[float, float]:
    """Largest translation (as a fraction of the size) and turn of any body between two poses."""
    lay = system.layout
    far, turn = 0.0, 0.0
    for body in range(1, lay.n_bodies):
        far = max(far, float(np.linalg.norm(lay.t(q1, body) - lay.t(q0, body))))
        turn = max(turn, float(np.linalg.norm(rot_log(lay.R(q1, body) @ lay.R(q0, body).T))))
    return far / system.scale, turn


def _advance(system: SpatialSystem, q, s0, s1, weights):
    """Move the inputs from ``s0`` to ``s1``, halving the step when Newton fails or jumps."""
    lay = system.layout
    halvings = 0
    done, piece = 0.0, 1.0
    while done < 1.0 - 1e-12:
        piece = min(piece, 1.0 - done)
        s = s0 + (done + piece) * (s1 - s0)
        new, ok = _newton(system, q, s, weights)
        if ok:
            far, turn = _moved(system, q, new)
            ok = far <= MOVE_CAP and turn <= TURN_CAP
            jumped = not ok
        else:
            jumped = False
        if not ok:
            halvings += 1
            piece /= 2
            if piece < 2.0**-MAX_HALVINGS:
                if jumped:
                    raise SolveError(
                        "branch_jump",
                        "the bodies jump between two input values however small the step "
                        "(the mechanism passes through a position where it can flip)",
                    )
                raise SolveError(
                    "no_solution",
                    "the joints cannot be closed here: the mechanism locks or comes apart",
                )
            continue
        q = new
        for m in system.turns:
            m.commit(lay, q)
        done += piece
        piece *= 2
    return q, halvings


def _rank(matrix: np.ndarray) -> int:
    if matrix.size == 0:
        return 0
    sv = np.linalg.svd(matrix, compute_uv=False)
    return int(np.sum(sv > RANK_TOLERANCE * max(sv[0], 1e-300)))


def _diagnostics(system: SpatialSystem, q, s, weights):
    lay = system.layout
    r, jac = _assemble(system, q, s, with_drivers=False)
    mobility = lay.tsize - _rank(jac * weights)
    rd, jd = _assemble(system, q, s)
    full = jd * weights
    sv = np.linalg.svd(full, compute_uv=False) if full.size else np.ones(1)
    cond = float(sv[lay.tsize - 1] / sv[0]) if len(sv) >= lay.tsize else 0.0
    tangent = np.zeros(lay.tsize)
    if system.drivers:
        rhs = np.zeros(len(rd))
        rhs[len(r)] = system.drivers[0].scale
        tangent = np.linalg.lstsq(full, rhs, rcond=None)[0] * weights
    return float(np.max(np.abs(rd), initial=0.0)), mobility, cond, tangent


def reference_errors(system: SpatialSystem) -> list[tuple[str, float]]:
    lay = system.layout
    q, s = lay.zero(), np.zeros(len(system.drivers))
    out = []
    for c in system.constraints:
        err = float(np.max(np.abs(c.residual(lay, q, s))))
        if err > 1e-6 * system.scale:
            out.append((c.label, err))
    return out


def solve(system: SpatialSystem, frames: int = FRAMES) -> Solution:
    """Solve every frame of the input cycle."""
    lay = system.layout
    weights = _weights(system)
    errors = reference_errors(system)
    if errors:
        worst = max(errors, key=lambda e: e[1])
        raise SolveError(
            "reference_pose",
            f"the reference pose does not satisfy {worst[0]} (off by {worst[1]:.4g} mm); "
            "check the points that joint uses",
        )
    for m in system._all_measures:
        m.reset()
    user = np.stack([p.values(frames) for p in system.programs], axis=1)
    internal = np.stack([p.to_internal(user[:, d]) for d, p in enumerate(system.programs)], axis=1)

    q = lay.zero()
    total = 0
    try:
        q, h = _advance(system, q, np.zeros(len(system.drivers)), internal[0], weights)
        total += h
    except SolveError as exc:
        raise SolveError(
            exc.code, f"could not reach the start of the input range: {exc.message}", 0
        ) from exc

    qs = np.zeros((frames + 1, lay.size))
    residual = np.zeros(frames + 1)
    mobility = np.zeros(frames + 1, dtype=int)
    conditioning = np.zeros(frames + 1)
    velocity = np.zeros((frames + 1, lay.size))
    tangent = np.zeros((frames + 1, lay.tsize))
    for k in range(frames + 1):
        if k:
            try:
                q, h = _advance(system, q, internal[k - 1], internal[k], weights)
            except SolveError as exc:
                where = ", ".join(
                    f"{p.name} = {v:.2f}" for p, v in zip(system.programs, user[k], strict=True)
                )
                raise SolveError(
                    exc.code,
                    f"frame {k} of {frames} ({where}): {exc.message}",
                    k,
                    [float(v) for v in user[k]],
                ) from exc
            total += h
        qs[k] = q
        residual[k], mobility[k], conditioning[k], tangent[k] = _diagnostics(
            system, q, internal[k], weights
        )
        velocity[k] = lay.rate(q, tangent[k])
    return Solution(system, user, qs, residual, mobility, conditioning, velocity, tangent, total)


def flatten_path(path: np.ndarray) -> np.ndarray:
    """A path in space laid in its own best plane: exact for a path that is flat."""
    pts = np.asarray(path, float)
    centred = pts - pts.mean(axis=0)
    if float(np.abs(centred).max(initial=0.0)) < 1e-12:
        return centred[:, :2]
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    flat = centred @ vt[:2].T
    # A fixed handedness and sign, so the same path always gives the same picture.
    for axis in range(2):
        k = int(np.argmax(np.abs(flat[:, axis])))
        if flat[k, axis] < 0:
            flat[:, axis] = -flat[:, axis]
    return flat


def out_of_plane(path: np.ndarray) -> float:
    """Thickness of a path across its best plane, in millimetres."""
    pts = np.asarray(path, float)
    centred = pts - pts.mean(axis=0)
    if float(np.abs(centred).max(initial=0.0)) < 1e-12:
        return 0.0
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    across = centred @ vt[2]
    return float(across.max() - across.min())
