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


class OneWayCoupling:
    """Follower driven one way only, with memory (the "play" of hysteresis).

    Pushing forward, the driver carries the follower; drawing back, the
    follower stays. With a ``pitch`` the catch can only sit on a tooth: each
    time the driver has drawn back by one pitch, its pawl drops behind the
    next tooth (a ratchet). Without one, the catch follows the driver back at
    once (a roller or sprag clutch). State: ``catch`` is the driver-minus-
    follower value at which the drive is engaged; ``wheel`` is the follower
    value reached so far. Values are measured along the free direction.
    """

    def __init__(self, pitch: float = 0.0, direction: int = 1) -> None:
        if pitch < 0:
            raise EventError("the pitch of a one-way coupling cannot be negative")
        self.pitch = pitch
        self.direction = 1 if direction >= 0 else -1
        self.reset()

    @classmethod
    def ratchet(cls, teeth: int, direction: int = 1) -> OneWayCoupling:
        if teeth < 3:
            raise EventError("a ratchet wheel needs at least 3 teeth")
        return cls(TWO_PI / teeth, direction)

    def reset(self) -> None:
        self.catch = 0.0  # engaged in the reference pose
        self.wheel = 0.0

    def _resolve(self, arm: float, catch: float, wheel: float) -> tuple[float, float, float]:
        """(follower, derivative, catch) if the driver were at ``arm``."""
        rel = arm - wheel
        if self.pitch > 0:
            while rel <= catch - self.pitch + 1e-12:
                catch -= self.pitch
        else:
            catch = min(catch, rel)
        if rel > catch:
            return arm - catch, 1.0, catch
        return wheel, 0.0, catch

    def __call__(self, arm_angle: float) -> tuple[float, float]:
        wheel, slope, _ = self._resolve(self.direction * arm_angle, self.catch, self.wheel)
        return self.direction * wheel, slope

    def fresh(self, arm: float, follower: float) -> tuple[float, float]:
        """Catch and wheel when this coupling takes over a follower at rest."""
        a, w = self.direction * arm, self.direction * follower
        rel = a - w
        # With teeth, the pawl meets the next tooth face ahead of it: the follower
        # stays put until the driver gets there (never a jump back).
        catch = self.pitch * math.ceil(rel / self.pitch - 1e-9) if self.pitch > 0 else rel
        return catch, w

    def value(self, arm: float, state: tuple[float, float]) -> tuple[float, float, tuple]:
        catch, wheel = state
        w, slope, catch = self._resolve(self.direction * arm, catch, wheel)
        return self.direction * w, slope, (catch, w)

    def commit(self, arm_angle: float) -> None:
        """Accept a solved step: the follower and the catch stay where they got to."""
        self.wheel, _, self.catch = self._resolve(
            self.direction * arm_angle, self.catch, self.wheel
        )

    def snapshot(self) -> tuple[float, float]:
        return self.catch, self.wheel

    def restore(self, state: tuple[float, float]) -> None:
        self.catch, self.wheel = state


def RatchetCoupling(teeth: int, direction: int = 1) -> OneWayCoupling:
    """The wheel of a ratchet as a function of its driving arm (kept for older callers)."""
    return OneWayCoupling.ratchet(teeth, direction)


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


@dataclass(frozen=True)
class IntermittentMesh:
    """Mutilated gearing: the driver carries teeth over part of its turn only.

    While its teeth mesh, the driven gear turns at ``ratio`` (driven turn per
    driver turn, opposite way); for the rest of the turn a locking arc on the
    driver holds it still. The teeth begin at driver angle ``start`` (from the
    reference pose) and span ``arc``. The speed of the driven gear jumps where
    the teeth meet and part: real gearing of this kind takes that as a shock,
    which is why it suits light loads and slow drives.
    """

    ratio: float
    arc: float
    start: float = 0.0

    def __post_init__(self) -> None:
        if not 0 < self.arc < TWO_PI:
            raise EventError("the toothed arc must be more than 0 and less than a full turn")

    def _raw(self, theta: float) -> tuple[float, float]:
        x = theta - self.start
        turns = math.floor(x / TWO_PI)
        local = x - turns * TWO_PI
        meshed = min(local, self.arc)
        slope = -self.ratio if local < self.arc else 0.0
        return -self.ratio * (turns * self.arc + meshed), slope

    def __call__(self, theta: float) -> tuple[float, float]:
        value, slope = self._raw(theta)
        return value - self._raw(0.0)[0], slope


# --- grips: followers that couple, slip and let go ------------------------------


class Grip:
    """How a driver moves a follower while this grip governs it.

    ``value(driver, state)`` gives the follower, its derivative and the state
    that would result; ``fresh(driver, follower)`` the state when the grip
    takes over a follower at rest.
    """

    def fresh(self, driver: float, follower: float):
        raise NotImplementedError

    def value(self, driver: float, state) -> tuple[float, float, object]:
        raise NotImplementedError


@dataclass
class Follow(Grip):
    """The follower moves with the driver at the offset it had when the grip closed.

    ``pitch``: dogs that can only lock on a whole pitch of the reference
    offset (a dog clutch). Closed while the dogs are out of line, the grip
    waits, the follower standing, until the driver brings the next gap round;
    then it locks without a jump, as a spring-loaded dog drops into the gap.
    State: ``("on", offset)`` or ``("wait", follower, driver_minus_offset)``.
    """

    pitch: float = 0.0

    def _aligned(self, offset: float) -> float | None:
        if self.pitch <= 0:
            return offset
        m = self.pitch * round(offset / self.pitch)
        return m if abs(offset - m) <= 1e-9 * max(1.0, self.pitch) else None

    def fresh(self, driver, follower):
        offset = follower - driver
        locked = self._aligned(offset)
        return ("on", locked) if locked is not None else ("wait", follower, offset)

    def value(self, driver, state):
        if state[0] == "on":
            return driver + state[1], 1.0, state
        _, hold, before = state
        now = hold - driver
        # The first dog gap the driver brings round, counted from where it was.
        if now < before:
            m = self.pitch * math.floor(before / self.pitch + 1e-9)
            crossed = m >= now - 1e-12
        else:
            m = self.pitch * math.ceil(before / self.pitch - 1e-9)
            crossed = m <= now + 1e-12
        if crossed:
            return driver + m, 1.0, ("on", m)
        return hold, 0.0, ("wait", hold, now)


@dataclass
class OneWay(Grip):
    coupling: OneWayCoupling

    def fresh(self, driver, follower):
        return self.coupling.fresh(driver, follower)

    def value(self, driver, state):
        return self.coupling.value(driver, state)


@dataclass
class Slip(Grip):
    """The follower moves with the driver until it meets a stop; then the driver
    slips past it (the "stop" of hysteresis). Leaving the stop, it moves with the
    driver again at once."""

    low: float
    high: float

    def __post_init__(self) -> None:
        if not self.low < self.high:
            raise EventError("the stops of a slip coupling must be low < high")

    def fresh(self, driver, follower):
        return follower - driver

    def value(self, driver, state):
        y = driver + state
        if y >= self.high:
            return self.high, 0.0, self.high - driver
        if y <= self.low:
            return self.low, 0.0, self.low - driver
        return y, 1.0, state


@dataclass
class Window:
    """A grip closes while a control coordinate lies in [low, high]."""

    control: object  # a Measure
    low: float | None = None
    high: float | None = None

    def closed(self, lay, q) -> bool:
        v = self.control.value(lay, q)
        eps = 1e-9 * max(1.0, abs(v))
        return (self.low is None or v >= self.low - eps) and (
            self.high is None or v <= self.high + eps
        )


@dataclass
class GripEntry:
    grip: Grip
    driver: object  # a Measure
    window: Window | None
    label: str


class GripGroup:
    """Everything that can move one follower coordinate, in order of precedence.

    The first grip whose window is closed (a grip without a window is always
    closed) governs the follower; with none closed the follower stays where it
    is. A grip that takes over starts from where the follower and its driver
    were at the last solved step. Two closed ``Follow`` grips must agree on
    where the follower is, or the input schedule asks the impossible (both
    clamps of an inchworm closed while it stretches): that is an error.

    The group is both the equation of the follower and the memory behind it:
    ``commit`` accepts a solved step.
    """

    def __init__(self, follower, entries: list[GripEntry], scale: float, tol: float, label: str):
        self.follower = follower
        self.entries = entries
        self.scale = scale
        self.tol = tol
        self.label = label
        self.rows = 1
        self.reset()

    # -- memory --------------------------------------------------------------
    def reset(self) -> None:
        self.active: int | None = None  # None: not known yet, -1: holding
        self.hold = 0.0
        self.last_follower = 0.0
        self.last_drivers = [0.0] * len(self.entries)
        self.states: list = [None] * len(self.entries)
        self.closed_before: list[bool] = [False] * len(self.entries)

    def snapshot(self):
        return (
            self.active,
            self.hold,
            self.last_follower,
            list(self.last_drivers),
            list(self.states),
            list(self.closed_before),
        )

    def restore(self, state) -> None:
        (
            self.active,
            self.hold,
            self.last_follower,
            drivers,
            states,
            closed,
        ) = state
        self.last_drivers, self.states, self.closed_before = (
            list(drivers),
            list(states),
            list(closed),
        )

    # -- which grip governs ----------------------------------------------------
    def _closed(self, lay, q) -> list[bool]:
        return [e.window is None or e.window.closed(lay, q) for e in self.entries]

    def _state(self, k: int, taking_over: bool):
        if taking_over or self.states[k] is None:
            return self.entries[k].grip.fresh(self.last_drivers[k], self.last_follower)
        return self.states[k]

    def _governing(self, lay, q) -> tuple[int, list[bool]]:
        closed = self._closed(lay, q)
        return next((k for k, c in enumerate(closed) if c), -1), closed

    # -- the equation ----------------------------------------------------------
    def _target(self, lay, q) -> tuple[float, float, int]:
        k, _ = self._governing(lay, q)
        if k < 0:
            return self.hold, 0.0, k
        entry = self.entries[k]
        value, slope, _ = entry.grip.value(
            entry.driver.value(lay, q), self._state(k, k != self.active)
        )
        return value, slope, k

    def residual(self, lay, q, s):
        import numpy as np

        target, _, _ = self._target(lay, q)
        return np.array([self.scale * (self.follower.value(lay, q) - target)])

    def jacobian(self, lay, q, s):
        _, slope, k = self._target(lay, q)
        g = self.follower.grad(lay, q)
        if k >= 0 and slope:
            g = g - slope * self.entries[k].driver.grad(lay, q)
        return (self.scale * g)[None, :]

    # -- accepting a step ------------------------------------------------------
    def commit(self, lay, q) -> None:
        follower = self.follower.value(lay, q)
        drivers = [e.driver.value(lay, q) for e in self.entries]
        k, closed = self._governing(lay, q)
        states = list(self.states)
        for j, entry in enumerate(self.entries):
            if not closed[j] or (j != k and not isinstance(entry.grip, Follow)):
                states[j] = None  # rebuilt from the follower when it next takes over
                continue
            taking_over = not self.closed_before[j] or (j == k and k != self.active)
            state = self._state(j, taking_over)
            value, _, state = entry.grip.value(drivers[j], state)
            locked = isinstance(entry.grip, Follow) and state[0] == "on"
            if locked and abs(value - follower) > self.tol:
                raise EventError(
                    f"{self.label}: {entry.label} and the grip that moves the follower disagree by "
                    f"{abs(value - follower):.3g}: two closed grips pull it different ways"
                )
            states[j] = state
        self.states = states
        self.closed_before = closed
        self.active = k
        self.hold = follower
        self.last_follower = follower
        self.last_drivers = drivers
