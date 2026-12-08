"""Dormant M1 code: bricks, parts, ports and assembly export.

Phase 1 (the mechanism library) does not use anything in this package
(decision P1). It is kept, with its tests in ``tests/legacy/``, because later
phases turn mechanisms into printable parts and will build on it. Nothing in
``junkyard`` outside this package may import from it.
"""

#: Version of the M1 record schemas (bricks, parts, atlas records).
SCHEMA_VERSION = "0.2.0"
