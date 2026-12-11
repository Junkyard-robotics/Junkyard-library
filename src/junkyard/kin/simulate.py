"""One call from a mechanism's files to its motion: ``simulate``."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from junkyard.kin import analysis, spatial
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
    if record.solver == "spatial":
        return _simulate_spatial(record, description, params, frames)
    system = compile_system(record, description, params)
    solution = solve(system, frames)
    series = analysis.output_series(system, solution)
    traces = analysis.trace_series(system, solution)
    computed = analysis.compute(system, solution, series, traces)
    signature = analysis.motion_signature(system, series, traces, frames)
    return SimResult(system, solution, series, traces, computed, signature)


def _simulate_spatial(record, description, params, frames: int) -> SimResult:
    """The same steps in space. Traced paths are measured and compared in their own
    best plane; the paths in space are kept in ``extra`` for the drawing."""
    system = spatial.compile_spatial(record, description, params)
    solution = spatial.solve(system, frames)
    series = analysis.output_series(system, solution)
    paths = analysis.trace_series(system, solution)
    traces = {name: spatial.flatten_path(path) for name, path in paths.items()}
    computed = analysis.compute(system, solution, series, traces)
    for name, path in paths.items():
        span = path.max(axis=0) - path.min(axis=0)
        computed["traces"][name] |= {
            "width_mm": round(float(span[0]), 3),
            "depth_mm": round(float(span[1]), 3),
            "height_mm": round(float(span[2]), 3),
            "out_of_plane_mm": round(spatial.out_of_plane(path[: frames + 1]), 3),
        }
    signature = analysis.motion_signature(system, series, traces, frames)
    return SimResult(system, solution, series, traces, computed, signature, {"paths": paths})
