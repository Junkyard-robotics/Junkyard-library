"""``junkyard.kin``: the kinematics core.

Kept free of any import from the rest of ``junkyard`` except the record models
and the expression evaluator, so that it can move to its own repository later
(decision P10).

Solvers
-------
planar   constraint equations for any planar assembly of joints (``planar.py``)
ratio    exact speed ratios of gear, belt, rack and screw trains (``ratio.py``)
cam      motion laws and cam profile synthesis (``cam.py``)
event    Geneva drives and ratchets as functions of the input (``event.py``)
flexure  flexure hinges as pivots with a spring and a strain limit (``flexure.py``)

``simulate`` is the one call most users need.
"""

from junkyard.kin.planar import Solution, SolveError, solve
from junkyard.kin.system import FRAMES, CompileError, System, compile_system

__all__ = ["FRAMES", "CompileError", "Solution", "SolveError", "System", "compile_system", "solve"]
