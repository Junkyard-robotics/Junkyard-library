"""Pydantic v2 models for every Junkyard record (D3). JSON Schemas in ``schemas/``
are generated from these with ``python -m junkyard.legacy.models.export``."""

from junkyard.legacy.models.assembly import DISCLAIMER, Assembly, Sidecar
from junkyard.legacy.models.brick import (
    IMPORT_LICENSE_ALLOWLIST,
    README_SECTIONS,
    BrickManifest,
    Param,
    ParamType,
    Port,
)
from junkyard.legacy.models.common import FAMILIES, Frame, Source, Unit
from junkyard.legacy.models.mechanism import MechanismRecord, RealizationKind
from junkyard.legacy.models.part import PartRecord, SpecValue, Verification
from junkyard.legacy.models.vocab import (
    ActuatorClassesFile,
    CategoriesFile,
    FunctionsFile,
    MaterialsFile,
    PortsFile,
    PortTypeDef,
)

__all__ = [
    "DISCLAIMER",
    "FAMILIES",
    "IMPORT_LICENSE_ALLOWLIST",
    "README_SECTIONS",
    "ActuatorClassesFile",
    "Assembly",
    "BrickManifest",
    "CategoriesFile",
    "Frame",
    "FunctionsFile",
    "MaterialsFile",
    "MechanismRecord",
    "Param",
    "ParamType",
    "PartRecord",
    "Port",
    "PortTypeDef",
    "PortsFile",
    "RealizationKind",
    "Sidecar",
    "Source",
    "SpecValue",
    "Unit",
    "Verification",
]
