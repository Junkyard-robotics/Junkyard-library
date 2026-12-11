"""2D outlines generated from parameters (PRD 6.3).

Every function returns a closed outline as an ``(n, 2)`` array of millimetres,
counter-clockwise, without repeating the first point. Gear teeth are true
involutes and cam outlines come from the motion law; nothing is drawn by hand.
"""

from __future__ import annotations

import math

import numpy as np

PRESSURE_ANGLE = math.radians(20.0)
#: Fraction of the tooth thickness removed so meshing teeth never overlap on screen.
BACKLASH = 0.06


def _arc(centre, radius: float, a0: float, a1: float, n: int) -> np.ndarray:
    t = np.linspace(a0, a1, n)
    return np.stack([centre[0] + radius * np.cos(t), centre[1] + radius * np.sin(t)], axis=1)


def disc(centre, radius: float, n: int = 48) -> np.ndarray:
    return _arc(centre, radius, 0.0, 2 * math.pi, n + 1)[:-1]


def capsule(p, q, width: float, n: int = 10) -> np.ndarray:
    """A bar with rounded ends from p to q."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = q - p
    length = float(np.linalg.norm(d))
    if length < 1e-12:
        return disc(p, width / 2)
    a = math.atan2(d[1], d[0])
    r = width / 2
    return np.vstack(
        [
            _arc(q, r, a - math.pi / 2, a + math.pi / 2, n),
            _arc(p, r, a + math.pi / 2, a + 3 * math.pi / 2, n),
        ]
    )


def block(centre, toward, length: float, width: float) -> np.ndarray:
    """A rectangle centred on ``centre`` with its long side towards ``toward``."""
    c, t = np.asarray(centre, float), np.asarray(toward, float)
    d = t - c
    norm = float(np.linalg.norm(d))
    u = d / norm if norm > 1e-12 else np.array([1.0, 0.0])
    v = np.array([-u[1], u[0]])
    hl, hw = length / 2, width / 2
    return np.array(
        [c - hl * u - hw * v, c + hl * u - hw * v, c + hl * u + hw * v, c - hl * u + hw * v]
    )


def convex_hull(points: np.ndarray) -> np.ndarray:
    pts = sorted({(float(x), float(y)) for x, y in points})
    if len(pts) <= 2:
        return np.array(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.array(lower[:-1] + upper[:-1])


def rounded_hull(points, radius: float, n: int = 8) -> np.ndarray:
    """The convex outline round a set of pins, kept ``radius`` away from them (a plate link)."""
    hull = convex_hull(np.asarray(points, float))
    if len(hull) == 1:
        return disc(hull[0], radius)
    if len(hull) == 2:
        return capsule(hull[0], hull[1], 2 * radius)
    out = []
    m = len(hull)
    for i in range(m):
        prev, cur, nxt = hull[i - 1], hull[i], hull[(i + 1) % m]
        a0 = math.atan2(cur[1] - prev[1], cur[0] - prev[0]) - math.pi / 2
        a1 = math.atan2(nxt[1] - cur[1], nxt[0] - cur[0]) - math.pi / 2
        while a1 < a0:
            a1 += 2 * math.pi
        out.append(_arc(cur, radius, a0, a1, n))
    return np.vstack(out)


def _involute(angle: float) -> float:
    return math.tan(angle) - angle


def gear(centre, teeth: int, module: float, phase: float = 0.0, *, addendum: float = 1.0, dedendum: float = 1.25,
         thickness_factor: float = 1.0 - BACKLASH, flank_points: int = 5,
         keep: tuple[float, float] | None = None) -> np.ndarray:  # fmt: skip
    """External involute spur gear, 20 degree pressure angle. A tooth is centred at angle ``phase``.

    ``keep``: (from, to) angles; only teeth centred between them (counter-clockwise)
    are drawn, the rest of the rim is the root circle.
    """
    r = module * teeth / 2
    rb = r * math.cos(PRESSURE_ANGLE)
    ra = r + addendum * module
    rf = max(r - dedendum * module, 0.2 * r)
    half_at_pitch = (math.pi * module / 2) * thickness_factor / (2 * r)

    def half_angle(radius: float) -> float:
        if radius <= rb:
            return half_at_pitch + _involute(PRESSURE_ANGLE)
        return half_at_pitch + _involute(PRESSURE_ANGLE) - _involute(math.acos(rb / radius))

    # Never let the two flanks cross at the tip.
    tip = ra
    if half_angle(tip) < 0.02 / teeth:
        lo, hi = max(rb, rf), ra
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if half_angle(mid) > 0.02 / teeth else (lo, mid)
        tip = lo
    radii = np.linspace(max(rf, min(rb, tip)), tip, flank_points)
    pitch = 2 * math.pi / teeth
    pts = []
    span = None if keep is None else (keep[1] - keep[0]) % (2 * math.pi)
    for k in range(teeth):
        c = phase + k * pitch
        if span is not None and (c - keep[0]) % (2 * math.pi) > span + 1e-9:
            pts.append((rf, c - pitch / 2))
            pts.append((rf, c))
            continue
        root_half = min(half_angle(rf), pitch / 2 * 0.98)
        pts.append((rf, c - pitch / 2))
        pts.append((rf, c - root_half))
        pts.extend((float(rr), c - half_angle(float(rr))) for rr in radii)
        pts.extend((float(rr), c + half_angle(float(rr))) for rr in radii[::-1])
        pts.append((rf, c + root_half))
    c = np.asarray(centre, float)
    return np.array([[c[0] + rr * math.cos(a), c[1] + rr * math.sin(a)] for rr, a in pts])


def internal_gear(centre, teeth: int, module: float, phase: float = 0.0, rim: float | None = None):
    """Ring gear as (outer circle, toothed hole). A tooth *space* is centred at angle ``phase``."""
    # The hole has the outline of an external gear whose teeth are the ring's spaces.
    hole = gear(
        centre, teeth, module, phase, addendum=1.25, dedendum=1.0, thickness_factor=1.0 + BACKLASH
    )
    r_out = module * teeth / 2 + 1.25 * module + (rim if rim is not None else 2.2 * module)
    return disc(centre, r_out, 96), hole[::-1]


def rack(
    p0, p1, module: float, side: int = 1, offset: float = 0.0, body: float | None = None
) -> np.ndarray:
    """Straight rack along the pitch line p0 → p1. A tooth is centred ``offset`` mm from p0."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    length = float(np.linalg.norm(p1 - p0))
    u = (p1 - p0) / length
    n = side * np.array([-u[1], u[0]])  # towards the pinion
    pitch = math.pi * module
    half = pitch / 4 * (1.0 - BACKLASH)
    slope = math.tan(PRESSURE_ANGLE)
    add, ded = module, 1.25 * module
    back = body if body is not None else 2.5 * module
    first = offset - pitch * math.ceil((offset + pitch / 2) / pitch)
    pts = [(0.0, -ded - back), (0.0, -ded)]
    s = first
    while s - pitch / 2 < length:
        for ds, h in (
            (-half - slope * ded, -ded),
            (-half + slope * add, add),
            (half - slope * add, add),
            (half + slope * ded, -ded),
        ):
            x = s + ds
            if 0.0 <= x <= length:
                pts.append((x, h))
        s += pitch
    pts += [(length, -ded), (length, -ded - back)]
    return ccw(np.array([p0 + x * u + h * n for x, h in pts]))


def ratchet_wheel(
    centre, teeth: int, radius: float, depth: float, direction: int = 1, phase: float = 0.0
) -> np.ndarray:
    """Saw-tooth wheel. With ``direction = 1`` the wheel is free to turn counter-clockwise:
    each tooth has a radial face that a pawl pushes against and a sloping back it slides over."""
    c = np.asarray(centre, float)
    pitch = 2 * math.pi / teeth
    pts = []
    for k in range(teeth):
        a = phase + k * pitch
        # Radial face at angle a, and the back that slopes down from its top to the
        # root at the next face, listed in order of increasing angle.
        back = [(radius - depth * f, a + direction * pitch * f) for f in (0.25, 0.5, 0.75)]
        if direction == 1:
            pts += [(radius - depth, a), (radius, a), *back]
        else:
            pts += [*reversed(back), (radius, a), (radius - depth, a)]
    return ccw(np.array([[c[0] + r * math.cos(t), c[1] + r * math.sin(t)] for r, t in pts]))


def geneva_wheel(
    slots: int, crank_radius: float, centre_distance: float, pin_radius: float, lock_radius: float
) -> np.ndarray:
    """Geneva wheel centred at the origin, with a slot along the +x axis."""
    half = math.pi / slots
    b = centre_distance * math.cos(half)  # outer radius
    h = pin_radius * 1.15  # half slot width
    bottom = centre_distance - crank_radius  # pin centre at its deepest
    # Where the concave locking arc (centre on the bisector at the driver distance) meets the rim.
    cosd = (b * b + centre_distance**2 - lock_radius**2) / (2 * b * centre_distance)
    delta = math.acos(max(-1.0, min(1.0, cosd)))
    edge = math.asin(min(h / b, 1.0))
    pts = []
    for k in range(slots):
        psi = 2 * k * half
        ux, uy = math.cos(psi), math.sin(psi)
        vx, vy = -uy, ux
        # Slot: left edge inwards, round bottom, right edge outwards (seen along +u).
        r_edge = math.sqrt(max(b * b - h * h, 0.0))
        pts.append((r_edge * ux - h * vx, r_edge * uy - h * vy))
        for t in np.linspace(-math.pi / 2, -3 * math.pi / 2, 9):
            px, py = bottom + h * math.cos(t), h * math.sin(t)
            pts.append((px * ux + py * vx, px * uy + py * vy))
        pts.append((r_edge * ux + h * vx, r_edge * uy + h * vy))
        # Rim up to the locking arc, the arc, then rim to the next slot.
        mid = psi + half
        for a in np.linspace(psi + edge, mid - delta, 4)[1:]:
            pts.append((b * math.cos(a), b * math.sin(a)))
        cx, cy = centre_distance * math.cos(mid), centre_distance * math.sin(mid)
        a_start = math.atan2(b * math.sin(mid - delta) - cy, b * math.cos(mid - delta) - cx)
        a_end = math.atan2(b * math.sin(mid + delta) - cy, b * math.cos(mid + delta) - cx)
        while a_end > a_start:
            a_end -= 2 * math.pi
        for a in np.linspace(a_start, a_end, 12)[1:-1]:
            pts.append((cx + lock_radius * math.cos(a), cy + lock_radius * math.sin(a)))
        for a in np.linspace(mid + delta, psi + 2 * half - edge, 4)[:-1]:
            pts.append((b * math.cos(a), b * math.sin(a)))
    return np.array(pts)


def geneva_lock_disc(
    crank_radius: float, centre_distance: float, slots: int, lock_radius: float
) -> np.ndarray:
    """Locking disc of the Geneva driver, centred at the origin, with its relief facing +x
    (towards the pin). The relief lets the wheel's corners pass while the pin is in a slot."""
    b = centre_distance * math.cos(math.pi / slots) * 1.02
    # Intersection of the disc with the wheel's outer circle centred at (centre_distance, 0).
    cosg = (lock_radius**2 + centre_distance**2 - b * b) / (2 * lock_radius * centre_distance)
    gamma = math.acos(max(-1.0, min(1.0, cosg)))
    outer = _arc((0.0, 0.0), lock_radius, gamma, 2 * math.pi - gamma, 48)
    a0 = math.atan2(
        lock_radius * math.sin(-gamma), lock_radius * math.cos(-gamma) - centre_distance
    )
    a1 = math.atan2(lock_radius * math.sin(gamma), lock_radius * math.cos(gamma) - centre_distance)
    if a0 < 0:
        a0 += 2 * math.pi
    if a1 < 0:
        a1 += 2 * math.pi
    relief = _arc((centre_distance, 0.0), b, a0, a1, 16)
    return np.vstack([outer, relief[1:-1]])


def belt_path(ca, ra: float, cb, rb: float, crossed: bool = False, n: int = 24) -> np.ndarray:
    """Closed centre line of a belt wrapped round two pulleys."""
    ca, cb = np.asarray(ca, float), np.asarray(cb, float)
    d = cb - ca
    dist = float(np.linalg.norm(d))
    base = math.atan2(d[1], d[0])
    if crossed:
        beta = math.acos(min((ra + rb) / dist, 1.0))
        arc_a = _arc(ca, ra, base + beta, base - beta + 2 * math.pi, n)
        arc_b = _arc(cb, rb, base - beta + math.pi, base + beta - math.pi, n)
        return np.vstack([arc_a, arc_b])
    beta = math.acos(max(-1.0, min((ra - rb) / dist, 1.0)))
    arc_a = _arc(ca, ra, base + beta, base + 2 * math.pi - beta, n)
    arc_b = _arc(cb, rb, base - beta, base + beta, n)
    return np.vstack([arc_a, arc_b])


def hermite(p0, t0, p1, t1, n: int = 16) -> np.ndarray:
    """Cubic through p0 and p1 with end directions t0 and t1: the shape a thin strip
    takes between two clamps (exact for small deflections of an Euler-Bernoulli beam)."""
    p0, p1, t0, t1 = (np.asarray(v, float) for v in (p0, p1, t0, t1))
    chord = float(np.linalg.norm(p1 - p0))
    m0, m1 = t0 * chord, t1 * chord
    s = np.linspace(0.0, 1.0, n)[:, None]
    h00, h10 = 2 * s**3 - 3 * s**2 + 1, s**3 - 2 * s**2 + s
    h01, h11 = -2 * s**3 + 3 * s**2, s**3 - s**2
    return h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1


def polygon_area(points: np.ndarray) -> float:
    x, y = points[:, 0], points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def ccw(points: np.ndarray) -> np.ndarray:
    """The same outline, counter-clockwise."""
    return points if polygon_area(points) >= 0 else points[::-1]


def point_in_polygon(point, polygon: np.ndarray) -> bool:
    x, y = point
    px, py = polygon[:, 0], polygon[:, 1]
    qx, qy = np.roll(px, -1), np.roll(py, -1)
    crosses = ((py > y) != (qy > y)) & (x < (qx - px) * (y - py) / (qy - py + 1e-300) + px)
    return bool(np.sum(crosses) % 2)
