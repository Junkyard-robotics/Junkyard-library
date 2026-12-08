"""Write the JSON Schemas of the record files into ``schemas/``.

Schemas are generated from the models and never edited by hand. Output is
deterministic (sorted keys, fixed indent) so CI can tell when it is stale.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from junkyard import SCHEMA_VERSION
from junkyard.models.description import Description
from junkyard.models.mechanism import MechanismRecord
from junkyard.models.vocab import FamiliesFile, FunctionsFile, MotionsFile, TraitsFile
from junkyard.project import REPO_URL

#: File name -> (model, title)
SCHEMAS: dict[str, tuple[type[BaseModel], str]] = {
    "mechanism.schema.json": (MechanismRecord, "Junkyard mechanism record (mechanism.yaml)"),
    "description.schema.json": (Description, "Junkyard kinematic description (description.yaml)"),
    "vocab.functions.schema.json": (FunctionsFile, "Junkyard function vocabulary"),
    "vocab.families.schema.json": (FamiliesFile, "Junkyard family vocabulary"),
    "vocab.motions.schema.json": (MotionsFile, "Junkyard motion vocabulary"),
    "vocab.traits.schema.json": (TraitsFile, "Junkyard trait vocabulary"),
}


def render(name: str) -> str:
    model, title = SCHEMAS[name]
    schema = model.model_json_schema()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{REPO_URL}/blob/main/schemas/{name}",
        "title": title,
        "version": SCHEMA_VERSION,
        **{k: v for k, v in schema.items() if k != "title"},
    }
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_schemas(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name in SCHEMAS:
        path = directory / name
        path.write_text(render(name), encoding="utf-8")
        written.append(path)
    return written


def stale_schemas(directory: Path) -> list[str]:
    """Names of schema files that are missing or differ from the models."""
    stale = []
    for name in SCHEMAS:
        path = directory / name
        if not path.exists() or path.read_text(encoding="utf-8") != render(name):
            stale.append(name)
    return stale
