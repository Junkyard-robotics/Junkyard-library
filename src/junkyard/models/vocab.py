"""Controlled vocabularies of Phase 1: functions, families, motions, traits."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from junkyard.models.base import Record, Text, VocabId


class FunctionTerm(Record):
    """A physical job a mechanism does, with the phrases people and agents use for it."""

    id: VocabId
    label: Text
    definition: Text
    aliases: list[Text] = Field(min_length=1)
    parent: VocabId | None = None


class FunctionsFile(Record):
    schema_version: str
    updated_at: date
    functions: list[FunctionTerm]


class Subfamily(Record):
    id: VocabId
    label: Text


class Family(Record):
    """How a mechanism is built. The first part of every mechanism id."""

    id: VocabId
    label: Text
    description: Text
    target_count: int | None = Field(default=None, description="Planned number of mechanisms.")
    subfamilies: list[Subfamily] = Field(default_factory=list)


class FamiliesFile(Record):
    schema_version: str
    updated_at: date
    families: list[Family]


class Motion(Record):
    """A kind of input or output motion."""

    id: VocabId
    label: Text
    definition: Text
    aliases: list[Text] = Field(default_factory=list)


class MotionsFile(Record):
    schema_version: str
    updated_at: date
    motions: list[Motion]


class Trait(Record):
    """A qualitative property that helps choose between mechanisms."""

    id: VocabId
    label: Text
    kind: str = Field(pattern=r"^(flag|count)$")
    definition: Text


class ScaleClass(Record):
    id: VocabId
    label: Text
    definition: Text


class TraitsFile(Record):
    schema_version: str
    updated_at: date
    traits: list[Trait]
    scale_classes: list[ScaleClass]
