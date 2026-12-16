"""Safe arithmetic expressions for mechanism descriptions.

A description places its points with small formulas of the parameters, such as
``polar(A, crank_mm, 30)`` or ``[ground_mm, 0]``. This module evaluates those
formulas without ``eval``: it walks the Python syntax tree and accepts only
numbers, names, arithmetic and the functions listed in ``FUNCTIONS``.

Conventions: lengths in millimetres, angles in degrees, points as ``(x, y)``,
or ``(x, y, z)`` in a spatial description (z up). ``mid``, ``lerp``, ``along``,
``offset`` and ``dist`` take either; ``polar`` and ``rot`` on a spatial point
work in its horizontal plane, about a vertical axis.
"""

from __future__ import annotations

import ast
import math
from collections.abc import Callable, Mapping
from typing import Any

Point = tuple[float, ...]


class ExprError(ValueError):
    """An expression is malformed, uses an unknown name, or has no solution."""


def _pt(value: Any, what: str = "argument") -> Point:
    if isinstance(value, tuple) and len(value) in (2, 3):
        return tuple(float(v) for v in value)
    raise ExprError(f"{what} must be a point, got {value!r}")


def _same(p: Point, q: Point) -> None:
    if len(p) != len(q):
        raise ExprError("the points do not have the same number of coordinates")


# --- geometry helpers ----------------------------------------------------------


def polar(origin: Point, radius: float, angle_deg: float) -> Point:
    """Point at ``radius`` from ``origin`` in direction ``angle_deg``."""
    o = _pt(origin)
    a = math.radians(angle_deg)
    return (o[0] + radius * math.cos(a), o[1] + radius * math.sin(a), *o[2:])


def intersect(p: Point, rp: float, q: Point, rq: float, side: float = 1) -> Point:
    """Intersection of the circle (p, rp) with the circle (q, rq).

    ``side = 1`` picks the point on the left of the direction p → q, ``-1`` the
    point on the right. This is the closed-form position of a two-bar dyad.
    """
    p, q = _pt(p), _pt(q)
    dx, dy = q[0] - p[0], q[1] - p[1]
    d = math.hypot(dx, dy)
    if d == 0:
        raise ExprError("intersect: the two centres coincide")
    a = (rp * rp - rq * rq + d * d) / (2 * d)
    h2 = rp * rp - a * a
    if h2 < -1e-9 * max(rp, rq, d) ** 2:
        raise ExprError(
            f"intersect: circles of radius {rp:g} and {rq:g} at distance {d:g} do not meet"
        )
    h = math.sqrt(max(h2, 0.0))
    s = 1.0 if side >= 0 else -1.0
    mx, my = p[0] + a * dx / d, p[1] + a * dy / d
    return (mx - s * h * dy / d, my + s * h * dx / d)


def line_circle(p: Point, angle_deg: float, c: Point, r: float, side: float = 1) -> Point:
    """Intersection of the line through ``p`` at ``angle_deg`` with circle (c, r).

    ``side = 1`` picks the solution further along the line direction.
    """
    p, c = _pt(p), _pt(c)
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    fx, fy = p[0] - c[0], p[1] - c[1]
    b = fx * ux + fy * uy
    disc = b * b - (fx * fx + fy * fy - r * r)
    if disc < -1e-9 * max(r, 1.0) ** 2:
        raise ExprError(f"line_circle: the line does not reach the circle of radius {r:g}")
    t = -b + (1.0 if side >= 0 else -1.0) * math.sqrt(max(disc, 0.0))
    return (p[0] + t * ux, p[1] + t * uy)


def mid(p: Point, q: Point) -> Point:
    p, q = _pt(p), _pt(q)
    _same(p, q)
    return tuple((a + b) / 2 for a, b in zip(p, q, strict=True))


def lerp(p: Point, q: Point, t: float) -> Point:
    """Point at fraction ``t`` of the way from p to q."""
    p, q = _pt(p), _pt(q)
    _same(p, q)
    return tuple(a + (b - a) * t for a, b in zip(p, q, strict=True))


def along(p: Point, q: Point, distance: float) -> Point:
    """Point at ``distance`` from p in the direction of q."""
    p, q = _pt(p), _pt(q)
    d = dist(p, q)
    if d == 0:
        raise ExprError("along: the two points coincide")
    return lerp(p, q, distance / d)


def offset(p: Point, dx: float, dy: float, dz: float = 0.0) -> Point:
    p = _pt(p)
    if len(p) == 2:
        if dz:
            raise ExprError("offset: a point of the plane has no z")
        return (p[0] + dx, p[1] + dy)
    return (p[0] + dx, p[1] + dy, p[2] + dz)


def perp(p: Point, q: Point, t: float, h: float) -> Point:
    """Point at fraction ``t`` along p → q, then ``h`` to the left of that direction."""
    p, q = _pt(p), _pt(q)
    dx, dy = q[0] - p[0], q[1] - p[1]
    d = math.hypot(dx, dy)
    if d == 0:
        raise ExprError("perp: the two points coincide")
    return (p[0] + dx * t - h * dy / d, p[1] + dy * t + h * dx / d)


def rot(p: Point, centre: Point, angle_deg: float) -> Point:
    """``p`` rotated by ``angle_deg`` about ``centre``."""
    p, c = _pt(p), _pt(centre)
    a = math.radians(angle_deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return (
        c[0] + x * math.cos(a) - y * math.sin(a),
        c[1] + x * math.sin(a) + y * math.cos(a),
        *p[2:],
    )


def _turn(p: Point, centre: Point, angle_deg: float, i: int, j: int) -> Point:
    p, c = _pt(p), _pt(centre)
    if len(p) != 3 or len(c) != 3:
        raise ExprError("rotx and roty need spatial points")
    a = math.radians(angle_deg)
    out = list(p)
    u, v = p[i] - c[i], p[j] - c[j]
    out[i] = c[i] + u * math.cos(a) - v * math.sin(a)
    out[j] = c[j] + u * math.sin(a) + v * math.cos(a)
    return tuple(out)


def rotx(p: Point, centre: Point, angle_deg: float) -> Point:
    """Spatial ``p`` turned about the line through ``centre`` along x (y towards z)."""
    return _turn(p, centre, angle_deg, 1, 2)


def roty(p: Point, centre: Point, angle_deg: float) -> Point:
    """Spatial ``p`` turned about the line through ``centre`` along y (z towards x)."""
    return _turn(p, centre, angle_deg, 2, 0)


def mirror(p: Point, a: Point, b: Point) -> Point:
    """``p`` mirrored in the line through a and b."""
    p, a, b = _pt(p), _pt(a), _pt(b)
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    if d2 == 0:
        raise ExprError("mirror: the two line points coincide")
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2
    fx, fy = a[0] + t * dx, a[1] + t * dy
    return (2 * fx - p[0], 2 * fy - p[1])


def dist(p: Point, q: Point) -> float:
    p, q = _pt(p), _pt(q)
    _same(p, q)
    return math.sqrt(sum((b - a) ** 2 for a, b in zip(p, q, strict=True)))


def angle(p: Point, q: Point) -> float:
    """Direction of p → q in degrees."""
    p, q = _pt(p), _pt(q)
    return math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))


def _x(p: Point) -> float:
    return _pt(p)[0]


def _y(p: Point) -> float:
    return _pt(p)[1]


def _z(p: Point) -> float:
    p = _pt(p)
    if len(p) != 3:
        raise ExprError("z: a point of the plane has no z")
    return p[2]


def _whole(value: float) -> int:
    n = round(value)
    if abs(value - n) > 1e-9:
        raise ExprError(f"gcd and lcm need whole numbers, got {value!r}")
    return n


FUNCTIONS: dict[str, Callable[..., Any]] = {
    # numbers
    "sqrt": math.sqrt,
    "abs": abs,
    "min": min,
    "max": max,
    "hypot": math.hypot,
    "floor": math.floor,
    "ceil": math.ceil,
    "round": round,
    "gcd": lambda *v: math.gcd(*(_whole(x) for x in v)),
    "lcm": lambda *v: math.lcm(*(_whole(x) for x in v)),
    # trigonometry in degrees
    "sind": lambda a: math.sin(math.radians(a)),
    "cosd": lambda a: math.cos(math.radians(a)),
    "tand": lambda a: math.tan(math.radians(a)),
    "asind": lambda v: math.degrees(math.asin(v)),
    "acosd": lambda v: math.degrees(math.acos(v)),
    "atand": lambda v: math.degrees(math.atan(v)),
    "atan2d": lambda y, x: math.degrees(math.atan2(y, x)),
    # points
    "polar": polar,
    "intersect": intersect,
    "line_circle": line_circle,
    "mid": mid,
    "lerp": lerp,
    "along": along,
    "offset": offset,
    "perp": perp,
    "rot": rot,
    "rotx": rotx,
    "roty": roty,
    "mirror": mirror,
    "dist": dist,
    "angle": angle,
    "x": _x,
    "y": _y,
    "z": _z,
}

CONSTANTS: dict[str, float] = {"pi": math.pi}

_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a**b,
    ast.Mod: lambda a, b: a % b,
}


def _num(value: Any, text: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExprError(f"{text!r}: arithmetic needs numbers, got {value!r}")
    return value


def _eval(node: ast.AST, names: Mapping[str, Any], text: str) -> Any:
    if isinstance(node, ast.Expression):
        return _eval(node.body, names, text)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ExprError(f"{text!r}: only numbers are allowed, got {node.value!r}")
        return node.value
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]
        raise ExprError(f"{text!r}: unknown name {node.id!r}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _num(_eval(node.operand, names, text), text)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left = _num(_eval(node.left, names, text), text)
        right = _num(_eval(node.right, names, text), text)
        try:
            return _BINOPS[type(node.op)](left, right)
        except ZeroDivisionError as exc:
            raise ExprError(f"{text!r}: division by zero") from exc
    if isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) in (2, 3):
        return tuple(float(_num(_eval(e, names, text), text)) for e in node.elts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        fn = FUNCTIONS.get(node.func.id)
        if fn is None:
            raise ExprError(f"{text!r}: unknown function {node.func.id!r}")
        args = [_eval(a, names, text) for a in node.args]
        try:
            return fn(*args)
        except ExprError as exc:
            raise ExprError(f"{text!r}: {exc}") from exc
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            raise ExprError(f"{text!r}: {node.func.id}() failed: {exc}") from exc
    raise ExprError(f"{text!r}: this syntax is not allowed in an expression")


def evaluate(expression: Any, names: Mapping[str, Any]) -> Any:
    """Evaluate a number, a string formula, or a ``[x, y]`` pair of either."""
    if isinstance(expression, bool):
        raise ExprError(f"expected a number or formula, got {expression!r}")
    if isinstance(expression, (int, float)):
        return expression
    if isinstance(expression, (list, tuple)):
        if len(expression) not in (2, 3):
            raise ExprError(f"a point needs two or three coordinates, got {expression!r}")
        return tuple(float(number(e, names)) for e in expression)
    if isinstance(expression, str):
        try:
            tree = ast.parse(expression.strip(), mode="eval")
        except SyntaxError as exc:
            raise ExprError(f"{expression!r}: not a valid expression") from exc
        return _eval(tree, names, expression)
    raise ExprError(f"expected a number or formula, got {expression!r}")


def number(expression: Any, names: Mapping[str, Any]) -> float:
    """Evaluate to a finite number."""
    value = evaluate(expression, names)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExprError(f"{expression!r} must give a number, got {value!r}")
    if not math.isfinite(value):
        raise ExprError(f"{expression!r} is not finite")
    return float(value)


def point(expression: Any, names: Mapping[str, Any]) -> Point:
    """Evaluate to a finite ``(x, y)`` or ``(x, y, z)`` point."""
    value = evaluate(expression, names)
    p = _pt(value, f"{expression!r}")
    if not all(math.isfinite(v) for v in p):
        raise ExprError(f"{expression!r} is not finite")
    return p


def names_used(expression: Any) -> set[str]:
    """Names an expression refers to (parameters, points, derived values)."""
    if isinstance(expression, (list, tuple)):
        out: set[str] = set()
        for e in expression:
            out |= names_used(e)
        return out
    if not isinstance(expression, str):
        return set()
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        return set()
    called = {
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - called - set(CONSTANTS)
