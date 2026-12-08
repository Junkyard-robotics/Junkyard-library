"""``junkyard.build``: the pipeline from text files to everything published (PRD 7).

load and validate → solve every variant → gates → computed numbers and
signature → render → emit ``dist/``.
"""

from junkyard.build.pipeline import build

__all__ = ["build"]
