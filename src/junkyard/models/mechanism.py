"""``mechanism.yaml``: what a mechanism is and how to choose it (PRD 5.1).

The record holds only what a person writes. Everything measured from the
motion (stroke, ratio, dead points, signature…) is computed by the build and
never typed by hand.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import Field, model_validator

from junkyard.models.base import (
    UNIT_SUFFIXES,
    Expr,
    MechanismId,
    Record,
    SchemaVersion,
    Snake,
    Text,
    Unit,
    VocabId,
    unit_suffix_ok,
)


class Compliance(StrEnum):
    none = "none"
    lumped = "lumped"  # flexure joints between rigid parts
    distributed = "distributed"  # the whole body bends


class Solver(StrEnum):
    planar = "planar"
    ratio = "ratio"
    cam = "cam"
    event = "event"
    flexure = "flexure"
    beam = "beam"
    spatial = "spatial"


class ReviewStatus(StrEnum):
    unreviewed = "unreviewed"
    reviewed = "reviewed"
    rejected = "rejected"  # set by the human review; kept in the repository, left out of dist/


class Aliases(Record):
    """Other names for the same mechanism, per language."""

    en: list[Text] = Field(default_factory=list)
    fr: list[Text] = Field(default_factory=list)
    de: list[Text] = Field(default_factory=list)

    def all(self) -> list[str]:
        return [*self.en, *self.fr, *self.de]


class Param(Record):
    """A dimension or count the user can change, with the range the solver accepts."""

    name: Snake
    unit: Unit
    default: float
    range: tuple[float, float]
    description: Text

    @model_validator(mode="after")
    def _consistent(self) -> Param:
        if not unit_suffix_ok(self.name, self.unit):
            wanted = " or ".join(UNIT_SUFFIXES[self.unit])
            raise ValueError(
                f"param {self.name!r} has unit {self.unit}; its name must end in {wanted}"
            )
        lo, hi = self.range
        if not lo < hi:
            raise ValueError(f"param {self.name!r}: range must be [low, high] with low < high")
        if not lo <= self.default <= hi:
            raise ValueError(f"param {self.name!r}: default {self.default:g} is outside its range")
        if self.unit == Unit.count and any(v != int(v) for v in (self.default, lo, hi)):
            raise ValueError(f"param {self.name!r}: a count must be a whole number")
        return self


class Traits(Record):
    """Qualitative properties for choosing. ``null`` means unknown, never "no"."""

    backlash: bool | None = None
    backdrivable: bool | None = None
    self_locking: bool | None = None
    actuator_count: int | None = Field(default=None, ge=0)
    part_count: int | None = Field(default=None, ge=1)
    monolithic: bool | None = None


class Alternative(Record):
    """Another mechanism for the same job. Never a drop-in equivalent."""

    target: MechanismId
    prefer_when: Text
    trade_off: Text


class Check(Record):
    """A textbook formula the computed motion must reproduce (gate ``closed_form``)."""

    quantity: Text = Field(
        description="Dotted path into the computed block, e.g. 'outputs.slider_mm.stroke'."
    )
    formula: Expr = Field(description="Closed-form value as a formula of the parameters.")
    tolerance_percent: float = Field(default=0.5, gt=0, le=0.5)
    note: Text | None = None


class MechanismRecord(Record):
    id: MechanismId
    schema_version: SchemaVersion
    canonical_name: Text
    aliases: Aliases = Field(default_factory=Aliases)
    family: VocabId
    subfamily: VocabId | None = None
    functions: list[VocabId] = Field(min_length=1)
    input_motion: VocabId
    output_motion: VocabId
    dof: int = Field(ge=0, le=16)
    compliant: Compliance = Compliance.none
    solver: Solver
    summary: Text = Field(max_length=240)
    params: list[Param] = Field(default_factory=list)
    hero_params: list[Snake] = Field(default_factory=list, max_length=2)
    traits: Traits = Field(default_factory=Traits)
    alternatives: list[Alternative] = Field(default_factory=list)
    variant_of: MechanismId | None = None
    composed_of: list[MechanismId] = Field(default_factory=list)
    bio_analogues: list[Text] = Field(default_factory=list)
    scale_classes: list[VocabId] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    former_ids: list[MechanismId] = Field(
        default_factory=list,
        description="Earlier ids of this record. Ids never change; renames add an entry here.",
    )
    review_status: ReviewStatus = ReviewStatus.unreviewed
    updated_at: date

    @model_validator(mode="after")
    def _consistent(self) -> MechanismRecord:
        names = [p.name for p in self.params]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate params: {dupes}")
        for hero in self.hero_params:
            if hero not in names:
                raise ValueError(f"hero param {hero!r} is not a declared param")
        if self.id.split(".", 1)[0] != self.family:
            raise ValueError(f"id {self.id!r} must start with its family {self.family!r}")
        if any(a.target == self.id for a in self.alternatives):
            raise ValueError("a mechanism cannot be an alternative to itself")
        if self.variant_of == self.id:
            raise ValueError("a mechanism cannot be a variant of itself")
        if self.compliant == Compliance.none and self.solver in (Solver.flexure, Solver.beam):
            raise ValueError(f"solver {self.solver!r} needs compliant: lumped or distributed")
        return self

    def defaults(self) -> dict[str, float]:
        return {p.name: p.default for p in self.params}
