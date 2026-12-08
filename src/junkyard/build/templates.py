"""``junkyard new-mechanism``: start a mechanism from a working one.

A template is a mechanism of this library that already passes every gate. The
scaffold copies its three files under the new id, so the author starts from
something that builds and changes it step by step.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from junkyard.project import MECHANISMS_DIR

#: Template name -> id of the mechanism it copies.
TEMPLATES = {
    "pin_joint": "linkage.pin_joint",
    "four_bar": "linkage.four_bar_crank_rocker",
    "slider_crank": "linkage.slider_crank",
    "gear_pair": "gear.spur_pair",
    "planetary": "gear.planetary_set",
}

_ID = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
#: Record fields that describe the template, not the new mechanism.
_RESET = ("aliases", "alternatives", "variant_of", "composed_of", "former_ids", "bio_analogues")


def scaffold(root: Path | str, mechanism_id: str, template: str = "four_bar") -> Path:
    """Create ``mechanisms/<family>/<slug>/`` from a template. Returns the new directory."""
    root = Path(root)
    if not _ID.match(mechanism_id):
        raise ValueError(
            f"{mechanism_id!r} is not an id of the form family.slug (lowercase, digits, underscores)"
        )
    if template not in TEMPLATES:
        raise ValueError(
            f"unknown template {template!r}; choose one of {', '.join(sorted(TEMPLATES))}"
        )
    family, slug = mechanism_id.split(".")
    source_family, source_slug = TEMPLATES[template].split(".")
    source = root / MECHANISMS_DIR / source_family / source_slug
    target = root / MECHANISMS_DIR / family / slug
    if not source.is_dir():
        raise ValueError(f"template mechanism {TEMPLATES[template]!r} is not in this library")
    if target.exists():
        raise ValueError(f"{target.relative_to(root)} already exists")

    record = (source / "mechanism.yaml").read_text(encoding="utf-8")
    record = _drop_blocks(record, _RESET)
    name = slug.replace("_", " ").capitalize()
    record = re.sub(r"^id: .*$", f"id: {mechanism_id}", record, flags=re.M)
    record = re.sub(r"^canonical_name: .*$", f"canonical_name: {name}", record, flags=re.M)
    record = re.sub(r"^family: .*$", f"family: {family}", record, flags=re.M)
    if family != source_family:
        record = re.sub(r"^subfamily: .*\n", "", record, flags=re.M)
    record = re.sub(r"^review_status: .*$", "review_status: unreviewed", record, flags=re.M)
    record = re.sub(
        r"^updated_at: .*$", f"updated_at: {date.today().isoformat()}", record, flags=re.M
    )

    target.mkdir(parents=True)
    (target / "mechanism.yaml").write_text(record, encoding="utf-8")
    for name in ("description.yaml", "README.md"):
        (target / name).write_text((source / name).read_text(encoding="utf-8"), encoding="utf-8")
    return target


def _drop_blocks(text: str, keys: tuple[str, ...]) -> str:
    """Remove top-level YAML keys and their indented blocks."""
    out, skipping = [], False
    for line in text.splitlines():
        top = not line.startswith((" ", "\t")) and line.strip() != ""
        if top:
            skipping = line.split(":", 1)[0] in keys
        if not skipping:
            out.append(line)
    return "\n".join(out) + "\n"
