"""Junkyard: an open library of mechanisms with computed motion.

Every mechanism is a small set of text files (a record, a kinematic
description and a README). The kinematics core (``junkyard.kin``) solves the
description over its input range; the build pipeline turns the result into
motion data, animations and files that people and AI agents can query.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("junkyard-robotics")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.0.0+unknown"

#: Version of the Phase 1 record schemas (mechanism.yaml, description.yaml).
SCHEMA_VERSION = "1.0.0"

#: Carried by every page and every tool response (decision P8).
DISCLAIMER = "Computed kinematics. Not checked for strength, fit or manufacture."

#: Words that must never appear in generated output (decision P8, invariant J6).
BANNED_WORDS = ("tested", "proven", "validated", "verified")

__all__ = ["BANNED_WORDS", "DISCLAIMER", "SCHEMA_VERSION", "__version__"]
