"""Solved results shipped with the repository, so a fresh checkout need not solve every mechanism.

``prebuilt/<id>.json`` holds what solving a mechanism produced and the record
document needs: whether it is ready, its gate summary, its published variants,
its computed values and its motion signature. Each file carries the content key
of the build cache (the mechanism's three files and the engine code); a file
whose key differs from the current one is stale and is not used. Everything
else in a record (text, labels, links) is read from the current files, so the
record document comes out the same as from a fresh build.

A full ``junkyard build`` writes these files; ``junkyard.api.Library`` reads them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from junkyard.build.mechanism import MechanismBuild, content_hash
from junkyard.catalog import Entry

PREBUILT_DIR = "prebuilt"


@dataclass
class _Result:
    computed: dict
    signature: dict


@dataclass
class _Variant:
    name: str
    params: dict
    published: bool = True
    result: _Result | None = None


@dataclass
class PrebuiltBuild:
    """Stands in for a :class:`MechanismBuild` where ``emit.record_document`` reads one."""

    entry: Entry
    ready: bool
    gates: list[dict]
    variants: list[_Variant] = field(default_factory=list)
    result: _Result | None = None

    @property
    def id(self) -> str:
        return self.entry.id

    @property
    def default(self) -> _Variant:
        return _Variant("default", {}, True, self.result)

    def gate_summary(self) -> list[dict]:
        return self.gates


def solved_document(build: MechanismBuild, key: str) -> dict:
    """The part of a build that ``prebuilt/<id>.json`` keeps."""
    doc: dict = {"id": build.id, "key": key, "ready": build.ready}
    if build.ready:
        result = build.default.result
        doc |= {
            "gates": build.gate_summary(),
            "variants": [
                {"name": v.name, "params": v.params} for v in build.variants if v.published
            ],
            "computed": result.computed,
            "motion_signature": result.signature,
        }
    return doc


def write(root: Path, builds: list[MechanismBuild], engine: str) -> Path:
    """Write ``prebuilt/`` from a full build; files of ids no longer built are removed."""
    folder = Path(root) / PREBUILT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    keep = set()
    for build in builds:
        path = folder / f"{build.id}.json"
        keep.add(path.name)
        text = json.dumps(
            solved_document(build, content_hash(build.entry, engine)),
            indent=1,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        text += "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    for path in folder.glob("*.json"):
        if path.name not in keep:
            path.unlink()
    return folder


def load(root: Path, entry: Entry, key: str) -> PrebuiltBuild | None:
    """The shipped result for ``entry``, or ``None`` if there is none or it is stale."""
    path = Path(root) / PREBUILT_DIR / f"{entry.id}.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if doc.get("key") != key or doc.get("id") != entry.id:
        return None
    if not doc.get("ready"):
        return PrebuiltBuild(entry, False, [])
    return PrebuiltBuild(
        entry,
        True,
        doc["gates"],
        [_Variant(v["name"], v["params"]) for v in doc["variants"]],
        _Result(doc["computed"], doc["motion_signature"]),
    )
