"""The Python interface to the library, shared by the CLI and the MCP server.

Every answer is a plain dictionary carrying ``library_version``, ``catalog_hash``
and the disclaimer. Answers are deterministic: the same call on the same
catalog gives the same bytes (invariant J5).
"""

from __future__ import annotations

import functools
import operator
import re
from pathlib import Path

from junkyard import DISCLAIMER, SCHEMA_VERSION, __version__
from junkyard.build import emit as emitter
from junkyard.build.mechanism import MechanismBuild, build_variant
from junkyard.build.pipeline import build
from junkyard.issues import RegistryError
from junkyard.kin import signature as sig
from junkyard.kin.system import CompileError
from junkyard.project import REPO_ROOT
from junkyard.vocab import normalize_phrase

_WORD = re.compile(r"[a-z0-9]+")
#: Words that carry no meaning in a need written in plain language.
_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "the",
        "to",
        "of",
        "into",
        "in",
        "on",
        "for",
        "with",
        "that",
        "which",
        "is",
        "it",
        "its",
        "from",
        "by",
        "or",
        "as",
        "be",
        "can",
        "i",
        "my",
        "me",
        "need",
        "want",
    ]
)

COMPARE_ROWS = (
    "canonical_name", "family", "solver", "input_motion", "output_motion", "dof", "compliant", "summary",
)  # fmt: skip


def _stem(word: str) -> str:
    """Crude stem so that 'pushes', 'pushing' and 'push' meet. Deterministic, no dictionary."""
    for suffix in ("ing", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= (3 if suffix == "s" else 4):
            return word[: -len(suffix)]
    return word


def _words(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP]


class Library:
    """A loaded and built catalog. Building uses the cache, so opening is fast after the first time."""

    def __init__(self, root: Path | str = REPO_ROOT) -> None:
        self.root = Path(root)
        catalog = None
        try:
            from junkyard.catalog import load_catalog

            catalog = load_catalog(self.root)
        except RegistryError:
            raise
        ids = sorted(catalog.entries)
        builds: list[MechanismBuild] = build(self.root, only=ids)[1] if ids else []
        self.catalog = catalog
        self.builds = {b.id: b for b in builds if b.ready}
        self.documents = {
            mid: emitter.record_document(b, catalog) for mid, b in sorted(self.builds.items())
        }
        self.envelope = {
            "library_version": __version__,
            "schema_version": SCHEMA_VERSION,
            "catalog_hash": emitter.catalog_hash(list(self.documents.values())),
            "disclaimer": DISCLAIMER,
        }

        self._index_words()

    def _index_words(self) -> None:
        """Words of each record by where they occur, and how rare each word is."""
        import math

        vocab = self.catalog.vocab
        self._word_sets: dict[str, tuple[set, set, set, set]] = {}
        seen: dict[str, int] = {}
        for mid, doc in self.documents.items():
            names = " ".join(
                [
                    doc["canonical_name"],
                    *functools.reduce(operator.iadd, doc["aliases"].values(), []),
                ]
            ).lower()
            name_words = set(_words(names) + _words(mid.replace(".", " ").replace("_", " ")))
            function_words: set[str] = set()
            for fid in doc["functions"]:
                term = vocab.functions[fid]
                function_words |= set(
                    _words(" ".join([fid.replace("_", " "), term.label, *term.aliases]))
                )
            summary_words = set(
                _words(doc["summary"] + " " + doc["readme"].get("What it does", ""))
            )
            body_words = set(_words(" ".join(doc["readme"].values())))
            self._word_sets[mid] = (name_words, function_words, summary_words, body_words)
            for w in name_words | function_words | summary_words | body_words:
                seen[w] = seen.get(w, 0) + 1
        n = max(len(self.documents), 1)
        self._rarity = {w: round(math.log(1 + n / count), 6) for w, count in seen.items()}

    # -- helpers ------------------------------------------------------------
    def _error(self, code: str, message: str) -> dict:
        return self.envelope | {"error": {"code": code, "message": message}}

    def _resolve(self, mechanism_id: str) -> str | None:
        mid = self.catalog.resolve_id(mechanism_id)
        return mid if mid in self.documents else None

    # -- tools --------------------------------------------------------------
    def get_mechanism(self, mechanism_id: str) -> dict:
        mid = self._resolve(mechanism_id)
        if mid is None:
            return self._error("unknown_mechanism", f"no mechanism with id {mechanism_id!r}")
        return self.envelope | self.documents[mid]

    def get_kinematics(self, mechanism_id: str) -> dict:
        mid = self._resolve(mechanism_id)
        if mid is None:
            return self._error("unknown_mechanism", f"no mechanism with id {mechanism_id!r}")
        doc = self.documents[mid]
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
        return None if mid is None else emitter.markdown_twin(self.documents[mid], self.envelope)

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
        """Find mechanisms for a need. The answer says how the query was understood."""
        vocab = self.catalog.vocab
        text = normalize_phrase(query)
        # Functions named in the query: an id, a label or an alias appearing as a phrase.
        wanted: list[str] = []
        for phrase, fid in sorted(vocab.phrases.items(), key=lambda kv: (-len(kv[0]), kv[0])):
            if phrase and re.search(rf"(^| ){re.escape(phrase)}( |$)", text) and fid not in wanted:
                wanted.append(fid)
        for fid in vocab.functions:
            if normalize_phrase(fid) in text and fid not in wanted:
                wanted.append(fid)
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
        words = _words(query)
        results = []
        for mid, doc in self.documents.items():
            if family and doc["family"] != family:
                continue
            own = {a for f in doc["functions"] for a in vocab.function_ancestors(f)}
            if function and function not in own:
                continue
            if input_motion and doc["input_motion"] != input_motion:
                continue
            if output_motion and doc["output_motion"] != output_motion:
                continue
            if compliant is not None and (doc["compliant"] != "none") != compliant:
                continue
            score = 0.0
            matched: list[str] = []
            for fid in wanted:
                if fid in doc["functions"]:
                    score += 10
                    matched.append(f"function {fid}")
                elif fid in own:
                    score += 2
                    matched.append(f"function {fid} (parent)")
            names = " ".join(
                [
                    doc["canonical_name"],
                    *functools.reduce(operator.iadd, doc["aliases"].values(), []),
                ]
            ).lower()
            if text and text in normalize_phrase(names):
                score += 20
                matched.append("name")
            name_words, function_words, summary_words, body_words = self._word_sets[mid]
            # A word found in few mechanisms says more than one found in most.
            for w in dict.fromkeys(words):
                rarity = self._rarity.get(w, 0.0)
                if w in name_words:
                    score += 3 * rarity
                elif w in summary_words:
                    score += 2 * rarity
                elif w in function_words:
                    score += 1.5 * rarity
                elif w in body_words:
                    score += 0.5 * rarity
            if query.strip() and score == 0:
                continue
            results.append((score, mid, matched))
        results.sort(key=lambda r: (-r[0], r[1]))
        return self.envelope | {
            "query": query,
            "resolution": {"functions": wanted, "filters": filters, "words": words},
            "total": len(results),
            "results": [
                {
                    "id": mid,
                    "score": round(score, 2),
                    "matched": matched,
                    "canonical_name": self.documents[mid]["canonical_name"],
                    "summary": self.documents[mid]["summary"],
                    "family": self.documents[mid]["family"],
                    "input_motion": self.documents[mid]["input_motion"],
                    "output_motion": self.documents[mid]["output_motion"],
                }
                for score, mid, matched in results[: max(limit, 0)]
            ],
        }

    def search_by_motion(
        self,
        path: list[list[float]] | None = None,
        profile: list[float] | None = None,
        input_motion: str | None = None,
        output_motion: str | None = None,
        limit: int = 10,
    ) -> dict:
        """Find mechanisms by what their motion looks like.

        ``path``: points [[x, y], ...] of a closed curve a point should follow, in
        any position, size and orientation. ``profile``: output values sampled at
        equal steps of the input over one cycle. Either can be combined with the
        motion types. The distance is 0 for the same shape and grows with the
        difference; it is not a physical quantity.
        """
        import numpy as np

        if path is None and profile is None and not (input_motion or output_motion):
            return self._error(
                "bad_request", "give a path, a profile, or at least one motion type to search by"
            )
        if path is not None and profile is not None:
            return self._error("bad_request", "give a path or a profile, not both")
        motions = self.catalog.vocab.motions
        for name, value in (("input_motion", input_motion), ("output_motion", output_motion)):
            if value is not None and value not in motions:
                return self._error(
                    "bad_request",
                    f"{name} {value!r} is unknown; choose one of {', '.join(motions)}",
                )
        target = None
        kind = "types"
        try:
            if path is not None:
                pts = np.asarray(path, dtype=float)
                if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 3 or not np.isfinite(pts).all():
                    raise ValueError("a path needs at least three [x, y] points")
                target, kind = np.array(sig.path_descriptor(pts)), "paths"
            elif profile is not None:
                values = np.asarray(profile, dtype=float)
                if values.ndim != 1 or len(values) < 4 or not np.isfinite(values).all():
                    raise ValueError("a profile needs at least four numbers")
                target, kind = np.array(sig.profile_descriptor(values)), "profiles"
        except (ValueError, TypeError) as exc:
            return self._error("bad_request", str(exc))
        results = []
        for mid, doc in self.documents.items():
            if input_motion and doc["input_motion"] != input_motion:
                continue
            if output_motion and doc["output_motion"] != output_motion:
                continue
            if target is None:
                results.append((0.0, mid, None))
                continue
            best = None
            for name, descriptor in sorted(doc["motion_signature"][kind].items()):
                distance = float(np.linalg.norm(np.array(descriptor) - target))
                if best is None or distance < best[0]:
                    best = (distance, name)
            if best is not None:
                results.append((round(best[0], 5), mid, best[1]))
        results.sort(key=lambda r: (r[0], r[1]))
        return self.envelope | {
            "resolution": {
                "by": {"paths": "path", "profiles": "profile", "types": "motion types"}[kind],
                "descriptor": None if target is None else [round(float(v), 5) for v in target],
                "filters": {
                    k: v
                    for k, v in (("input_motion", input_motion), ("output_motion", output_motion))
                    if v
                },
            },
            "total": len(results),
            "results": [
                {
                    "id": mid,
                    "distance": distance,
                    "matched": matched,
                    "canonical_name": self.documents[mid]["canonical_name"],
                    "summary": self.documents[mid]["summary"],
                    "input_motion": self.documents[mid]["input_motion"],
                    "output_motion": self.documents[mid]["output_motion"],
                }
                for distance, mid, matched in results[: max(limit, 0)]
            ],
        }

    def compare_mechanisms(self, ids: list[str]) -> dict:
        if not 2 <= len(ids) <= 3:
            return self._error("bad_request", "compare takes two or three mechanism ids")
        resolved = [self._resolve(i) for i in ids]
        missing = [i for i, r in zip(ids, resolved, strict=True) if r is None]
        if missing:
            return self._error("unknown_mechanism", f"no mechanism with id {', '.join(missing)}")
        docs = [self.documents[r] for r in resolved]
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
