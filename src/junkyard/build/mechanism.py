"""Build one mechanism: solve every variant, run every gate, render."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from junkyard import leakcheck
from junkyard.catalog import Entry, check_readme
from junkyard.kin import CompileError, SolveError, gates
from junkyard.kin.gates import GATES, GateResult
from junkyard.kin.simulate import SimResult, simulate
from junkyard.shapes import spatial as spatial_display
from junkyard.shapes.display import build_display, motion_document

HERO_STEPS = 5


@dataclass
class Variant:
    name: str
    params: dict[str, float]
    published: bool  # hero and default variants get a motion file; edge variants only pass gates
    gates: list[GateResult] = field(default_factory=list)
    motion: dict | None = None
    result: SimResult | None = None

    @property
    def passed(self) -> bool:
        return all(g.passed for g in self.gates)


@dataclass
class MechanismBuild:
    entry: Entry
    variants: list[Variant]
    text_gate: GateResult

    @property
    def id(self) -> str:
        return self.entry.id

    @property
    def default(self) -> Variant:
        return self.variants[0]

    @property
    def ready(self) -> bool:
        return self.text_gate.passed and all(v.passed for v in self.variants)

    def failures(self) -> list[dict]:
        out = [
            {"variant": v.name, "params": v.params, "gate": g.gate, "detail": g.detail}
            for v in self.variants
            for g in v.gates
            if not g.passed
        ]
        if not self.text_gate.passed:
            out.append(
                {"variant": None, "params": None, "gate": "text", "detail": self.text_gate.detail}
            )
        return out

    def gate_summary(self) -> list[dict]:
        """One line per gate: passed on every variant, with the default variant's detail."""
        out = []
        for name in GATES:
            if name == "text":
                out.append(self.text_gate.to_dict() | {"variants_checked": 1})
                continue
            results = [g for v in self.variants for g in v.gates if g.gate == name]
            first = next((g for g in self.default.gates if g.gate == name), None)
            failed = next((g for g in results if not g.passed), None)
            out.append(
                {
                    "gate": name,
                    "passed": bool(results) and failed is None,
                    "detail": (failed or first).detail if (failed or first) else "not run",
                    "variants_checked": len(results),
                }
            )
        return out


def variant_plan(entry: Entry) -> list[tuple[str, dict[str, float], bool]]:
    """(name, parameter overrides, published) for every variant to solve.

    Defaults; five values across the range of each hero parameter; and the two
    range edges of every other parameter, one at a time (PRD 7).
    """
    record = entry.record
    plan: list[tuple[str, dict[str, float], bool]] = [("default", {}, True)]
    seen = {()}
    for p in record.params:
        lo, hi = p.range
        if p.name in record.hero_params:
            values = np.linspace(lo, hi, HERO_STEPS)
            if p.unit == "count":
                values = sorted({float(round(v)) for v in values})
            for n, value in enumerate(values):
                value = float(round(float(value), 6))
                key = ((p.name, value),)
                if value == p.default or key in seen:
                    continue
                seen.add(key)
                plan.append((f"{p.name}-{n}", {p.name: value}, True))
        else:
            for tag, value in (("min", lo), ("max", hi)):
                if value != p.default:
                    plan.append((f"{p.name}-{tag}", {p.name: float(value)}, False))
    return plan


def _fail_all(detail: str, gate: str) -> list[GateResult]:
    return [GateResult(gate, False, detail)]


def build_variant(entry: Entry, name: str, overrides: dict[str, float], published: bool) -> Variant:
    params = entry.record.defaults() | overrides
    variant = Variant(name, params, published)
    try:
        result = simulate(entry.record, entry.description, overrides)
    except CompileError as exc:
        variant.gates = _fail_all(f"cannot be assembled: {exc}", "closure")
        return variant
    except SolveError as exc:
        gate = {"branch_jump": "continuity", "reference_pose": "closure", "event": "closure"}.get(
            exc.code, "cycle"
        )
        variant.gates = _fail_all(exc.message, gate)
        return variant
    variant.result = result
    variant.gates = gates.kinematic_gates(result)
    try:
        if getattr(result.system, "spatial", False):
            document, boxes = spatial_display.build(result, name)
        else:
            display = build_display(result.system)
            document, boxes = motion_document(result, display, name)
    except CompileError as exc:
        variant.gates.append(GateResult("frame", False, f"cannot be drawn: {exc}"))
        return variant
    variant.gates.append(gates.frame(result, boxes["reference"], boxes["swept"], boxes["plate"]))
    variant.motion = document
    return variant


def text_gate(entry: Entry) -> GateResult:
    problems: list[str] = []
    readme_path = entry.path / "README.md"
    text = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    problems += check_readme(text)
    for path in entry.files():
        if not path.exists():
            continue
        content = path.read_text(encoding="utf-8")
        problems += [str(leak) for leak in leakcheck.check_text(path.name, content)]
        if path.name != "README.md":
            from junkyard.catalog import banned_words

            problems += [f"{path.name}: {p}" for p in banned_words(content)]
    if problems:
        return GateResult("text", False, "; ".join(problems))
    words = sum(len(v.split()) for v in entry.readme.values())
    return GateResult(
        "text", True, f"all sections present, {words} words, no banned words, no source information"
    )


def build_mechanism(entry: Entry) -> MechanismBuild:
    variants = [
        build_variant(entry, name, overrides, published)
        for name, overrides, published in variant_plan(entry)
    ]
    return MechanismBuild(entry, variants, text_gate(entry))


def content_hash(entry: Entry, engine: str) -> str:
    digest = hashlib.sha256(engine.encode())
    for path in entry.files():
        digest.update(path.name.encode())
        digest.update(path.read_bytes() if path.exists() else b"")
    return digest.hexdigest()


def engine_fingerprint(package_root: Path) -> str:
    """Hash of the code that can change a build result."""
    digest = hashlib.sha256()
    for folder in ("kin", "shapes", "render", "build", "models"):
        for path in sorted((package_root / folder).rglob("*.py")):
            digest.update(path.relative_to(package_root).as_posix().encode())
            digest.update(path.read_bytes())
    for name in ("expr.py", "catalog.py", "leakcheck.py", "__init__.py"):
        digest.update((package_root / name).read_bytes())
    return digest.hexdigest()


def dumps(data) -> str:
    """Canonical JSON: sorted keys, no spaces, so equal data gives equal bytes (invariant J5)."""
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
