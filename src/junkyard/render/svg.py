"""Plates as SVG, drawn from the motion document.

``plate_svg`` gives a still picture of the reference frame with the traced
paths. With ``animated=True`` the same picture moves by itself (SMIL
animation, no script), so it plays inside an ``<img>`` tag, in a README on
GitHub or in a contact sheet. The colours follow the reader's light or dark
preference unless a theme is forced.
"""

from __future__ import annotations

import math
from itertools import pairwise

from junkyard.render import solid, tokens


def _f(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _ring_path(ring: list[list[float]]) -> str:
    return "M" + "L".join(f"{_f(x)},{_f(y)}" for x, y in ring) + "Z"


def _polyline(points: list[list[float]], closed: bool = False) -> str:
    return "M" + "L".join(f"{_f(x)},{_f(y)}" for x, y in points) + ("Z" if closed else "")


def _style(theme: str, size: float, solids: bool = False) -> str:
    sw = size * 0.0055
    light, dark = (
        tokens.css_variables(t | tokens.shades(t) if solids else t, "")
        for t in (tokens.LIGHT, tokens.DARK)
    )
    if theme == "light":
        variables = f"svg{{{light}}}"
    elif theme == "dark":
        variables = f"svg{{{dark}}}"
    else:
        variables = f"svg{{{light}}}@media(prefers-color-scheme:dark){{svg{{{dark}}}}}"
    variables = variables.replace("\n", "")
    faces = ""
    if solids:
        faces = ".f{stroke:var(--jy-ink);stroke-linejoin:round}.k{fill:var(--jy-bg)}" + "".join(
            f".{role[0]}{tone}{{fill:var(--jy-{role}{f'-{tone}' if tone else ''})}}"
            for role in tokens.SOLID_ROLES
            for tone in range(solid.TONES)
        )
    return (
        variables
        + faces
        + f".plate{{fill:var(--jy-bg);stroke:var(--jy-frame);stroke-width:{_f(sw)}}}"
        + f".s{{stroke:var(--jy-ink);stroke-width:{_f(sw)};stroke-linejoin:round;fill-rule:evenodd}}"
        + "".join(f".r-{role}{{fill:var(--jy-{role})}}" for role in tokens.ROLES)
        + ".r-fixed{fill:url(#jy-hatch)}"
        + f".pin{{fill:var(--jy-bg);stroke:var(--jy-ink);stroke-width:{_f(sw)}}}"
        + f".mark{{fill:var(--jy-bg);stroke:var(--jy-ink);stroke-width:{_f(sw * 0.6)};opacity:.85}}"
        + f".slot{{fill:var(--jy-bg);stroke:var(--jy-ink);stroke-width:{_f(sw)}}}"
        + f".rail{{stroke:var(--jy-muted);stroke-width:{_f(sw * 1.6)};stroke-linecap:round}}"
        + f".tick{{stroke:var(--jy-muted);stroke-width:{_f(sw * 0.8)}}}"
        + f".trace{{fill:none;stroke:var(--jy-trace);stroke-width:{_f(sw * 1.3)};stroke-linejoin:round;stroke-dasharray:{_f(sw * 1.2)} {_f(sw * 2.6)};stroke-linecap:round}}"
        + f".tracer{{fill:var(--jy-trace);stroke:var(--jy-bg);stroke-width:{_f(sw * 0.8)}}}"
        + ".flex{fill:none;stroke:var(--jy-flexible);stroke-linecap:round;stroke-linejoin:round}"
        + ".groove{fill:none;stroke:var(--jy-bg);stroke-linecap:round;stroke-linejoin:round}"
        + ".flexedge{fill:none;stroke:var(--jy-ink);stroke-linecap:round;stroke-linejoin:round;opacity:.9}"
        + f".thread{{stroke:var(--jy-ink);stroke-width:{_f(sw * 0.9)};opacity:.75}}"
        + "".join(
            f".l-{role}{{fill:none;stroke:var(--jy-{role});stroke-linecap:round;stroke-linejoin:round}}"
            for role in tokens.ROLES
        )
        + ".spoke{fill:none;stroke:var(--jy-ink);stroke-linecap:round;opacity:.75}"
        + f".pivot{{fill:var(--jy-bg);stroke:var(--jy-ink);stroke-width:{_f(sw)};stroke-linejoin:round}}"
    )


def _values(values: list[str], step: int) -> str:
    return ";".join([*values[::step], values[0]])


def _anim(
    attribute_or_type: str, values: str, dur: float, transform: bool = True, additive: bool = False
) -> str:
    common = f'values="{values}" dur="{_f(dur)}s" repeatCount="indefinite" calcMode="linear"'
    if transform:
        extra = ' additive="sum"' if additive else ""
        return f'<animateTransform attributeName="transform" type="{attribute_or_type}" {common}{extra}/>'
    return f'<animate attributeName="{attribute_or_type}" {common}/>'


def _pivot(at: list[float], r: float, size: float) -> str:
    x, y = at
    half, depth = 1.5 * r, 2.3 * r
    base = y - depth
    ticks = "".join(
        f'<path class="tick" d="M{_f(x - half * 1.25 + i * half * 0.5)},{_f(base)}l{_f(-half * 0.4)},{_f(-half * 0.45)}"/>'
        for i in range(6)
    )
    return (
        f'<path class="pivot" d="M{_f(x)},{_f(y)}L{_f(x - half)},{_f(base)}L{_f(x + half)},{_f(base)}Z"/>'
        f'<path class="rail" d="M{_f(x - half * 1.4)},{_f(base)}L{_f(x + half * 1.4)},{_f(base)}"/>{ticks}'
    )


def _thread_lines(shape: dict) -> tuple[str, list[float], float]:
    """Slanted thread marks along a screw, drawn in a frame whose x axis is the screw axis."""
    (x0, y0), (x1, y1) = shape["p0"], shape["p1"]
    length = math.hypot(x1 - x0, y1 - y0)
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
    d, lead = shape["d"], shape["lead"]
    pitch = lead / 2 if lead / d > 0.5 else lead
    n = int(length / pitch) + 3
    lines = "".join(
        f'<path class="thread" d="M{_f(k * pitch - 0.22 * d)},{_f(-d / 2)}L{_f(k * pitch + 0.22 * d)},{_f(d / 2)}"/>'
        for k in range(-2, n)
    )
    return lines, [x0, y0, angle], pitch


def plate_svg(doc: dict, *, animated: bool = False, theme: str = "auto", pixels: int | None = None,
              seconds: float | None = None, keyframe_step: int = 2, frame: int = 0) -> str:  # fmt: skip
    """SVG text for a motion document.

    ``theme``: ``auto`` (follows the reader), ``light`` or ``dark``.
    ``keyframe_step``: use every n-th frame as an animation keyframe.
    """
    if seconds is None:
        seconds = tokens.cycle_seconds(doc)
    x0, _y0, x1, y1 = doc["view"]
    size = x1 - x0
    n = doc["frames"]
    step = keyframe_step if animated and n % keyframe_step == 0 else 1
    sw = size * 0.0055
    uid = "jy" + str(abs(hash((doc["id"], doc["variant"]))) % 10**8)
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_f(size)} {_f(size)}"'
        + (f' width="{pixels}" height="{pixels}"' if pixels else "")
        + f' role="img" aria-label="{doc["id"]} ({"animated " if animated else ""}computed motion)">'
    )
    hatch = size * 0.016
    solids = any(i["kind"] == "solid" for i in doc.get("space", {}).get("items", []))
    out = [
        head,
        f"<style>{_style(theme, size, solids)}</style>",
        f'<defs><pattern id="jy-hatch" width="{_f(hatch)}" height="{_f(hatch)}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="{_f(hatch)}" height="{_f(hatch)}" fill="var(--jy-fixed)"/>'
        f'<path d="M0,0V{_f(hatch)}" stroke="var(--jy-muted)" stroke-width="{_f(sw * 0.9)}"/></pattern></defs>',
        f'<rect class="plate" x="{_f(sw / 2)}" y="{_f(sw / 2)}" width="{_f(size - sw)}" height="{_f(size - sw)}" rx="{_f(size * 0.03)}"/>',
        f'<g transform="translate({_f(-x0)},{_f(y1)}) scale(1,-1)">',
    ]
    for rail in doc.get("rails", []):
        (ax, ay), (bx, by) = rail["from"], rail["to"]
        out.append(f'<path class="rail" d="M{_f(ax)},{_f(ay)}L{_f(bx)},{_f(by)}"/>')
    for trace in doc.get("traces", []):
        out.append(f'<path class="trace" d="{_polyline(trace["points"], closed=doc["cyclic"])}"/>')

    if "space" in doc:
        out.append(_space(doc, animated, seconds, sw, frame, step, uid))
        out.append("</g></svg>")
        return "".join(out)

    belts = [c for c in doc.get("connectors", []) if c["kind"] == "belt"]
    strips = [c for c in doc.get("connectors", []) if c["kind"] == "strip"]
    grooves = [c for c in doc.get("connectors", []) if c["kind"] == "groove"]

    def body_group(i: int, body: dict) -> str:
        moving = len(body["a"]) > 1
        k = frame if moving else 0
        parts = []
        clip_n = 0
        for shape in body["shapes"]:
            style = shape["style"]
            if style == "pivot":
                parts.append(_pivot(shape["at"], shape["r"], size))
                continue
            d = "".join(_ring_path(r) for r in shape["rings"])
            if style == "solid":
                fine = (
                    f' style="stroke-width:{_f(shape["line"])}"'
                    if shape.get("line", sw) < sw
                    else ""
                )
                parts.append(f'<path class="s r-{body["role"]}"{fine} d="{d}"/>')
            elif style == "thread":
                lines, (tx, ty, ang), pitch = _thread_lines(shape)
                clip = f"{uid}c{i}_{clip_n}"
                clip_n += 1
                motion = ""
                if animated and "spin" in body:
                    net = body.get("net_spin", 0.0)
                    vals = [f"{_f((s / 360.0 * shape['lead']) % pitch)},0" for s in body["spin"]]
                    if abs(net) > 1e-9 or len(set(vals)) > 1:
                        motion = _anim("translate", _values(vals, 1), seconds, additive=False)
                offset = (
                    body.get("spin", [0.0])[min(k, len(body.get("spin", [0.0])) - 1)]
                    / 360.0
                    * shape["lead"]
                ) % pitch
                parts.append(
                    f'<path class="s r-{body["role"]}" d="{d}"/><clipPath id="{clip}"><path d="{d}"/></clipPath>'
                    f'<g clip-path="url(#{clip})"><g transform="translate({_f(tx)},{_f(ty)}) rotate({_f(ang)})">'
                    f'<g transform="translate({_f(offset)},0)">{motion}{lines}</g></g></g>'
                )
            else:
                parts.append(f'<path class="{style}" d="{d}"/>')
        for belt in belts:
            if belt["body"] == i and "frames" not in belt:
                parts.append(_belt(belt, animated, seconds, sw, frame, step))
        for trace in doc.get("traces", []):
            if trace["body"] == i:
                parts.append(
                    f'<circle class="tracer" cx="{_f(trace["at"][0])}" cy="{_f(trace["at"][1])}" r="{_f(sw * 2.4)}"/>'
                )
        inner = "".join(parts)
        if not moving:
            return f'<g transform="translate({_f(body["x"][0])},{_f(body["y"][0])}) rotate({_f(body["a"][0])})">{inner}</g>'
        if not animated:
            return f'<g transform="translate({_f(body["x"][k])},{_f(body["y"][k])}) rotate({_f(body["a"][k])})">{inner}</g>'
        net = body.get("net_a", 0.0)
        xy = [f"{_f(x)},{_f(y)}" for x, y in zip(body["x"], body["y"], strict=True)]
        ang = [_f(a) for a in body["a"]]
        translate = _anim("translate", _values(xy, step), seconds)
        rotate = _anim("rotate", ";".join([*ang[::step], _f(body["a"][0] + net)]), seconds)
        return f"<g>{translate}<g>{rotate}{inner}</g></g>"

    for i, body in enumerate(doc["bodies"]):
        out.append(body_group(i, body))
    for belt in belts:
        if "frames" in belt:
            # Pulleys on moving bodies: the belt is drawn over the bodies, like a strip.
            out.append(_belt(belt, animated, seconds, sw, frame, step))
    for groove in grooves:
        frames = groove["frames"]
        d0 = _polyline(frames[frame if not animated else 0])
        motion = (
            _anim("d", _values([_polyline(f) for f in frames], step), seconds, transform=False)
            if animated
            else ""
        )
        out.append(
            f'<path class="flexedge" stroke-width="{_f(groove["width"] + 2 * sw)}" d="{d0}">{motion}</path>'
        )
        out.append(
            f'<path class="groove" stroke-width="{_f(groove["width"])}" d="{d0}">{motion}</path>'
        )
    for strip in strips:
        frames = strip["frames"]
        width = max(strip["width"], sw * 2.2)
        d0 = _polyline(frames[frame if not animated else 0])
        motion = (
            _anim("d", _values([_polyline(f) for f in frames], step), seconds, transform=False)
            if animated
            else ""
        )
        out.append(
            f'<path class="flexedge" stroke-width="{_f(width + 2 * sw)}" d="{d0}">{motion}</path>'
        )
        out.append(f'<path class="flex" stroke-width="{_f(width)}" d="{d0}">{motion}</path>')
    out.append("</g></svg>")
    return "".join(out)


def _belt(belt: dict, animated: bool, seconds: float, sw: float, frame: int, step: int = 1) -> str:
    frames = belt.get("frames")
    pts = frames[min(frame, len(frames) - 1)] if frames and not animated else belt["points"]
    length = sum(
        math.hypot(pts[(i + 1) % len(pts)][0] - p[0], pts[(i + 1) % len(pts)][1] - p[1])
        for i, p in enumerate(pts)
    )
    width = max(belt["width"], sw * 2.0)
    style = belt["style"]
    wanted = {"belt": 2.4, "chain": 1.6, "cable": 3.0}[style] * width
    net = belt.get("net_travel", 0.0)
    if abs(net) > 1e-6:
        period = abs(net) / max(1, round(abs(net) / wanted))
    else:
        period = length / max(1, round(length / wanted))
    mark = period * (0.5 if style != "cable" else 0.25)
    d = _polyline(pts, closed=True)
    motion = ""
    if animated and len(set(belt["travel"])) > 1:
        vals = [_f(-t) for t in belt["travel"]] + [_f(-(belt["travel"][0] + net))]
        motion = f'<animate attributeName="stroke-dashoffset" values="{";".join(vals)}" dur="{_f(seconds)}s" repeatCount="indefinite"/>'
    offset = -belt["travel"][min(frame, len(belt["travel"]) - 1)]
    band = width if style != "cable" else width * 0.45
    shape = ""
    if animated and frames:
        # Pulleys on moving bodies: the path itself changes from frame to frame.
        shape = _anim(
            "d",
            _values([_polyline(f, closed=True) for f in frames], step),
            seconds,
            transform=False,
        )
    return (
        f'<path class="flexedge" stroke-width="{_f(band + 2 * sw)}" d="{d}">{shape}</path>'
        f'<path class="flex" stroke-width="{_f(band)}" d="{d}">{shape}</path>'
        f'<path fill="none" stroke="var(--jy-ink)" opacity=".55" stroke-width="{_f(band * 0.5)}" stroke-dasharray="{_f(mark * 0.45)} {_f(period - mark * 0.45)}" '
        f'stroke-dashoffset="{_f(offset)}" d="{d}">{motion}{shape}</path>'
    )


#: Control distance of the four cubic curves that draw a circle.
_KAPPA = 0.5523


def _disc_points(frame: list[float], count: int | None = None) -> list[list[float]]:
    """With ``count``: that many points round the outline, from the first radius.
    Without: the thirteen points of four cubic curves that draw the outline."""
    cx, cy, ax, ay, bx, by = frame
    if count:
        return [
            [
                cx
                + math.cos(2 * math.pi * j / count) * ax
                + math.sin(2 * math.pi * j / count) * bx,
                cy
                + math.cos(2 * math.pi * j / count) * ay
                + math.sin(2 * math.pi * j / count) * by,
            ]
            for j in range(count)
        ]
    k = _KAPPA
    units = [(1, 0), (1, k), (k, 1), (0, 1), (-k, 1), (-1, k), (-1, 0), (-1, -k), (-k, -1),
             (0, -1), (k, -1), (1, -k), (1, 0)]  # fmt: skip
    return [[cx + u * ax + v * bx, cy + u * ay + v * by] for u, v in units]


def _item_path(item: dict, k: int, part: str = "") -> str:
    """One frame of a projected item: a closed outline for a ring or a disc, an
    open line otherwise. A single point is a line of no length, which round
    ends turn into a dot. ``part='spokes'`` gives a disc's radial marks."""
    frames = item["frames"]
    pts = frames[min(k, len(frames) - 1)]
    if item["kind"] == "disc":
        if part == "spokes":
            cx, cy = pts[0], pts[1]
            return "".join(
                f"M{_f(cx)},{_f(cy)}L{_f(x)},{_f(y)}" for x, y in _disc_points(pts, item["spokes"])
            )
        p = _disc_points(pts)
        return (
            f"M{_f(p[0][0])},{_f(p[0][1])}"
            + "".join(
                "C" + " ".join(f"{_f(x)},{_f(y)}" for x, y in p[i : i + 3]) for i in (1, 4, 7, 10)
            )
            + "Z"
        )
    if len(pts) == 1:
        pts = [pts[0], pts[0]]
    return _polyline(pts, closed=item["kind"] == "ring")


def _item_paint(item: dict, target, sw: float) -> str:
    """The painted element or elements of an item. ``target(part)`` gives the
    attribute that names the geometry: ``d="..."`` for a path, or ``href="#id"``
    for a reference to an animated path."""
    main = target("")
    tag = "use" if main.startswith("href") else "path"
    if item["kind"] == "ring":
        return f'<{tag} class="s r-{item["role"]}" {main}/>'
    if item["kind"] == "disc":
        out = f'<{tag} class="s r-{item["role"]}" {main}/>'
        if item["spokes"]:
            out += f'<{tag} class="spoke" stroke-width="{_f(sw * 0.9)}" {target("spokes")}/>'
        return out
    width = item["width"]
    return (
        f'<{tag} class="flexedge" stroke-width="{_f(width + 2 * sw)}" {main}/>'
        f'<{tag} class="l-{item["role"]}" stroke-width="{_f(width)}" {main}/>'
    )


def _faces(space: dict, item: dict, k: int, sw: float) -> str:
    """The solids of one frame as outlines, farthest first. There are many, so they
    are written short: whole tenths of a millimetre, each point from the one before."""
    out = [f'<g transform="scale(.1)" stroke-width="{_f(sw * 5)}">']
    for role, tone, pts in solid.facets(space, item, k):
        whole = [(round(10 * x), round(10 * y)) for x, y in pts.tolist()]
        steps = " ".join(f"{x - p} {y - q}" for (p, q), (x, y) in pairwise(whole))
        d = f"M{whole[0][0]} {whole[0][1]}l{steps}z".replace(" -", "-")
        out.append(f'<path class="{"f k" if role == "mark" else f"f {role[0]}{tone}"}" d="{d}"/>')
    return "".join([*out, "</g>"])


def _space(
    doc: dict, animated: bool, seconds: float, sw: float, frame: int, step: int, uid: str
) -> str:
    """A spatial mechanism: projected items, drawn farthest first.

    Animated, each item is one path in ``<defs>`` whose outline moves; the
    picture is a stack of groups, one per drawing order, that refer to those
    paths, and only the group of the order in force is visible.
    """
    space = doc["space"]
    items, orders, order_at = space["items"], space["order"], space["order_at"]
    n = doc["frames"]
    out = []
    if not animated:
        k = frame % n
        for i in orders[order_at[k]]:
            item = items[i]
            if item["kind"] == "solid":
                out.append(_faces(space, item, k, sw))
                continue
            out.append(
                _item_paint(item, lambda part, item=item: f'd="{_item_path(item, k, part)}"', sw)
            )
        for trace in doc.get("traces", []):
            x, y = trace["points"][k]
            out.append(f'<circle class="tracer" cx="{_f(x)}" cy="{_f(y)}" r="{_f(sw * 2.4)}"/>')
        return "".join(out)
    keys = list(range(0, n, step))
    out.append("<defs>")
    for i, item in enumerate(items):
        if item["kind"] == "solid":
            # Faces come and go as a gear turns, so each frame is a picture of its own.
            out.append(f'<g id="{uid}i{i}">')
            for k in range(n):
                times = ";".join(
                    _f4(t) for t in ([0, 1 / n] if k == 0 else [0, k / n, (k + 1) / n])
                )
                shown = "inline;none" if k == 0 else "none;inline;none"
                if k == n - 1:
                    times, shown = times.rsplit(";", 1)[0], "none;inline"
                out.append(
                    f'<g display="{"none" if k else "inline"}"><animate attributeName="display" '
                    f'values="{shown}" keyTimes="{times}" dur="{_f(seconds)}s" '
                    f'repeatCount="indefinite" calcMode="discrete"/>{_faces(space, item, k, sw)}</g>'
                )
            out.append("</g>")
            continue
        for part in ("", "spokes") if item.get("spokes") else ("",):
            motion = ""
            if len(item["frames"]) > 1:
                values = ";".join(_item_path(item, k, part) for k in [*keys, n])
                motion = _anim("d", values, seconds, transform=False)
            out.append(
                f'<path id="{uid}i{i}{part[:1]}" d="{_item_path(item, 0, part)}">{motion}</path>'
            )
    out.append("</defs>")
    used = [order_at[k] for k in keys]
    for e in sorted(set(used)):
        shown = [u == e for u in used]
        head = "<g>"
        if not all(shown):
            # Visible while this order is in force: one value per change.
            changes = [j for j in range(len(keys)) if j == 0 or shown[j] != shown[j - 1]]
            values = ";".join("visible" if shown[j] else "hidden" for j in changes)
            times = ";".join(_f4(j / len(keys)) for j in changes)
            head = (
                f'<g visibility="{"visible" if shown[0] else "hidden"}">'
                f'<animate attributeName="visibility" values="{values}" keyTimes="{times}" '
                f'dur="{_f(seconds)}s" repeatCount="indefinite" calcMode="discrete"/>'
            )
        out.append(head)
        for i in orders[e]:
            if items[i]["kind"] == "solid":
                out.append(f'<use href="#{uid}i{i}"/>')
                continue
            out.append(_item_paint(items[i], lambda part, i=i: f'href="#{uid}i{i}{part[:1]}"', sw))
        out.append("</g>")
    for trace in doc.get("traces", []):
        pts = trace["points"]
        xy = [f"{_f(x)},{_f(y)}" for x, y in pts]
        out.append(
            f'<g transform="translate({xy[0]})">{_anim("translate", _values(xy, step), seconds)}'
            f'<circle class="tracer" r="{_f(sw * 2.4)}"/></g>'
        )
    return "".join(out)


def _f4(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"
