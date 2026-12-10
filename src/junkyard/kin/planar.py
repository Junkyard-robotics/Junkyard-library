"""The planar constraint solver (solver ``planar``).

Given a compiled system, move the input through its range and find, at every
step, the pose of every body that satisfies all joints. Method: Newton
iteration on the constraint equations, started from the previous step
(continuation), with the step halved whenever the solution would jump.
Because each step starts from its neighbour, the mechanism stays on the
assembly branch it was drawn in.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from junkyard.kin.constraints import GROUND_INDEX
from junkyard.kin.event import EventError
from junkyard.kin.system import FRAMES, System

#: Residual accepted as "the joints close", as a fraction of the mechanism size.
TOLERANCE = 1e-10
#: A step is halved at most this many times before the solver gives up.
MAX_HALVINGS = 9
#: Largest move of any coordinate in one accepted step, as a fraction of the size.
MOVE_CAP = 0.12
#: Singular values below this fraction of the largest count as zero.
RANK_TOLERANCE = 1e-7


class SolveError(Exception):
    """The mechanism could not be moved through its input range."""

    def __init__(
        self, code: str, message: str, frame: int | None = None, inputs: list[float] | None = None
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.frame = frame
        self.inputs = inputs


@dataclass
class Solution:
    system: System
    inputs: np.ndarray  # (frames + 1, n_drivers), user units
    q: np.ndarray  # (frames + 1, size)
    residual: np.ndarray  # (frames + 1,) largest joint error, mm
    mobility: np.ndarray  # (frames + 1,) degrees of freedom left by the joints
    conditioning: np.ndarray  # (frames + 1,) smallest / largest singular value with drivers
    velocity: np.ndarray  # (frames + 1, size) dq / d(input 0), scaled coordinates
    halvings: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def frames(self) -> int:
        return len(self.q) - 1

    def world(self, frame: int, body: int, p: np.ndarray) -> np.ndarray:
        return self.system.layout.world(self.q[frame], body, p)

    def pose(self, frame: int, body: int) -> tuple[float, float, float]:
        """Position of the body's reference origin and its rotation."""
        lay = self.system.layout
        c = lay.origins[body]
        if body == GROUND_INDEX:
            return float(c[0]), float(c[1]), 0.0
        b = lay.base(body)
        q = self.q[frame]
        return float(c[0] + q[b]), float(c[1] + q[b + 1]), float(q[b + 2])

    def spin(self, frame: int, spin_index: int) -> float:
        return float(self.q[frame][self.system.layout.spin_index(spin_index)])


def _weights(system: System) -> np.ndarray:
    """Scale angles by the mechanism size so every coordinate is a length."""
    lay = system.layout
    w = np.ones(lay.size)
    for body in range(1, lay.n_bodies):
        w[lay.base(body) + 2] = system.scale
    for k in range(lay.n_spins):
        w[lay.spin_index(k)] = system.scale
    return w


def _assemble(system: System, q: np.ndarray, s: np.ndarray, with_drivers: bool = True):
    lay = system.layout
    cons = system.constraints + (system.drivers if with_drivers else [])
    r = np.concatenate([c.residual(lay, q, s) for c in cons]) if cons else np.zeros(0)
    jac = np.vstack([c.jacobian(lay, q, s) for c in cons]) if cons else np.zeros((0, lay.size))
    return r, jac


def _newton(system: System, q0: np.ndarray, s: np.ndarray, weights: np.ndarray, max_iter: int = 30):
    """Returns (q, converged, first iterate)."""
    q = q0.copy()
    first = None
    tol = TOLERANCE * system.scale
    cap = 0.5 * system.scale
    for _ in range(max_iter):
        r, jac = _assemble(system, q, s)
        if not np.all(np.isfinite(r)):
            return q, False, first
        if np.max(np.abs(r), initial=0.0) < tol:
            return q, True, (q if first is None else first)
        step = np.linalg.lstsq(jac / weights, -r, rcond=None)[0]
        biggest = float(np.max(np.abs(step), initial=0.0))
        if biggest > cap:
            step *= cap / biggest
        q = q + step / weights
        if first is None:
            first = q.copy()
    r, _ = _assemble(system, q, s)
    return q, bool(np.max(np.abs(r), initial=0.0) < tol), first


def _snapshot(system: System):
    return [m.snapshot() for m in system.stateful]


def _restore(system: System, state) -> None:
    for m, st in zip(system.stateful, state, strict=True):
        m.restore(st)


def _commit(system: System, q: np.ndarray) -> None:
    for m in system.stateful:
        m.commit(system.layout, q)


def _advance(
    system: System, q: np.ndarray, s0: np.ndarray, s1: np.ndarray, weights: np.ndarray, smooth: bool
):
    """Move the inputs from s0 to s1. Returns (q, halvings used)."""
    t, h, worst = 0.0, 1.0, 0
    halvings = 0
    while t < 1.0 - 1e-12:
        h = min(h, 1.0 - t)
        s = s0 + (t + h) * (s1 - s0)
        try:
            new, ok, first = _newton(system, q, s, weights)
        except EventError as exc:
            raise SolveError("event", str(exc)) from exc
        if ok:
            move = float(np.max(np.abs((new - q) * weights), initial=0.0))
            predicted = float(np.linalg.norm((first - q) * weights))
            corrected = float(np.linalg.norm((new - first) * weights))
            ok = move <= MOVE_CAP * system.scale
            if ok and smooth:
                ok = corrected <= 0.6 * predicted + 1e-9 * system.scale
        if ok:
            q = new
            try:
                _commit(system, q)
            except EventError as exc:
                raise SolveError("event", str(exc)) from exc
            t += h
            h *= 2.0
            continue
        halvings += 1
        worst = max(worst, halvings)
        h /= 2.0
        if h < 2.0**-MAX_HALVINGS:
            raise SolveError(
                "no_solution" if not _newton(system, q, s, weights)[1] else "branch_jump",
                "the joints cannot follow the input here (a limit position, or the mechanism would jump to another assembly)",
            )
    return q, halvings


def _rank(matrix: np.ndarray) -> int:
    if matrix.size == 0:
        return 0
    sv = np.linalg.svd(matrix, compute_uv=False)
    return int(np.sum(sv > RANK_TOLERANCE * max(sv[0], 1e-300)))


def _frame_diagnostics(system: System, q: np.ndarray, s: np.ndarray, weights: np.ndarray):
    r, jac = _assemble(system, q, s, with_drivers=False)
    scaled = jac / weights
    mobility = system.layout.size - _rank(scaled)
    rd, jd = _assemble(system, q, s)
    full = jd / weights
    sv = np.linalg.svd(full, compute_uv=False) if full.size else np.ones(1)
    cond = (
        float(sv[min(len(sv), system.layout.size) - 1] / sv[0])
        if len(sv) >= system.layout.size
        else 0.0
    )
    rhs = np.zeros(len(rd))
    velocity = np.zeros(system.layout.size)
    if system.drivers:
        rhs[len(r)] = system.drivers[0].scale
        velocity = np.linalg.lstsq(full, rhs, rcond=None)[0]
    return float(np.max(np.abs(rd), initial=0.0)), mobility, cond, velocity / weights


def reference_errors(system: System) -> list[tuple[str, float]]:
    """Joints that are not closed in the reference pose, with their error in mm."""
    q = np.zeros(system.layout.size)
    s = np.zeros(len(system.drivers))
    out = []
    for c in system.constraints:
        err = float(np.max(np.abs(c.residual(system.layout, q, s))))
        if err > 1e-6 * system.scale:
            out.append((c.label, err))
    return out


def _resolve_auto(system: System, weights: np.ndarray) -> None:
    """Set 'auto' driver ranges to where the first flexure reaches its strain limit."""
    cap_deg, step_deg = 75.0, 0.5
    for d, program in enumerate(system.programs):
        if not program.auto:
            continue
        limits = []
        for direction in (-1.0, 1.0):
            q = np.zeros(system.layout.size)
            s = np.zeros(len(system.drivers))
            reached = 0.0
            while reached < cap_deg:
                target = s.copy()
                target[d] = math.radians(direction * (reached + step_deg))
                try:
                    new, _ = _advance(system, q, s, target, weights, smooth=True)
                except SolveError:
                    break
                usage = max(
                    abs(f.measure.value(system.layout, new)) / f.props.max_angle_rad
                    for f in system.flexures
                )
                if usage > 1.0:
                    # Linear interpolation inside the last half-degree is plenty.
                    before = max(
                        abs(f.measure.value(system.layout, q)) / f.props.max_angle_rad
                        for f in system.flexures
                    )
                    reached += step_deg * (1.0 - before) / max(usage - before, 1e-12)
                    break
                q, s = new, target
                reached += step_deg
            limits.append(math.floor(min(reached, cap_deg) * 100) / 100)
        if min(limits) <= 0:
            raise SolveError("no_range", "the flexure cannot move at all within its strain limit")
        program.lo, program.hi = -limits[0], limits[1]


def solve(system: System, frames: int = FRAMES) -> Solution:
    """Solve every frame of the input cycle."""
    weights = _weights(system)
    errors = reference_errors(system)
    if errors:
        worst = max(errors, key=lambda e: e[1])
        raise SolveError(
            "reference_pose",
            f"the reference pose does not satisfy {worst[0]} (off by {worst[1]:.4g} mm); "
            "check the points that joint uses",
        )
    smooth = not system.stepping
    _resolve_auto(system, weights)
    for m in system.stateful:
        m.reset()

    user = np.stack([p.values(frames) for p in system.programs], axis=1)
    internal = np.stack([p.to_internal(user[:, d]) for d, p in enumerate(system.programs)], axis=1)

    q = np.zeros(system.layout.size)
    s = np.zeros(len(system.drivers))
    total_halvings = 0
    try:
        q, h = _advance(system, q, s, internal[0], weights, smooth)
        total_halvings += h
    except SolveError as exc:
        raise SolveError(
            exc.code, f"could not reach the start of the input range: {exc.message}", 0
        ) from exc

    shift = np.zeros(len(system.drivers))
    if system.stateful:
        # Stepping mechanisms need one cycle to settle into their steady rhythm.
        for k in range(1, frames + 1):
            q, _ = _advance(system, q, internal[k - 1], internal[k], weights, smooth)
        shift = internal[-1] - internal[0]

    qs = np.zeros((frames + 1, system.layout.size))
    residual = np.zeros(frames + 1)
    mobility = np.zeros(frames + 1, dtype=int)
    conditioning = np.zeros(frames + 1)
    velocity = np.zeros((frames + 1, system.layout.size))
    for k in range(frames + 1):
        if k:
            try:
                q, h = _advance(
                    system, q, internal[k - 1] + shift, internal[k] + shift, weights, smooth
                )
            except SolveError as exc:
                raise SolveError(
                    exc.code,
                    f"frame {k} of {frames} ({_describe(system, user[k])}): {exc.message}",
                    k,
                    [float(v) for v in user[k]],
                ) from exc
            total_halvings += h
        qs[k] = q
        residual[k], mobility[k], conditioning[k], velocity[k] = _frame_diagnostics(
            system, q, internal[k] + shift, weights
        )
    return Solution(system, user, qs, residual, mobility, conditioning, velocity, total_halvings)


def _describe(system: System, values: np.ndarray) -> str:
    return ", ".join(f"{p.name} = {v:.2f}" for p, v in zip(system.programs, values, strict=True))


def solve_static(system: System, inputs: dict[int, float] | None = None) -> np.ndarray:
    """Pose at given input values (user units), reached from the reference pose."""
    weights = _weights(system)
    s1 = np.zeros(len(system.drivers))
    for d, value in (inputs or {}).items():
        s1[d] = system.programs[d].to_internal(value)
    q, _ = _advance(
        system, np.zeros(system.layout.size), np.zeros(len(system.drivers)), s1, weights, True
    )
    return q
