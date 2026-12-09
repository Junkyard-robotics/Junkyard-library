"""Checks on the built site: every mechanism has a page, the disclaimer is on
every page, no banned claim word appears, and every internal link resolves."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BANNED = re.compile(r"\b(tested|proven|validated|verified)\b", re.I)
DISCLAIMER = "Computed kinematics. Not checked for strength, fit or manufacture."


def main(root: Path) -> int:
    problems: list[str] = []
    catalog = json.loads((root / "catalog.json").read_text())
    for m in catalog["mechanisms"]:
        if not (root / "mechanisms" / m["id"] / "index.html").is_file():
            problems.append(f"no page for {m['id']}")
    pages = sorted(root.rglob("*.html"))
    base = None
    for page in pages:
        html = page.read_text()
        text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", html, flags=re.S)
        rel = page.relative_to(root)
        if DISCLAIMER not in html:
            problems.append(f"{rel}: disclaimer missing")
        if found := BANNED.search(text):
            problems.append(f"{rel}: banned word '{found.group(0)}'")
        for href in re.findall(r'(?:href|src)="([^"#?]+)', html):
            if re.match(r"[a-z]+:", href) or href.startswith("//"):
                continue
            if base is None:  # the deployment sub-path: taken from the first catalog link seen
                marker = re.search(r'href="([^"]*)catalog\.json"', html)
                base = marker.group(1) if marker else "/"
            if not href.startswith(base):
                problems.append(f"{rel}: link outside the site base: {href}")
                continue
            target = root / href[len(base) :]
            if not (target.is_file() or (target / "index.html").is_file()):
                problems.append(f"{rel}: broken link {href}")
    for line in sorted(set(problems)):
        print(line)
    print(f"{len(pages)} pages, {len(catalog['mechanisms'])} mechanisms, {len(set(problems))} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
