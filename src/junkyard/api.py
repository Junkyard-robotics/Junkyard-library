"""The Python interface to the library, shared by the CLI and the MCP server.

Every answer is a plain dictionary carrying ``library_version``, ``catalog_hash``
and the disclaimer. Answers are deterministic: the same call on the same
catalog gives the same bytes (invariant J5).
"""

from __future__ import annotations

import pickle
import sys
from pathlib import Path

import junkyard
from junkyard import DISCLAIMER, SCHEMA_VERSION, __version__, prebuilt
from junkyard.build import emit as emitter
from junkyard.build.mechanism import (
    MechanismBuild,
    build_variant,
    content_hash,
    engine_fingerprint,
)
from junkyard.build.pipeline import CACHE_DIR, build
from junkyard.kin import signature as sig
from junkyard.kin.system import CompileError
from junkyard.project import REPO_ROOT
from junkyard.search import TextIndex, match_label

COMPARE_ROWS = (
    "canonical_name", "family", "solver", "input_motion", "output_motion", "dof", "compliant", "summary",
)  # fmt: skip


def _report_to_stderr(result: MechanismBuild, hit: bool) -> None:
    """Build progress goes to stderr: stdout carries the MCP messages and ``--json`` answers."""
    state = "ready" if result.ready else "FAILED"
    print(
        f"junkyard:   {state} {result.id}{' (cached)' if hit else ''}", file=sys.stderr, flush=True
    )


class Library:
    """A loaded catalog whose records are solved when first needed.

    Opening only reads the text files. A mechanism's record comes, in this
    order, from the local build cache, from the solved results shipped in
    ``prebuilt/`` (used only when its content key matches) or from solving it
    now. ``catalog_hash`` and search need every record, so they solve whatever
    neither source has; with current ``prebuilt/`` files that is nothing.
    """

    def __init__(self, root: Path | str = REPO_ROOT) -> None:
        from junkyard.catalog import load_catalog

        self.root = Path(root)
        self.catalog = load_catalog(self.root)  # raises RegistryError listing every problem
        self._solved: dict[str, dict | None] = {}  # id -> record document, None if not ready
        self._engine: str | None = None
        self._documents: dict[str, dict] | None = None
        self._envelope: dict | None = None
        self._text_index: TextIndex | None = None

    # -- records, solved when first needed -----------------------------------
    def _load(self, ids: list[str]) -> None:
        """Make the record documents of ``ids`` available, solving only those no source has."""
        missing = [mid for mid in ids if mid not in self._solved]
        if not missing:
            return
        if self._engine is None:
            self._engine = engine_fingerprint(Path(junkyard.__file__).parent)
        cache = self.root / CACHE_DIR
        todo = []
        for mid in missing:
            entry = self.catalog[mid]
            key = content_hash(entry, self._engine)
            found = None
            cached = cache / f"{mid}.{key[:24]}.pickle"
            if cached.exists():
                try:
                    found = pickle.loads(cached.read_bytes())
                    found.entry = entry
                except Exception:
                    found = None
            if found is None:
                found = prebuilt.load(self.root, entry, key)
            if found is None:
                todo.append(mid)
            else:
                self._keep(found)
        if todo:
            print(
                f"junkyard: solving {len(todo)} mechanism(s) with no current prebuilt or cached "
                "result; this can take minutes, and the result is cached for next time.",
                file=sys.stderr,
                flush=True,
            )
            for result in build(self.root, only=todo, progress=_report_to_stderr)[1]:
                self._keep(result)

    def _keep(self, result) -> None:
        self._solved[result.id] = (
            emitter.record_document(result, self.catalog) if result.ready else None
        )

    def _document(self, mid: str) -> dict | None:
        self._load([mid])
        return self._solved[mid]

    @property
    def documents(self) -> dict[str, dict]:
        """Every ready record of the catalog, by id."""
        if self._documents is None:
            self._load(sorted(self.catalog.entries))
            self._documents = {
                mid: doc for mid, doc in sorted(self._solved.items()) if doc is not None
            }
        return self._documents

    @property
    def envelope(self) -> dict:
        """The fields of every answer. ``catalog_hash`` is always that of the whole catalog."""
        if self._envelope is None:
            self._envelope = {
                "library_version": __version__,
                "schema_version": SCHEMA_VERSION,
                "catalog_hash": emitter.catalog_hash(list(self.documents.values())),
                "disclaimer": DISCLAIMER,
            }
        return self._envelope

    @property
    def _text(self) -> TextIndex:
        if self._text_index is None:
            self._text_index = TextIndex(self.documents, self.catalog.vocab)
        return self._text_index

    # -- helpers ------------------------------------------------------------
    def _error(self, code: str, message: str) -> dict:
        return self.envelope | {"error": {"code": code, "message": message}}

    def _resolve(self, mechanism_id: str) -> str | None:
        mid = self.catalog.resolve_id(mechanism_id)
        return mid if mid is not None and self._document(mid) is not None else None

    # -- tools --------------------------------------------------------------
    def get_mechanism(self, mechanism_id: str) -> dict:
        mid = self._resolve(mechanism_id)
        if mid is None:
            return self._error("unknown_mechanism", f"no mechanism with id {mechanism_id!r}")
        return self.envelope | self._document(mid)

    def get_kinematics(self, mechanism_id: str) -> dict:
        mid = self._resolve(mechanism_id)
        if mid is None:
            return self._error("unknown_mechanism", f"no mechanism with id {mechanism_id!r}")
        doc = self._document(mid)
        entry = self.catalog[mid]
        return self.envelope | {
            "id": mid,
            "params": doc["params"],
            "description": entry.description.model_dump(mode="json", exclude_none=True),
            "computed": doc["computed"],
            "motion_signature": doc["motion_signature"],
        }

    def markdown(self, mechanism_id: str) -> str | None:
        mid = self._resolve(mechanism_id)
        return None if mid is None else emitter.markdown_twin(self._document(mid), self.envelope)

    def simulate_mechanism(
        self, mechanism_id: str, params: dict[str, float] | None = None, trajectory: bool = False
    ) -> dict:
        mid = self._resolve(mechanism_id)
        if mid is None:
            return self._error("unknown_mechanism", f"no mechanism with id {mechanism_id!r}")
        entry = self.catalog[mid]
        params = dict(params or {})
        known = {p.name: p for p in entry.record.params}
        for name, value in params.items():
            if name not in known:
                return self._error(
                    "unknown_param", f"{mid} has no parameter {name!r}; it has {', '.join(known)}"
                )
            lo, hi = known[name].range
            if not lo <= value <= hi:
                return self._error(
                    "param_out_of_range",
                    f"{name} = {value:g} is outside its range {lo:g} to {hi:g}",
                )
        try:
            variant = build_variant(entry, "custom", params, True)
        except CompileError as exc:  # pragma: no cover - build_variant reports these as gates
            return self._error("cannot_assemble", str(exc))
        out = self.envelope | {
            "id": mid,
            "params": variant.params,
            "gates": [g.to_dict() for g in variant.gates],
            "passed": variant.passed,
        }
        if variant.result is None:
            return out | {"error": {"code": "not_solved", "message": variant.gates[0].detail}}
        out |= {"computed": variant.result.computed, "motion_signature": variant.result.signature}
        if trajectory:
            out["trajectory"] = {
                "inputs": [round(float(v), 6) for v in variant.result.solution.inputs[:, 0]],
                "outputs": {
                    k: [round(float(x), 6) for x in v]
                    for k, v in sorted(variant.result.series.items())
                },
                "traces": {
                    k: [[round(float(x), 4), round(float(y), 4)] for x, y in v]
                    for k, v in sorted(variant.result.traces.items())
                },
            }
        return out

    def search_mechanisms(
        self,
        query: str = "",
        family: str | None = None,
        function: str | None = None,
        input_motion: str | None = None,
        output_motion: str | None = None,
        compliant: bool | None = None,
        limit: int = 10,
    ) -> dict:
        """Find mechanisms for a need. The answer says how the query was read and how well each result matches."""
        vocab = self.catalog.vocab
        filters = {
            k: v
            for k, v in (
                ("family", family),
                ("function", function),
                ("input_motion", input_motion),
                ("output_motion", output_motion),
                ("compliant", compliant),
            )
            if v is not None
        }
        reading = self._text.read(query)
        results = []
        for mid, doc in self.documents.items():
            if family and doc["family"] != family:
                continue
            if function and function not in {
                a for f in doc["functions"] for a in vocab.function_ancestors(f)
            }:
                continue
            if input_motion and doc["input_motion"] != input_motion:
                continue
            if output_motion and doc["output_motion"] != output_motion:
                continue
            if compliant is not None and (doc["compliant"] != "none") != compliant:
                continue
            score, matched, share = self._text.score(mid, doc, query, reading)
            if query.strip() and score == 0:
                continue
            results.append((round(score, 2), mid, matched, share))
        results.sort(key=lambda r: (-r[0], r[1]))
        answer = self.envelope | {
            "query": query,
            "resolution": {
                "functions": [fid for fid, _ in reading["functions"]],
                "motions": reading["motions"],
                "filters": filters,
                "words": [t for t, _, _ in reading["terms"]],
            },
            "total": len(results),
            "results": [
                {
                    "id": mid,
                    "score": score,
                    "match": match_label(share) if query.strip() else None,
                    "match_percent": round(100 * share) if query.strip() else None,
                    "matched": matched,
                    "canonical_name": self.documents[mid]["canonical_name"],
                    "summary": self.documents[mid]["summary"],
                    "family": self.documents[mid]["family"],
                    "input_motion": self.documents[mid]["input_motion"],
                    "output_motion": self.documents[mid]["output_motion"],
                }
                for score, mid, matched, share in results[: max(limit, 0)]
            ],
        }
        if query.strip() and (not results or match_label(results[0][3]) == "weak"):
            answer["note"] = (
                "Few words of this need were found in the library, so these are only the nearest "
                "records: check each one, or try other words, a filter or search_by_motion."
            )
        return answer

    def search_by_motion(
        self,
        path: list[list[float]] | None = None,
        profile: list[float] | None = None,
        input_motion: str | None = None,
        output_motion: str | None = None,
        limit: int = 10,
        closed: bool | None = None,
        like: str | None = None,
    ) -> dict:
        """Find mechanisms by what their motion looks like.

        ``path``: points [[x, y], ...] a point should follow, in any position,
        size, orientation, direction or starting point. A path whose ends are
        far apart is read as open, swept there and back, as a rocking point
        traces it; ``closed`` overrides that reading. ``profile``: output values
        at equal steps of the input over one cycle. ``like``: a mechanism id,
        whose own traced paths (or, without any, its output profiles) are the
        target. Any of these can be combined with the motion types. The distance
        is 0 for the same shape and at most 2; it is not a physical quantity.
        """
        import numpy as np

        targets_given = sum(x is not None for x in (path, profile, like))
        if targets_given == 0 and not (input_motion or output_motion):
            return self._error(
                "bad_request",
                "give a path, a profile, a mechanism to look like, or at least one motion type",
            )
        if targets_given > 1:
            return self._error("bad_request", "give only one of path, profile and like")
        motions = self.catalog.vocab.motions
        for name, value in (("input_motion", input_motion), ("output_motion", output_motion)):
            if value is not None and value not in motions:
                return self._error(
                    "bad_request",
                    f"{name} {value!r} is unknown; choose one of {', '.join(motions)}",
                )
        targets: list[tuple[str | None, list[float]]] = []
        kind = "types"
        read_as = None
        try:
            if path is not None:
                pts = np.asarray(path, dtype=float)
                if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 3 or not np.isfinite(pts).all():
                    raise ValueError("a path needs at least three [x, y] points")
                if np.ptp(pts, axis=0).max() < 1e-12:
                    raise ValueError("the points of the path are all the same")
                is_open = sig.is_open(pts) if closed is None else not closed
                if is_open:
                    pts = sig.there_and_back(pts)
                read_as = "open, swept there and back" if is_open else "closed"
                targets, kind = [(None, sig.path_descriptor(pts))], "paths"
            elif profile is not None:
                values = np.asarray(profile, dtype=float)
                if values.ndim != 1 or len(values) < 4 or not np.isfinite(values).all():
                    raise ValueError("a profile needs at least four numbers")
                descriptor = sig.profile_descriptor(values)
                if not sig.has_shape(descriptor):
                    raise ValueError("the profile is flat: it has no shape to match")
                targets, kind = [(None, descriptor)], "profiles"
        except (ValueError, TypeError) as exc:
            return self._error("bad_request", str(exc))
        like_id = None
        if like is not None:
            like_id = self._resolve(like)
            if like_id is None:
                return self._error("unknown_mechanism", f"no mechanism with id {like!r}")
            own = self.documents[like_id]["motion_signature"]
            for k in ("paths", "profiles"):
                found = [(n, d) for n, d in sorted(own[k].items()) if sig.has_shape(d)]
                if found:
                    targets, kind = found, k
                    break
            if not targets:
                return self._error(
                    "bad_request", f"{like_id} has no traced path or output with a shape"
                )
        measure = sig.path_distance if kind == "paths" else sig.profile_distance
        results = []
        for mid, doc in self.documents.items():
            if input_motion and doc["input_motion"] != input_motion:
                continue
            if output_motion and doc["output_motion"] != output_motion:
                continue
            if mid == like_id:
                continue
            if not targets:
                results.append((None, mid, None, None, {}))  # no shape asked: no distance
                continue
            best = None
            for name, descriptor in sorted(doc["motion_signature"][kind].items()):
                if not sig.has_shape(descriptor):
                    continue
                for target_name, target in targets:
                    distance, how = measure(target, descriptor)
                    distance = round(distance, 4)
                    if best is None or distance < best[0]:
                        best = (distance, name, target_name, how)
            if best is not None:
                results.append((best[0], mid, best[1], best[2], best[3]))
        results.sort(key=lambda r: (r[0] or 0.0, r[1]))
        resolution: dict = {
            "by": {"paths": "path", "profiles": "profile", "types": "motion types"}[kind],
            "filters": {
                k: v
                for k, v in (("input_motion", input_motion), ("output_motion", output_motion))
                if v
            },
        }
        if like_id is not None:
            resolution["like"] = like_id
            resolution["by"] = {"paths": "path", "profiles": "profile"}[kind]
        if read_as is not None:
            resolution["path_read_as"] = read_as
        if targets and like is None:
            resolution["descriptor"] = targets[0][1]
        rows = []
        for distance, mid, matched, target_name, how in results[: max(limit, 0)]:
            row = {
                "id": mid,
                "distance": distance,
                "matched": matched,
                "canonical_name": self.documents[mid]["canonical_name"],
                "summary": self.documents[mid]["summary"],
                "input_motion": self.documents[mid]["input_motion"],
                "output_motion": self.documents[mid]["output_motion"],
            }
            if target_name is not None:
                row["like_matched"] = target_name
            row |= how
            rows.append(row)
        return self.envelope | {"resolution": resolution, "total": len(results), "results": rows}

    def compare_mechanisms(self, ids: list[str]) -> dict:
        if not 2 <= len(ids) <= 3:
            return self._error("bad_request", "compare takes two or three mechanism ids")
        resolved = [self._resolve(i) for i in ids]
        missing = [i for i, r in zip(ids, resolved, strict=True) if r is None]
        if missing:
            return self._error("unknown_mechanism", f"no mechanism with id {', '.join(missing)}")
        docs = [self._document(r) for r in resolved]
        rows = [{"property": key, "values": [d[key] for d in docs]} for key in COMPARE_ROWS]
        rows.append({"property": "functions", "values": [", ".join(d["functions"]) for d in docs]})
        for trait in ("backlash", "backdrivable", "self_locking", "part_count"):
            rows.append({"property": trait, "values": [d["traits"][trait] for d in docs]})
        headline = []
        for d in docs:
            primary = d["computed"].get("primary_output")
            out = d["computed"]["outputs"][primary] if primary else None
            headline.append(
                f"{primary}: {out['min']:g} to {out['max']:g} {out['unit']}" if out else None
            )
        rows.append({"property": "primary_output", "values": headline})
        return self.envelope | {"ids": resolved, "rows": rows}

    def list_vocabulary(self, kind: str = "families") -> dict:
        vocabulary = emitter.vocabulary_document(self.catalog)
        if kind not in vocabulary:
            return self._error(
                "bad_request",
                f"unknown vocabulary {kind!r}; choose one of {', '.join(sorted(vocabulary))}",
            )
        return self.envelope | {"kind": kind, "items": vocabulary[kind]}
