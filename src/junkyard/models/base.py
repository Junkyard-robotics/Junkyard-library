"""Shared field types for the Phase 1 records.

Conventions (invariant J7): every quantity names its unit, either as a suffix
of the field name (``crank_mm``) or in a ``unit`` field next to the value.
Unknown is ``null``, never ``0``, ``false`` or an empty string.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic.json_schema import WithJsonSchema

from junkyard import SCHEMA_VERSION


class Record(BaseModel):
    """Base for every model: unknown keys are errors, so typos never pass silently."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True, use_enum_values=True)


def _non_empty(value: str) -> str:
    if not value.strip():
        raise ValueError("empty string is not allowed; use null for unknown values")
    return value


Text = Annotated[str, AfterValidator(_non_empty)]


def pattern_type(pattern: str, what: str, example: str):
    regex = re.compile(pattern)

    def check(value: str) -> str:
        if not regex.fullmatch(value):
            raise ValueError(f"{what} must look like {example!r}, got {value!r}")
        return value

    return Annotated[
        str, AfterValidator(check), WithJsonSchema({"type": "string", "pattern": pattern})
    ]


SNAKE_RE = r"^[a-z][a-z0-9_]*$"
MECHANISM_ID_RE = r"^[a-z][a-z0-9_]*\.[a-z0-9][a-z0-9_]*$"
POINT_NAME_RE = r"^[A-Za-z][A-Za-z0-9_]*$"

Snake = pattern_type(SNAKE_RE, "name", "snake_case_name")
VocabId = pattern_type(SNAKE_RE, "vocabulary id", "snake_case_id")
MechanismId = pattern_type(
    MECHANISM_ID_RE, "mechanism id", "<family>.<slug>, e.g. linkage.four_bar_crank_rocker"
)
PointName = pattern_type(POINT_NAME_RE, "point name", "A")


def _check_schema_version(value: str) -> str:
    if value != SCHEMA_VERSION:
        raise ValueError(
            f"schema_version {value!r} is not supported; this library reads {SCHEMA_VERSION}"
        )
    return value


SchemaVersion = Annotated[
    str,
    AfterValidator(_check_schema_version),
    WithJsonSchema({"type": "string", "enum": [SCHEMA_VERSION]}),
]


class Unit(StrEnum):
    """Units a parameter or an output can carry."""

    mm = "mm"
    deg = "deg"
    count = "count"
    ratio = "ratio"
    percent = "percent"
    mpa = "mpa"


#: Name suffixes each unit accepts (invariant J7). A count may name what it counts.
UNIT_SUFFIXES: dict[str, tuple[str, ...]] = {
    "mm": ("_mm",),
    "deg": ("_deg",),
    "count": ("_count", "_teeth", "_slots", "_starts", "_lobes", "_legs", "_stages"),
    "ratio": ("_ratio",),
    "percent": ("_percent",),
    "mpa": ("_mpa",),
}


def unit_suffix_ok(name: str, unit: str) -> bool:
    return name.endswith(UNIT_SUFFIXES[unit])


#: A number or a formula of parameters, e.g. ``12`` or ``"crank_mm / 2"``.
Expr = float | int | str
#: A named point, or a ``[x, y]`` pair of expressions, or a formula giving a point.
#: Spatial descriptions write ``[x, y, z]``.
PointExpr = str | tuple[Expr, Expr] | tuple[Expr, Expr, Expr]
