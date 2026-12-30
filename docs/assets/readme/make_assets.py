"""Make the README images in docs/assets/readme/ from the build in dist/.

- hero.svg: the animated plates of the chosen mechanisms in one grid, drawn by
  junkyard.render.svg.plate_svg (animated, light theme) from dist/motion/.
- social-preview.png (1280 x 640): thumbnails from junkyard.render.png.thumbnail.
- badge-*.svg: static badges; the mechanism count is read from dist/catalog.json.

Run from the repository root after `uv run junkyard build`:

    uv run --with pillow python docs/assets/readme/make_assets.py
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from junkyard.render import png, svg, tokens

ROOT = Path.cwd()
import os
DIST = Path(os.environ.get("JY_DIST", ROOT / "dist"))
OUT = Path(os.environ.get("JY_OUT", ROOT / "docs/assets/readme"))
IDS = [
    "linkage.four_bar_crank_rocker",
    "linkage.slider_crank",
    "linkage.jansen_leg",
    "gear.planetary_set",
    "cam_intermittent.geneva_drive",
    "cam_intermittent.disc_cam_roller_follower",
    "cam_intermittent.ratchet_and_pawl",
    "compliant_joint.cross_strip_pivot",
    "gripper.parallel_jaw",
]
COLS = 3
TILE = 300
GAP = 12


def motion(mid: str) -> dict:
    doc = json.loads((DIST / "api/v1/mechanisms" / f"{mid}.json").read_text())
    return json.loads((DIST / doc["variants"][0]["motion"]).read_text())


def tile(mid: str, i: int) -> str:
    text = svg.plate_svg(motion(mid), animated=True, theme="light")
    # Make ids unique per tile so patterns don't collide inside one file.
    text = text.replace("jy-hatch", f"jy-hatch-{i}")
    for uid in set(re.findall(r'id="(jy\d+[^"]*)"', text)):
        text = text.replace(uid, f"t{i}{uid}")
    r, c = divmod(i, COLS)
    x, y = GAP + c * (TILE + GAP), GAP + r * (TILE + GAP)
    return text.replace("<svg ", f'<svg x="{x}" y="{y}" width="{TILE}" height="{TILE}" ', 1)


def hero() -> Path:
    rows = -(-len(IDS) // COLS)
    w = GAP + COLS * (TILE + GAP)
    h = GAP + rows * (TILE + GAP)
    bg = tokens.LIGHT["frame"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="Computed motion of {len(IDS)} mechanisms from the Junkyard library">',
        f'<rect width="{w}" height="{h}" rx="16" fill="{bg}"/>',
    ]
    parts += [tile(mid, i) for i, mid in enumerate(IDS)]
    parts.append("</svg>")
    path = OUT / "hero.svg"
    path.write_text("".join(parts) + "\n", encoding="utf-8")
    return path


def social(count_line: str) -> Path:
    W, H = 1280, 640
    bg = tokens.LIGHT["bg"]
    ink = tokens.LIGHT["ink"]
    img = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(img)
    font_paths = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"]
    font_path = next(p for p in font_paths if Path(p).exists())
    big = ImageFont.truetype(font_path, 76)
    small = ImageFont.truetype(font_path.replace(" Bold", ""), 32)
    draw.text((64, 70), "Junkyard library", fill=ink, font=big)
    draw.text((64, 170), "Open library of robot mechanisms with computed motion", fill=ink, font=small)
    draw.text((64, 215), count_line, fill=ink, font=small)
    size, gap = 200, 18
    n = min(len(IDS), 5)
    x0 = (W - (n * size + (n - 1) * gap)) // 2
    for k, mid in enumerate(IDS[:n]):
        thumb = Image.open(io.BytesIO(png.thumbnail(motion(mid), pixels=size))).convert("RGB")
        img.paste(thumb, (x0 + k * (size + gap), 320))
    draw.text((64, 560), "Computed kinematics. Not checked for strength, fit or manufacture.", fill=ink, font=ImageFont.truetype(font_path.replace(" Bold", ""), 24))
    path = OUT / "social-preview.png"
    img.save(path, optimize=True)
    return path


def badge(name: str, label: str, value: str, colour: str) -> Path:
    """A flat two-part badge, sized for 11 px Verdana-like text."""
    lw, vw = 6 * len(label) + 12, 6 * len(value) + 12
    w = lw + vw
    text = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" role="img" aria-label="{label}: {value}">'
        f'<rect width="{lw}" height="20" fill="#555"/><rect x="{lw}" width="{vw}" height="20" fill="{colour}"/>'
        '<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">'
        f'<text x="{lw / 2}" y="14">{label}</text><text x="{lw + vw / 2}" y="14">{value}</text></g></svg>\n'
    )
    path = OUT / f"badge-{name}.svg"
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    counts = json.loads((DIST / "catalog.json").read_text())["counts"]
    print(hero())
    print(social(f"{counts['ready']} mechanisms in {counts['families_with_mechanisms']} families"))
    print(badge("mechanisms", "mechanisms", str(counts["ready"]), "#2177D9"))
    print(badge("python", "python", ">=3.11", "#3776AB"))
    print(badge("license", "license", "Apache-2.0 / CC BY 4.0", "#22262B"))
