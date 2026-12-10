"""Benchmarks of the search: does a need, or a motion, find the right mechanism?

Text. Each question has a need and the ids that answer it; it is answered
when one of those ids is among the first results of ``search_mechanisms``.
Two question files:

- ``need_to_mechanism.yaml``, the tuning set: the search may be adjusted
  until these come out right;
- ``need_to_mechanism_held_out.yaml``, written separately from the search and
  never used to adjust it, so its numbers say how the search does on needs it
  was not shaped for. It also holds needs the library cannot answer
  (``expect: []``): those should come back with ``match: weak``.

Questions whose mechanisms are not in the catalog yet are skipped and counted.

Motion. For every mechanism with a traced path or an output profile, the
path or profile is changed the way a person would give it (moved, turned,
drawn backwards or mirrored, drawn open, sketched with 25 points and a
wobble) and searched with ``search_by_motion``. It is answered when the first
result is the mechanism itself or one whose motion has the same shape
(distance below :data:`SAME_SHAPE`). The changes use a fixed seed, so the
report is the same on every run.

The report measures the search, not any mechanism.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from junkyard.api import Library
from junkyard.kin import signature as sig

TEXT_SETS = {
    "tuning": "need_to_mechanism.yaml",
    "held_out": "need_to_mechanism_held_out.yaml",
}
#: Two motions closer than this are the same shape for the motion benchmark.
SAME_SHAPE = 0.05
_SEED = 20261210


def run_text(library: Library, questions_file: Path) -> dict:
    questions = yaml.safe_load(Path(questions_file).read_text(encoding="utf-8"))["questions"]
    rows = []
    for n, q in enumerate(questions, 1):
        expected = [library.catalog.resolve_id(i) or i for i in q["expect"]]
        answer = library.search_mechanisms(q["need"], limit=10)
        found = [r["id"] for r in answer["results"]]
        first_match = answer["results"][0]["match"] if answer["results"] else None
        row = {"n": n, "need": q["need"], "expect": expected, "kind": q.get("kind")}
        if not expected:
            rows.append(row | {"out_of_scope": True, "first_match": first_match})
            continue
        known = [i for i in expected if i in library.documents]
        if not known:
            rows.append(row | {"skipped": True})
            continue
        rank = next((k for k, mid in enumerate(found, 1) if mid in known), None)
        rows.append(row | {"rank": rank, "first_match": first_match, "first_three": found[:3]})
    asked = [r for r in rows if "rank" in r]
    beyond = [r for r in rows if r.get("out_of_scope")]

    def share(rows_: list, test) -> float | None:
        return round(100 * sum(1 for r in rows_ if test(r)) / len(rows_), 1) if rows_ else None

    calibration = {}
    for label in ("strong", "partial", "weak"):
        with_label = [r for r in asked if r["first_match"] == label]
        calibration[label] = {
            "answer_count": len(with_label),
            "first_right_percent": share(with_label, lambda r: r["rank"] == 1),
        }
    summary = {
        "question_count": len(rows),
        "asked_count": len(asked),
        "skipped_count": sum(1 for r in rows if r.get("skipped")),
        "out_of_scope_count": len(beyond),
        "top1_percent": share(asked, lambda r: r["rank"] == 1),
        "top3_percent": share(asked, lambda r: r["rank"] is not None and r["rank"] <= 3),
        "top10_percent": share(asked, lambda r: r["rank"] is not None),
        "mean_reciprocal_rank_ratio": round(
            sum(1 / r["rank"] for r in asked if r["rank"]) / len(asked), 3
        )
        if asked
        else None,
        "out_of_scope_flagged_percent": share(beyond, lambda r: r["first_match"] in (None, "weak")),
        "first_answer_by_match": calibration,
    }
    return {"summary": summary, "questions": rows}


def _motion_cases(library: Library) -> list[tuple[str, str, np.ndarray]]:
    """(mechanism id, 'paths' or 'profiles', clean values) for each mechanism."""
    cases = []
    for mid in sorted(library.documents):
        signature = library.documents[mid]["motion_signature"]
        answer = library.simulate_mechanism(mid, {}, trajectory=True)
        trajectory = answer.get("trajectory") or {}
        for name in sorted(signature["paths"]):
            if sig.has_shape(signature["paths"][name]) and name in trajectory.get("traces", {}):
                cases.append((mid, "paths", np.asarray(trajectory["traces"][name], dtype=float)))
                break
        for name in sorted(signature["profiles"]):
            if sig.has_shape(signature["profiles"][name]) and name in trajectory.get("outputs", {}):
                frames = len(trajectory["inputs"]) - 1
                v = np.asarray(trajectory["outputs"][name], dtype=float)[: frames + 1]
                v = v[:frames] - np.linspace(0, v[frames] - v[0], frames, endpoint=False)
                cases.append((mid, "profiles", v))
                break
    return cases


def _retraced(pts: np.ndarray) -> bool:
    """True when the second half of a closed trace runs back over the first."""
    q = pts[:-1] if np.linalg.norm(pts[0] - pts[-1]) < 1e-9 else pts
    half = len(q) // 2
    size = float(np.ptp(q, axis=0).max())
    back = q[-1:-half:-1][: half - 1]
    return size > 0 and float(np.linalg.norm(q[1:half] - back, axis=1).max()) < 0.02 * size


def run_motion(library: Library) -> dict:
    rng = np.random.default_rng(_SEED)
    turn = np.array([[np.cos(0.7), -np.sin(0.7)], [np.sin(0.7), np.cos(0.7)]])

    def resample(pts: np.ndarray, n: int) -> np.ndarray:
        return sig.resample_closed(pts, n)

    path_tests = {
        "moved": lambda p: np.roll(3.1 * p @ turn.T + [40.0, -7.0], len(p) // 3, axis=0),
        "backwards": lambda p: p[::-1],
        "mirrored": lambda p: p * [-1.0, 1.0],
        "sketch": lambda p: _sketch_path(resample(p, 25), rng, float(np.ptp(p, axis=0).max())),
        "drawn_open": lambda p: p[: len(p) // 2 + 1],
    }
    profile_tests = {
        "shifted": lambda v: np.roll(v, len(v) // 3),
        "sketch": lambda v: _sketch_profile(v, rng),
    }
    tally: dict[str, dict[str, list[bool]]] = {"paths": {}, "profiles": {}}
    for mid, kind, clean in _motion_cases(library):
        own = library.documents[mid]["motion_signature"][kind]
        tests = path_tests if kind == "paths" else profile_tests
        for test, change in tests.items():
            if test == "drawn_open" and not _retraced(clean):
                continue
            query = change(clean)
            args = {"path": query.tolist()} if kind == "paths" else {"profile": query.tolist()}
            results = library.search_by_motion(**args, limit=3)["results"]
            hits = [_same_shape(library, kind, own, r) or r["id"] == mid for r in results]
            tally[kind].setdefault(test, []).append(bool(hits) and hits[0])
            tally[kind].setdefault(test + "_top3", []).append(any(hits))
    summary = {}
    for kind, tests in tally.items():
        for test, hits in tests.items():
            if test.endswith("_top3"):
                continue
            top3 = tests[test + "_top3"]
            summary[f"{kind}_{test}"] = {
                "case_count": len(hits),
                "top1_percent": round(100 * sum(hits) / len(hits), 1),
                "top3_percent": round(100 * sum(top3) / len(top3), 1),
            }
    return summary


def _same_shape(library: Library, kind: str, own: dict, result: dict) -> bool:
    other = library.documents[result["id"]]["motion_signature"][kind].get(result["matched"])
    if other is None:
        return False
    measure = sig.path_distance if kind == "paths" else sig.profile_distance
    return any(measure(d, other)[0] < SAME_SHAPE for d in own.values() if sig.has_shape(d))


def _sketch_path(pts: np.ndarray, rng: np.random.Generator, size: float) -> np.ndarray:
    pts = np.roll(pts, int(rng.integers(len(pts))), axis=0)
    if rng.random() < 0.5:
        pts = pts[::-1]
    return pts + rng.normal(0.0, 0.03 * size, pts.shape)


def _sketch_profile(v: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    n = len(v)
    w = np.interp(np.linspace(0, n, 24, endpoint=False), np.arange(n + 1), np.r_[v, v[0]])
    w = np.roll(w, int(rng.integers(24)))
    return w + rng.normal(0.0, 0.04 * float(np.ptp(v)), w.shape)


def run(library: Library, folder: Path, motion: bool = True) -> dict:
    """Every text set found in ``folder``, and the motion benchmark."""
    texts = {
        name: run_text(library, Path(folder) / file)
        for name, file in TEXT_SETS.items()
        if (Path(folder) / file).is_file()
    }
    report = library.envelope | {"text": texts}
    if motion:
        report["motion"] = run_motion(library)
    return report


_TEXT_LINES = (
    ("Questions asked", "asked_count", ""),
    ("Expected mechanism is the first answer", "top1_percent", " %"),
    ("In the first three", "top3_percent", " %"),
    ("In the first ten", "top10_percent", " %"),
    ("Mean reciprocal rank", "mean_reciprocal_rank_ratio", ""),
    ("Needs the library cannot answer, flagged weak", "out_of_scope_flagged_percent", " %"),
)


def write_report(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "benchmark-report.json").write_text(
        json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    texts = report["text"]
    lines = [
        "# Search benchmark",
        "",
        f"{report['disclaimer']} This report measures the search only.",
        "",
        f"Catalog: `{report['catalog_hash']}`",
        "",
        "## Text: needs in plain words",
        "",
        "The tuning set may be used to adjust the search; the held-out set never is.",
        "",
        "| | " + " | ".join(texts) + " |",
        "|---|" + "---|" * len(texts),
    ]
    for label, key, unit in _TEXT_LINES:
        values = [
            "none" if t["summary"][key] is None else f"{t['summary'][key]}{unit}"
            for t in texts.values()
        ]
        lines.append(f"| {label} | " + " | ".join(values) + " |")
    lines += [
        "",
        "How often the first answer is right, by the `match` it was given:",
        "",
        "| match | " + " | ".join(texts) + " |",
        "|---|" + "---|" * len(texts),
    ]
    for label in ("strong", "partial", "weak"):
        cells = []
        for t in texts.values():
            c = t["summary"]["first_answer_by_match"][label]
            cells.append(
                "none"
                if c["first_right_percent"] is None
                else f"{c['first_right_percent']} % of {c['answer_count']}"
            )
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    if "motion" in report:
        lines += [
            "",
            "## Motion: paths and output curves",
            "",
            "A mechanism's own path or output curve, changed as a person would give it, "
            f"is searched; the first answer counts when it has the same shape (distance below {SAME_SHAPE}).",
            "",
            "| Change | Cases | First answer | In the first three |",
            "|---|---|---|---|",
        ]
        for test, s in report["motion"].items():
            lines.append(
                f"| {test.replace('_', ' ')} | {s['case_count']} | {s['top1_percent']} % | {s['top3_percent']} % |"
            )
    for name, t in texts.items():
        misses = [r for r in t["questions"] if "rank" in r and (r["rank"] is None or r["rank"] > 3)]
        if name == "held_out" or not misses:
            continue  # held-out misses stay in the JSON report only: they are not for tuning
        lines += [
            "",
            f"## {name.replace('_', ' ').capitalize()} questions not answered in the first three",
            "",
            "| # | Need | Expected | First three answers |",
            "|---|---|---|---|",
        ]
        for r in misses:
            lines.append(
                f"| {r['n']} | {r['need']} | {', '.join(r['expect'])} | {', '.join(r['first_three']) or 'none'} |"
            )
    (folder / "benchmark-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
