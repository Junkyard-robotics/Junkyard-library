"""Load the mechanism records in ``mechanisms/`` and check them against each other.

Loading reports every problem at once, each as ``<file>: <location>: <message>``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from junkyard import BANNED_WORDS
from junkyard.issues import Issues, RegistryError
from junkyard.models.description import Description
from junkyard.models.mechanism import MechanismRecord
from junkyard.project import MECHANISMS_DIR, REPO_ROOT, VOCAB_DIR
from junkyard.vocab import Vocab, load_vocab
from junkyard.yamlio import load_yaml

#: README sections, in order (PRD 5.3).
README_SECTIONS = (
    "What it does",
    "How it works",
    "Typical uses",
    "Choosing parameters",
    "Strengths",
    "Watch out for",
    "Alternatives",
)
README_WORDS = (150, 300)

_BANNED = re.compile(r"\b(" + "|".join(BANNED_WORDS) + r")\b", re.IGNORECASE)


@dataclass
class Entry:
    """One mechanism: its record, its kinematic description and its text."""

    record: MechanismRecord
    description: Description
    readme: dict[str, str]
    path: Path  # the mechanism's directory

    @property
    def id(self) -> str:
        return self.record.id

    def files(self) -> list[Path]:
        return [self.path / n for n in ("mechanism.yaml", "description.yaml", "README.md")]


@dataclass
class Catalog:
    vocab: Vocab
    entries: dict[str, Entry]
    root: Path

    def __getitem__(self, mechanism_id: str) -> Entry:
        return self.entries[mechanism_id]

    def resolve_id(self, mechanism_id: str) -> str | None:
        """Current id for an id or a former id (invariant J8)."""
        if mechanism_id in self.entries:
            return mechanism_id
        for entry in self.entries.values():
            if mechanism_id in entry.record.former_ids:
                return entry.id
        return None


def parse_readme(text: str) -> dict[str, str]:
    """Split a README into its ``## `` sections."""
    sections: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = ""
        elif current is not None:
            sections[current] += line + "\n"
    return {k: v.strip() for k, v in sections.items()}


def check_readme(text: str) -> list[str]:
    """Problems with a mechanism README (gate ``text``)."""
    problems = []
    sections = parse_readme(text)
    names = list(sections)
    if names != list(README_SECTIONS):
        missing = [s for s in README_SECTIONS if s not in sections]
        extra = [s for s in names if s not in README_SECTIONS]
        if missing:
            problems.append(f"missing sections: {', '.join(missing)}")
        if extra:
            problems.append(f"unknown sections: {', '.join(extra)}")
        if not missing and not extra:
            problems.append(f"sections must be in this order: {', '.join(README_SECTIONS)}")
    for name, body in sections.items():
        if name in README_SECTIONS and not body:
            problems.append(f"section '{name}' is empty")
    words = sum(len(body.split()) for body in sections.values())
    lo, hi = README_WORDS
    if not lo <= words <= hi:
        problems.append(f"the sections hold {words} words; the target is {lo} to {hi}")
    problems += banned_words(text)
    return problems


def banned_words(text: str) -> list[str]:
    found = sorted({m.group(1).lower() for m in _BANNED.finditer(text)})
    return [f"banned word '{w}' (say 'computed' instead; decision P8)" for w in found]


def load_entry(directory: Path, issues: Issues, root: Path) -> Entry | None:
    rel = directory.relative_to(root).as_posix()
    record = description = None
    try:
        record = MechanismRecord.model_validate(load_yaml(directory / "mechanism.yaml"))
    except FileNotFoundError:
        issues.add(f"{rel}/mechanism.yaml", "", "file is missing")
    except ValidationError as exc:
        issues.add_validation_error(f"{rel}/mechanism.yaml", exc)
    except Exception as exc:
        issues.add(f"{rel}/mechanism.yaml", "", str(exc))
    try:
        description = Description.model_validate(load_yaml(directory / "description.yaml"))
    except FileNotFoundError:
        issues.add(f"{rel}/description.yaml", "", "file is missing")
    except ValidationError as exc:
        issues.add_validation_error(f"{rel}/description.yaml", exc)
    except Exception as exc:
        issues.add(f"{rel}/description.yaml", "", str(exc))
    readme_path = directory / "README.md"
    readme = parse_readme(readme_path.read_text(encoding="utf-8")) if readme_path.exists() else {}
    if not readme_path.exists():
        issues.add(f"{rel}/README.md", "", "file is missing")
    if record is None or description is None:
        return None
    family, _, slug = record.id.partition(".")
    if directory.name != slug or directory.parent.name != family:
        issues.add(
            f"{rel}/mechanism.yaml",
            "id",
            f"id {record.id!r} must live in mechanisms/{family}/{slug}/",
        )
    return Entry(record, description, readme, directory)


def load_catalog(root: Path | str = REPO_ROOT, only: list[str] | None = None) -> Catalog:
    """Load and cross-check every mechanism. Raises ``RegistryError`` listing all issues."""
    root = Path(root)
    issues = Issues()
    vocab = load_vocab(root / VOCAB_DIR, issues)
    entries: dict[str, Entry] = {}
    base = root / MECHANISMS_DIR
    for directory in (
        sorted(p.parent for p in base.glob("*/*/mechanism.yaml")) if base.exists() else []
    ):
        entry = load_entry(directory, issues, root)
        if entry is None:
            continue
        if entry.id in entries:
            issues.add(directory.relative_to(root).as_posix(), "id", f"duplicate id {entry.id!r}")
        entries[entry.id] = entry
    former: dict[str, str] = {}
    # References to a former id stay valid after a rename (invariant J8): they
    # are pointed at the current id as the records load.
    renamed = {old: e.id for e in entries.values() for old in e.record.former_ids}
    for entry in entries.values():
        rel = f"{entry.path.relative_to(root).as_posix()}/mechanism.yaml"
        r = entry.record
        if r.family not in vocab.families:
            issues.add(rel, "family", f"{r.family!r} is not in vocab/families.yaml")
        elif r.subfamily and r.subfamily not in {
            s.id for s in vocab.families[r.family].subfamilies
        }:
            issues.add(
                rel,
                "subfamily",
                f"{r.subfamily!r} is not a subfamily of {r.family!r} in vocab/families.yaml",
            )
        for n, fn in enumerate(r.functions):
            if fn not in vocab.functions:
                issues.add(rel, f"functions[{n}]", f"{fn!r} is not in vocab/functions.yaml")
        for key in ("input_motion", "output_motion"):
            if getattr(r, key) not in vocab.motions:
                issues.add(rel, key, f"{getattr(r, key)!r} is not in vocab/motions.yaml")
        for n, sc in enumerate(r.scale_classes):
            if sc not in vocab.scale_classes:
                issues.add(rel, f"scale_classes[{n}]", f"{sc!r} is not in vocab/traits.yaml")
        for alternative in r.alternatives:
            alternative.target = renamed.get(alternative.target, alternative.target)
        r.composed_of = [renamed.get(t, t) for t in r.composed_of]
        r.variant_of = renamed.get(r.variant_of, r.variant_of)
        targets = (
            [a.target for a in r.alternatives]
            + r.composed_of
            + ([r.variant_of] if r.variant_of else [])
        )
        for target in targets:
            if target not in entries:
                issues.add(
                    rel, "", f"refers to {target!r}, which is not a mechanism in this library"
                )
        for old in r.former_ids:
            if old in entries or old in former:
                issues.add(
                    rel, "former_ids", f"{old!r} is already used by {former.get(old, old)!r}"
                )
            former[old] = r.id
        if len(r.params) != len(set(r.defaults())):
            issues.add(rel, "params", "duplicate parameter names")
    if only:
        # An author building one mechanism is not stopped by someone else's
        # half-written folder: only problems in the requested records count.
        mine = tuple(f"{MECHANISMS_DIR}/{i.replace('.', '/', 1)}/" for i in only)
        issues.items = [i for i in issues.items if i.path.startswith((*mine, f"{VOCAB_DIR}/"))]
    if issues:
        raise RegistryError(issues.items)
    if only:
        unknown = [i for i in only if i not in entries]
        if unknown:
            raise KeyError(f"unknown mechanism id(s): {', '.join(unknown)}")
    return Catalog(vocab, entries, root)
