"""``junkyard build``: run the whole pipeline."""

from __future__ import annotations

import contextlib
import pickle
import shutil
from collections.abc import Callable
from pathlib import Path

import junkyard
from junkyard.build import emit as emitter
from junkyard.build.mechanism import (
    MechanismBuild,
    build_mechanism,
    content_hash,
    engine_fingerprint,
)
from junkyard.catalog import Catalog, load_catalog
from junkyard.project import DIST_DIR, REPO_ROOT

CACHE_DIR = ".cache/build"


def build(
    root: Path | str = REPO_ROOT,
    out: Path | str | None = None,
    only: list[str] | None = None,
    use_cache: bool = True,
    progress: Callable[[MechanismBuild, bool], None] | None = None,
) -> tuple[dict, list[MechanismBuild], Catalog]:
    """Build the catalog under ``root`` into ``out``. Returns (report, builds, catalog).

    With ``only``, just those mechanisms are solved and nothing is written,
    which is what an author wants while fixing one record.
    """
    root = Path(root)
    catalog = load_catalog(root, only)
    engine = engine_fingerprint(Path(junkyard.__file__).parent)
    cache = root / CACHE_DIR
    builds: list[MechanismBuild] = []
    rejected: list[str] = []
    for mid in sorted(only or catalog.entries):
        entry = catalog[mid]
        if not only and entry.record.review_status == "rejected":
            rejected.append(mid)  # a person said no: it is not published
            continue
        key = content_hash(entry, engine)
        cached = cache / f"{mid}.{key[:24]}.pickle"
        result = None
        if use_cache and cached.exists():
            try:
                result = pickle.loads(cached.read_bytes())
                result.entry = entry
            except Exception:
                result = None
        hit = result is not None
        if result is None:
            result = build_mechanism(entry)
            if use_cache:
                cache.mkdir(parents=True, exist_ok=True)
                for old in cache.glob(f"{mid}.*.pickle"):
                    old.unlink()
                with contextlib.suppress(Exception):
                    cached.write_bytes(pickle.dumps(_slim(result)))
        builds.append(result)
        if progress:
            progress(result, hit)
    if only:
        return (
            {"counts": {"total": len(builds), "ready": sum(b.ready for b in builds)}},
            builds,
            catalog,
        )
    out = Path(out) if out is not None else root / DIST_DIR
    if out.exists():
        shutil.rmtree(out)
    report = emitter.emit(builds, catalog, out, rejected)
    return report, builds, catalog


def _slim(result: MechanismBuild) -> MechanismBuild:
    """Drop what cannot or need not be cached (solver closures); keep numbers and documents."""
    import copy

    slim = copy.copy(result)
    slim.variants = []
    for v in result.variants:
        c = copy.copy(v)
        if v.result is not None and v is not result.variants[0]:
            c.result = None
        elif v.result is not None:
            c.result = _SlimResult(v.result.computed, v.result.signature)
        slim.variants.append(c)
    return slim


class _SlimResult:
    """The parts of a SimResult the emitter reads."""

    def __init__(self, computed: dict, signature: dict) -> None:
        self.computed = computed
        self.signature = signature
