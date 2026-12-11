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
    #: Elastic solver only: generalised force on each input (N or N.mm/rad), per frame.
    effort: np.ndarray | None = None
    #: Elastic solver only: stored elastic energy per frame, N.mm.
    energy: np.ndarray | None = None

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


def _active(system: System) -> list:
    """The joint rows in force: all of them, less the contacts that are open."""
    if not system.inactive:
        return system.constraints
    return [c for i, c in enumerate(system.constraints) if i not in system.inactive]


def _assemble(system: System, q: np.ndarray, s: np.ndarray, with_drivers: bool = True):
    lay = system.layout
    cons = _active(system) + (system.drivers if with_drivers else [])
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


# --- elastic equilibrium ---------------------------------------------------------
#
# With beams, the joints leave the bodies free to move in more ways than there
# are inputs; the pose is the one of least elastic energy. Lagrange: at an
# equilibrium grad E + J^T lam = 0 and r = 0. Newton on both, with lam
# (one multiplier per joint row and per input) as extra unknowns.


def _energy(system: System, q: np.ndarray):
    """(energy, gradient, Hessian) of the springs; every spring measure is linear in q."""
    lay = system.layout
    n = lay.size
    e, g, h = 0.0, np.zeros(n), np.zeros((n, n))
    for measure, k in system.springs:
        m = measure.value(lay, q)
        dm = measure.grad(lay, q)
        e += 0.5 * k * m * m
        g += k * m * dm
        h += k * np.outer(dm, dm)
    return e, g, h


def _curvature(system: System, q: np.ndarray, s: np.ndarray, mu: np.ndarray) -> np.ndarray:
    """sum_i mu_i * second derivative of joint row i, with respect to q."""
    lay = system.layout
    n = lay.size
    out = np.zeros((n, n))
    row = 0
    for c in _active(system) + system.drivers:
        m = mu[row : row + c.rows]
        row += c.rows
        if not np.any(m):
            continue
        if c.curvature is not None:
            c.curvature(lay, q, s, m, out)
            continue
        jac = c.jacobian(lay, q, s)
        for j in np.flatnonzero(np.any(jac != 0, axis=0)):
            step = 1e-6 * (system.scale if j < 3 * (lay.n_bodies - 1) and j % 3 != 2 else 1.0)
            qp, qm = q.copy(), q.copy()
            qp[j] += step
            qm[j] -= step
            out[:, j] += m @ (c.jacobian(lay, qp, s) - c.jacobian(lay, qm, s)) / (2 * step)
    return 0.5 * (out + out.T)


def _open_contacts(system: System) -> None:
    """Contacts with a gap in the reference pose start open."""
    q = np.zeros(system.layout.size)
    s = np.zeros(len(system.drivers))
    system.inactive = frozenset(
        i
        for i, c in enumerate(system.constraints)
        if getattr(c, "one_sided", False)
        and float(c.residual(system.layout, q, s)[0]) > 1e-9 * system.scale
    )


def _elastic_scale(system: System, weights: np.ndarray) -> float:
    _, _, h = _energy(system, np.zeros(system.layout.size))
    d = np.diag(h) / weights**2
    return float(d.max()) if d.size and d.max() > 0 else 1.0


def _multipliers(jac_scaled: np.ndarray, grad_scaled: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(jac_scaled.T, -grad_scaled, rcond=None)[0]


def _newton_elastic(system: System, q0: np.ndarray, s: np.ndarray, weights: np.ndarray):
    """Returns (q, converged, first iterate), like ``_newton``.

    With contacts (one-sided rows), an open contact closes where the pin would
    cross its profile, and a closed one opens where it would pull; the
    equilibrium is solved again until the set of closed contacts settles. The
    set found is left in ``system.pending_inactive`` for the caller to commit.
    """
    committed = system.inactive
    contacts = [i for i, c in enumerate(system.constraints) if getattr(c, "one_sided", False)]
    inactive = set(committed)
    tol = TOLERANCE * system.scale
    q, ok, first = q0, False, None
    try:
        for _ in range(2 * len(contacts) + 2):
            system.inactive = frozenset(inactive)
            q, ok, first0 = _newton_elastic_once(system, q, s, weights)
            first = first if first is not None else first0
            if not ok or not contacts:
                break
            lay = system.layout
            changed = False
            for i in contacts:
                c = system.constraints[i]
                if i in inactive and float(c.residual(lay, q, s)[0]) < -tol:
                    inactive.discard(i)
                    changed = True
            if not changed:
                _, jac = _assemble(system, q, s)
                _, g, _ = _energy(system, q)
                mu = _multipliers(jac / weights, g / weights / system.elastic_scale)
                row = 0
                for i, c in enumerate(system.constraints):
                    if i in inactive:
                        continue
                    if i in contacts and mu[row] > 1e-7 * system.scale:
                        inactive.add(i)  # it would pull: the contact opens
                        changed = True
                    row += c.rows
            if not changed:
                break
        else:
            ok = False
        system.inactive = frozenset(inactive)
        if ok:
            settled = _settle(system, q, s, weights)
            if settled is not None:
                # The shape snapped to a stable one: a jump by nature, not a branch error.
                q = first = settled
        system.pending_inactive = system.inactive
    finally:
        system.inactive = committed
    return q, ok, first


def _unstable_modes(system: System, q: np.ndarray, s: np.ndarray, weights: np.ndarray):
    """Eigenvalues and directions (in q) of the stiffness on the motions the joints allow."""
    kscale = system.elastic_scale
    _, jac = _assemble(system, q, s)
    _, g, h = _energy(system, q)
    jt = jac / weights
    mu = _multipliers(jt, g / weights / kscale)
    ht = h / np.outer(weights, weights) / kscale + _curvature(system, q, s, mu) / np.outer(
        weights, weights
    )
    if jt.size:
        _, sv, vt = np.linalg.svd(jt)
        free = vt[int(np.sum(sv > RANK_TOLERANCE * max(sv[0], 1e-300))) :].T
    else:
        free = np.eye(len(q))
    if not free.shape[1]:
        return np.zeros(0), np.zeros((len(q), 0))
    eig, vec = np.linalg.eigh(free.T @ ht @ free)
    return eig, (free @ vec) / weights[:, None]


def _settle(system: System, q: np.ndarray, s: np.ndarray, weights: np.ndarray):
    """If the equilibrium is unstable, the pose a nudge along the softest mode falls to.

    Both directions are tried and the stable pose of least energy is kept (the
    first, on a tie). Returns None when the pose was already stable.
    """
    eig, vec = _unstable_modes(system, q, s, weights)
    if not eig.size or eig[0] >= -1e-9 * max(float(np.max(np.abs(eig))), 1.0):
        return None
    best = None
    for _ in range(6):
        mode = vec[:, 0] / max(float(np.max(np.abs(vec[:, 0] * weights))), 1e-300)
        found = []
        for sign in (1.0, -1.0):
            trial, ok, _ = _newton_elastic_once(
                system,
                q + sign * 0.02 * system.scale * mode,
                s,
                weights,
                max_iter=400,
                shift=-2 * float(eig[0]),
            )
            if ok:
                trial, ok, _ = _newton_elastic_once(system, trial, s, weights)
            if ok:
                found.append((_energy(system, trial)[0], sign, trial))
        if not found:
            return best
        found.sort(key=lambda f: (round(f[0], 9), -f[1]))
        q = found[0][2]
        best = q
        eig, vec = _unstable_modes(system, q, s, weights)
        if not eig.size or eig[0] >= -1e-9 * max(float(np.max(np.abs(eig))), 1.0):
            return best
    return best


def _newton_elastic_once(
    system: System,
    q0: np.ndarray,
    s: np.ndarray,
    weights: np.ndarray,
    max_iter: int = 40,
    shift: float = 0.0,
):
    n = system.layout.size
    kscale = system.elastic_scale
    tol = TOLERANCE * system.scale
    cap = 0.5 * system.scale
    q = q0.copy()
    first = None
    mu = None
    for _ in range(max_iter):
        r, jac = _assemble(system, q, s)
        _, g, h = _energy(system, q)
        if not np.all(np.isfinite(r)):
            return q, False, first
        jt = jac / weights
        gt = g / weights / kscale
        if mu is None:
            mu = _multipliers(jt, gt)
        f1 = gt + jt.T @ mu
        if max(np.max(np.abs(r), initial=0.0), 10 * np.max(np.abs(f1), initial=0.0)) < tol:
            return q, True, (q if first is None else first)
        ht = h / np.outer(weights, weights) / kscale
        ht += _curvature(system, q, s, mu) / np.outer(weights, weights)
        if shift:
            ht += shift * np.eye(n)  # a descent step: it cannot climb to a saddle
        m = len(r)
        kkt = np.zeros((n + m, n + m))
        kkt[:n, :n] = ht
        kkt[:n, n:] = jt.T
        kkt[n:, :n] = jt
        rhs = -np.concatenate([f1, r])
        if not (np.all(np.isfinite(kkt)) and np.all(np.isfinite(rhs))):
            return q, False, first
        try:
            step = np.linalg.lstsq(kkt, rhs, rcond=None)[0]
        except np.linalg.LinAlgError:
            return q, False, first
        dq = step[:n]
        biggest = float(np.max(np.abs(dq), initial=0.0))
        if biggest > cap:
            step *= cap / biggest
            dq = step[:n]
        q = q + dq / weights
        mu = mu + step[n:]
        if first is None:
            first = q.copy()
    r, jac = _assemble(system, q, s)
    _, g, _ = _energy(system, q)
    jt = jac / weights
    gt = g / weights / kscale
    f1 = gt + jt.T @ _multipliers(jt, gt)
    ok = max(np.max(np.abs(r), initial=0.0), 10 * np.max(np.abs(f1), initial=0.0)) < tol
    return q, bool(ok), first


def _elastic_diagnostics(system: System, q: np.ndarray, s: np.ndarray, weights: np.ndarray):
    """(residual, mobility, conditioning, velocity, effort per input, energy) at an equilibrium.

    Mobility counts the inputs that move something plus the ways the bodies
    could move that no spring resists (or that would lower the energy: an
    unstable pose). A well-made compliant mechanism has exactly one per input.
    """
    lay = system.layout
    n = lay.size
    kscale = system.elastic_scale
    r_all, j_all = _assemble(system, q, s)
    _, j_rigid = _assemble(system, q, s, with_drivers=False)
    energy, g, h = _energy(system, q)
    jt = j_all / weights
    gt = g / weights / kscale
    mu = _multipliers(jt, gt)
    ht = h / np.outer(weights, weights) / kscale + _curvature(system, q, s, mu) / np.outer(
        weights, weights
    )
    rank_all = _rank(jt)
    inputs = rank_all - _rank(j_rigid / weights)
    # Motions the joints and inputs allow, and the stiffness along them.
    if jt.size:
        _, sv, vt = np.linalg.svd(jt)
        free = vt[int(np.sum(sv > RANK_TOLERANCE * max(sv[0], 1e-300))) :].T
    else:
        free = np.eye(n)
    soft = 0
    if free.shape[1]:
        eig = np.linalg.eigvalsh(free.T @ ht @ free)
        soft = int(np.sum(eig <= 1e-9 * max(float(np.max(np.abs(eig))), 1.0)))
    mobility = inputs + soft
    m = len(r_all)
    kkt = np.zeros((n + m, n + m))
    kkt[:n, :n] = ht
    kkt[:n, n:] = jt.T
    kkt[n:, :n] = jt
    rhs = np.zeros(n + m)
    velocity = np.zeros(n)
    rows = sum(c.rows for c in _active(system))
    if system.drivers:
        rhs[n + rows] = system.drivers[0].scale
        velocity = np.linalg.lstsq(kkt, rhs, rcond=None)[0][:n] / weights
    lam = mu * kscale
    effort = np.array([-lam[rows + d] * drv.scale for d, drv in enumerate(system.drivers)])
    return (
        float(np.max(np.abs(r_all), initial=0.0)),
        mobility,
        1.0,
        velocity,
        effort,
        energy,
    )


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
            newton = _newton_elastic if system.elastic else _newton
            new, ok, first = newton(system, q, s, weights)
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
            if system.elastic:
                system.inactive = system.pending_inactive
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
                "no_solution"
                if not (_newton_elastic if system.elastic else _newton)(system, q, s, weights)[1]
                else "branch_jump",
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
        if getattr(c, "one_sided", False):
            err = max(0.0, -float(c.residual(system.layout, q, s)[0]))
            if err > 1e-6 * system.scale:
                out.append((c.label, err))
            continue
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
    if system.elastic:
        system.elastic_scale = _elastic_scale(system, weights)
        _open_contacts(system)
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
    effort = np.zeros((frames + 1, len(system.drivers))) if system.elastic else None
    energy = np.zeros(frames + 1) if system.elastic else None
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
        if system.elastic:
            (
                residual[k],
                mobility[k],
                conditioning[k],
                velocity[k],
                effort[k],
                energy[k],
            ) = _elastic_diagnostics(system, q, internal[k] + shift, weights)
            continue
        residual[k], mobility[k], conditioning[k], velocity[k] = _frame_diagnostics(
            system, q, internal[k] + shift, weights
        )
    return Solution(
        system,
        user,
        qs,
        residual,
        mobility,
        conditioning,
        velocity,
        total_halvings,
        effort=effort,
        energy=energy,
    )


def _describe(system: System, values: np.ndarray) -> str:
    return ", ".join(f"{p.name} = {v:.2f}" for p, v in zip(system.programs, values, strict=True))


def solve_static(system: System, inputs: dict[int, float] | None = None) -> np.ndarray:
    """Pose at given input values (user units), reached from the reference pose."""
    weights = _weights(system)
    if system.elastic:
        system.elastic_scale = _elastic_scale(system, weights)
        _open_contacts(system)
    s1 = np.zeros(len(system.drivers))
    for d, value in (inputs or {}).items():
        s1[d] = system.programs[d].to_internal(value)
    q, _ = _advance(
        system, np.zeros(system.layout.size), np.zeros(len(system.drivers)), s1, weights, True
    )
    return q


def input_stiffness(system: System, q: np.ndarray, s: np.ndarray) -> float:
    """d(effort on input 0) / d(input 0) at an equilibrium (N/mm or N.mm/rad)."""
    weights = _weights(system)
    n = system.layout.size
    kscale = system.elastic_scale
    r, jac = _assemble(system, q, s)
    _, g, h = _energy(system, q)
    jt = jac / weights
    mu = _multipliers(jt, g / weights / kscale)
    ht = h / np.outer(weights, weights) / kscale + _curvature(system, q, s, mu) / np.outer(
        weights, weights
    )
    m = len(r)
    kkt = np.zeros((n + m, n + m))
    kkt[:n, :n] = ht
    kkt[:n, n:] = jt.T
    kkt[n:, :n] = jt
    rhs = np.zeros(n + m)
    row = n + sum(c.rows for c in _active(system))
    driver = system.drivers[0]
    rhs[row] = driver.scale
    dmu = np.linalg.lstsq(kkt, rhs, rcond=None)[0][n:]
    return float(-dmu[row - n] * kscale * driver.scale)
