"""Stepping mechanisms as functions of the input (solver ``event``).

Geneva drives and ratchets move in distinct phases: engaged, locked, slipping.
Within each phase the output is a known function of the input. This module
writes that function out, with its derivative, so the planar solver can treat
it like any other coupling.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

TWO_PI = 2 * math.pi


class EventError(ValueError):
    pass


@dataclass(frozen=True)
class Geneva:
    """External Geneva drive: a crank pin enters a radial slot, turns the wheel
    one step, leaves, and a locking disc holds the wheel until the next turn.

    Geometry: ``n`` slots, crank radius ``a``, centre distance ``c``. The pin
    enters and leaves along the slot only if ``c = a / sin(pi / n)``.
    """

    slots: int
    crank_radius: float
    centre_distance: float

    def __post_init__(self) -> None:
        if self.slots < 3:
            raise EventError("a Geneva wheel needs at least 3 slots")
        wanted = self.crank_radius / math.sin(math.pi / self.slots)
        if abs(self.centre_distance - wanted) > 1e-6 * wanted:
            raise EventError(
                f"Geneva geometry: centre distance must be crank radius / sin(180/slots) = {wanted:.4f} mm, "
                f"got {self.centre_distance:.4f} mm"
            )

    @property
    def step(self) -> float:
        return TWO_PI / self.slots

    @property
    def engagement_half_angle(self) -> float:
        """Crank angle either side of the centre line during which the pin is in a slot."""
        return math.pi / 2 - math.pi / self.slots

    @property
    def wheel_radius(self) -> float:
        return self.centre_distance * math.cos(math.pi / self.slots)

    def wheel_angle(self, alpha: float) -> tuple[float, float]:
        """Wheel angle and its derivative for crank angle ``alpha``.

        ``alpha`` is measured from the line of centres (pin deepest in the slot
        at 0) and may be any real number; the wheel angle keeps counting steps.
        The wheel turns opposite to the crank.
        """
        turns = math.floor((alpha + math.pi) / TWO_PI)
        local = alpha - turns * TWO_PI
        a, c = self.crank_radius, self.centre_distance
        half = math.pi / self.slots
        if abs(local) <= self.engagement_half_angle:
            beta = math.atan2(a * math.sin(local), c - a * math.cos(local))
            dbeta = a * (c * math.cos(local) - a) / (a * a + c * c - 2 * a * c * math.cos(local))
            return -beta - turns * self.step, -dbeta
        return (-half if local > 0 else half) - turns * self.step, 0.0

    def coupling(self, alpha0: float) -> Callable[[float], tuple[float, float]]:
        """Wheel rotation since the reference pose, as a function of crank rotation."""
        base = self.wheel_angle(alpha0)[0]

        def fn(theta: float) -> tuple[float, float]:
            w, dw = self.wheel_angle(alpha0 + theta)
            return w - base, dw

        return fn


class RatchetCoupling:
    """Wheel angle as a function of the driving arm's angle, with memory.

    The driving pawl sits on a rocking arm. Swinging forward it pushes a tooth
    and the wheel turns with the arm. Swinging back the wheel is held by a
    second pawl, and each time the arm has retreated by one tooth pitch the
    driving pawl drops behind the next tooth. State: ``catch`` is the arm-minus-
    wheel angle at which the pawl is hard against a tooth; ``wheel`` is the
    wheel angle reached so far. Angles are measured along the free direction.
    """

    def __init__(self, teeth: int, direction: int = 1) -> None:
        if teeth < 3:
            raise EventError("a ratchet wheel needs at least 3 teeth")
        self.pitch = TWO_PI / teeth
        self.direction = 1 if direction >= 0 else -1
        self.catch = 0.0  # engaged in the reference pose
        self.wheel = 0.0

    def _resolve(self, arm: float) -> tuple[float, float, float]:
        """(wheel angle, derivative, catch) if the arm were at ``arm``."""
        catch = self.catch
        rel = arm - self.wheel
        while rel <= catch - self.pitch + 1e-12:
            catch -= self.pitch
        if rel > catch:
            return arm - catch, 1.0, catch
        return self.wheel, 0.0, catch

    def __call__(self, arm_angle: float) -> tuple[float, float]:
        wheel, slope, _ = self._resolve(self.direction * arm_angle)
        return self.direction * wheel, slope

    def commit(self, arm_angle: float) -> None:
        """Accept a solved step: the wheel and the pawl stay where they got to."""
        self.wheel, _, self.catch = self._resolve(self.direction * arm_angle)

    def snapshot(self) -> tuple[float, float]:
        return self.catch, self.wheel

    def restore(self, state: tuple[float, float]) -> None:
        self.catch, self.wheel = state


def pawl_lift(teeth: int, lift: float, direction: int = 1, drop_fraction: float = 0.1):
    """Pawl swing as a function of how far the wheel has turned past the pawl.

    The pawl tip climbs the sloping back of a tooth, then drops into the next
    gap. The drop is spread over the last ``drop_fraction`` of the pitch so the
    motion stays continuous.
    """
    pitch = TWO_PI / teeth
    sign = 1 if direction >= 0 else -1
    climb = pitch * (1 - drop_fraction)
    eps = pitch * 1e-6

    def fn(wheel_past_pawl: float) -> tuple[float, float]:
        x = (sign * wheel_past_pawl + eps) % pitch - eps
        if x <= 0:
            return 0.0, 0.0
        if x <= climb:
            return lift * x / climb, sign * lift / climb
        return lift * (pitch - x) / (pitch - climb), -sign * lift / (pitch - climb)

    return fn
