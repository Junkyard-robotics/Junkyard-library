"""Load the controlled vocabularies in ``vocab/``."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from junkyard.issues import Issues, RegistryError
from junkyard.models.vocab import (
    FamiliesFile,
    Family,
    FunctionsFile,
    FunctionTerm,
    Motion,
    MotionsFile,
    ScaleClass,
    Trait,
    TraitsFile,
)
from junkyard.yamlio import load_yaml

FILES = {
    "functions.yaml": FunctionsFile,
    "families.yaml": FamiliesFile,
    "motions.yaml": MotionsFile,
    "traits.yaml": TraitsFile,
}


def normalize_phrase(text: str) -> str:
    """Lowercase, treat ``_`` and ``-`` as spaces, collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"[_\-]", " ", text.lower())).strip()


@dataclass
class Vocab:
    functions: dict[str, FunctionTerm]
    families: dict[str, Family]
    motions: dict[str, Motion]
    traits: dict[str, Trait]
    scale_classes: dict[str, ScaleClass]
    phrases: dict[str, str] = field(default_factory=dict)  # normalised alias -> function id

    def function_for(self, text: str) -> str | None:
        if text in self.functions:
            return text
        return self.phrases.get(normalize_phrase(text))

    def function_ancestors(self, function_id: str) -> list[str]:
        """The function and its parents, nearest first."""
        out, seen = [], set()
        current: str | None = function_id
        while current and current in self.functions and current not in seen:
            out.append(current)
            seen.add(current)
            current = self.functions[current].parent
        return out


def load_vocab(directory: Path, issues: Issues | None = None) -> Vocab:
    own = issues is None
    issues = issues if issues is not None else Issues()
    loaded = {}
    for name, model in FILES.items():
        path = directory / name
        try:
            loaded[name] = model.model_validate(load_yaml(path))
        except FileNotFoundError:
            issues.add(f"vocab/{name}", "", "file is missing")
        except ValidationError as exc:
            issues.add_validation_error(f"vocab/{name}", exc)
        except Exception as exc:
            issues.add(f"vocab/{name}", "", str(exc))
    if issues and own:
        raise RegistryError(issues.items)
    if len(loaded) != len(FILES):
        return Vocab({}, {}, {}, {}, {})
    functions = {f.id: f for f in loaded["functions.yaml"].functions}
    phrases: dict[str, str] = {}
    for f in functions.values():
        for phrase in (f.label, *f.aliases):
            key = normalize_phrase(phrase)
            if key in phrases and phrases[key] != f.id:
                issues.add(
                    "vocab/functions.yaml",
                    f.id,
                    f"alias {phrase!r} already belongs to {phrases[key]!r}",
                )
            phrases[key] = f.id
        if f.parent and f.parent not in functions:
            issues.add("vocab/functions.yaml", f.id, f"parent {f.parent!r} is not a known function")
    traits_file = loaded["traits.yaml"]
    vocab = Vocab(
        functions,
        {f.id: f for f in loaded["families.yaml"].families},
        {m.id: m for m in loaded["motions.yaml"].motions},
        {t.id: t for t in traits_file.traits},
        {s.id: s for s in traits_file.scale_classes},
        phrases,
    )
    if issues and own:
        raise RegistryError(issues.items)
    return vocab
