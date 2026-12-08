"""One call from a mechanism's files to its motion: ``simulate``."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from junkyard.kin import analysis
from junkyard.kin.planar import Solution, solve
from junkyard.kin.system import FRAMES, System, compile_system
from junkyard.models.description import Description
from junkyard.models.mechanism import MechanismRecord


@dataclass
class SimResult:
    """Everything known about one mechanism at one set of parameter values."""

    system: System
    solution: Solution
    series: dict[str, np.ndarray]  # outputs, frames + 1 values each
    traces: dict[str, np.ndarray]  # traced paths, (frames + 1, 2) each
    computed: dict
    signature: dict
    extra: dict = field(default_factory=dict)

    @property
    def frames(self) -> int:
        return self.solution.frames

    @property
    def params(self) -> dict[str, float]:
        return self.system.params


def simulate(
    record: MechanismRecord,
    description: Description,
    params: dict[str, float] | None = None,
    frames: int = FRAMES,
) -> SimResult:
    """Compile, solve and measure. Raises ``CompileError`` or ``SolveError``."""
    system = compile_system(record, description, params)
    solution = solve(system, frames)
    series = analysis.output_series(system, solution)
    traces = analysis.trace_series(system, solution)
    computed = analysis.compute(system, solution, series, traces)
    signature = analysis.motion_signature(system, series, traces, frames)
    return SimResult(system, solution, series, traces, computed, signature)
