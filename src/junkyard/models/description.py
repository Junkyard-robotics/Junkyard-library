"""``description.yaml``: the kinematic model of a mechanism (PRD 5.2).

A description is a drawing of the mechanism in one pose, the *reference pose*:

* ``points`` are places in the plane, in millimetres, written as formulas of
  the parameters. They are evaluated in order, so a point can use earlier ones.
* ``bodies`` are the rigid parts. A body carries the points its shapes and
  joints name; it has no coordinates of its own.
* ``joints`` say how bodies are allowed to move relative to each other.
* ``drivers`` say which joint is the input and over what range it moves.
* ``trace`` and ``outputs`` name what to record while the mechanism moves.

The solver starts from the reference pose and moves the input; nothing else
needs to be said. See ``docs/description-format.md`` for the full reference.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from junkyard.models.base import Expr, PointExpr, PointName, Record, Snake, Text

BodyId = Snake
GROUND = "ground"


class Role(StrEnum):
    """Colour role of a body on the plate. One visual language for every mechanism."""

    input = "input"
    output = "output"
    moving = "moving"
    fixed = "fixed"
    flexible = "flexible"


# --- shapes ------------------------------------------------------------------
# Display geometry only. Shapes never change the motion.


class SpiralShape(Record):
    """The spiral groove of a scroll plate, seen face on."""

    center: PointName
    lead_mm: Expr = Field(description="Radial pitch between turns.")
    inner_mm: Expr
    outer_mm: Expr
    width_mm: Expr
    hand: Literal[1, -1] = Field(
        default=1,
        description="1: the radius grows counter-clockwise (as in a scroll joint of hand 1).",
    )


class GrooveShape(Record):
    """The groove of a barrel cam, drawn on the visible half of the drum each frame."""

    joint: Snake = Field(description="Id of the barrel_cam joint.")
    pin: PointName = Field(
        description="The follower pin in the reference pose, on the top of the drum."
    )
    radius_mm: Expr
    width_mm: Expr


class RingShape(Record):
    """An annulus: a race, a rim, a brake drum seen face on."""

    center: PointName
    outer_mm: Expr
    inner_mm: Expr


class GearShape(Record):
    center: PointName
    teeth: Expr
    module_mm: Expr
    internal: bool = False
    teeth_from_deg: Expr | None = Field(
        default=None,
        description="With teeth_to_deg: draw teeth only between these angles (counter-clockwise), "
        "as on the driver of intermittent gearing; the rest is the root circle.",
    )
    teeth_to_deg: Expr | None = None
    rim_mm: Expr | None = Field(
        default=None, description="Radial thickness of an internal gear's rim."
    )


class RackShape(Record):
    line: tuple[PointName, PointName] = Field(description="Pitch line, from start to end.")
    module_mm: Expr
    side: Literal[1, -1] = Field(
        default=1, description="1: teeth on the left of the line direction."
    )


class DiscShape(Record):
    center: PointName
    radius_mm: Expr
    axis: tuple[PointName, PointName] | None = Field(
        default=None,
        description="Spatial only: the line the disc is square to. Without it the shape is a ball.",
    )
    spokes: int = Field(
        default=0,
        ge=0,
        le=12,
        description="Spatial only: radial marks that show the disc turning.",
    )


class BevelShape(Record):
    """Spatial only: a straight bevel gear drawn as a solid with its teeth."""

    center: PointName = Field(description="Middle of the pitch circle at the large end.")
    apex: PointName = Field(description="Where the axes of the meshing gears cross.")
    teeth: Expr
    module_mm: Expr = Field(description="Tooth module at the large end.")
    face_mm: Expr = Field(description="Length of the teeth along the cone.")
    mark: bool = Field(default=False, description="A small disc that shows the gear turning.")


class SlotShape(Record):
    line: tuple[PointName, PointName]
    width_mm: Expr


class ScrewShape(Record):
    line: tuple[PointName, PointName]
    diameter_mm: Expr
    lead_mm: Expr


class CamShape(Record):
    joint: Snake = Field(description="Id of the cam_contact joint whose profile is drawn.")


class GenevaShape(Record):
    joint: Snake = Field(description="Id of the geneva_slot joint this wheel or driver belongs to.")
    part: Literal["wheel", "driver"]


class RatchetShape(Record):
    center: PointName
    teeth: Expr
    radius_mm: Expr
    depth_mm: Expr
    direction: Literal[1, -1] = Field(
        default=1, description="1: the wheel is free to turn counter-clockwise."
    )


class Shape(Record):
    """One shape, written as ``{kind: arguments}``; exactly one kind per entry."""

    bar: tuple[PointName, PointName] | None = None
    plate: list[PointName] | None = Field(default=None, min_length=3)
    polygon: list[PointExpr] | None = Field(default=None, min_length=3)
    disc: DiscShape | None = None
    ring: RingShape | None = None
    spiral: SpiralShape | None = None
    groove: GrooveShape | None = None
    pulley: DiscShape | None = None
    gear: GearShape | None = None
    rack: RackShape | None = None
    bevel: BevelShape | None = None
    slot: SlotShape | None = None
    screw: ScrewShape | None = None
    cam: CamShape | None = None
    geneva: GenevaShape | None = None
    ratchet: RatchetShape | None = None
    block: tuple[PointName, PointName] | None = Field(
        default=None,
        description="A slider block centred on the first point, aligned towards the second.",
    )
    width_mm: Expr | None = Field(default=None, description="Width of a bar or block.")
    length_mm: Expr | None = Field(default=None, description="Length of a block.")

    @model_validator(mode="after")
    def _one_kind(self) -> Shape:
        kinds = [k for k in SHAPE_KINDS if getattr(self, k) is not None]
        if len(kinds) != 1:
            raise ValueError(
                f"a shape needs exactly one of {', '.join(SHAPE_KINDS)}; got {kinds or 'none'}"
            )
        return self

    @property
    def kind(self) -> str:
        return next(k for k in SHAPE_KINDS if getattr(self, k) is not None)


SHAPE_KINDS = (
    "bar", "plate", "polygon", "disc", "pulley", "gear", "rack", "slot", "screw", "cam", "geneva",
    "ratchet", "block", "ring", "spiral", "groove", "bevel",
)  # fmt: skip


class Body(Record):
    id: BodyId
    fixed: bool = False
    role: Role | None = None
    shape: Shape | None = None
    shapes: list[Shape] = Field(default_factory=list)
    layer: int | None = Field(
        default=None, description="Drawing order; higher is nearer the viewer."
    )
    label: Text | None = None
    symmetry_count: int | None = Field(
        default=None,
        ge=2,
        description="The body looks the same after 1/n of a turn about its pivot (a hexagonal "
        "hub: 6). The cycle gate checks it against the points of the drawing.",
    )

    @model_validator(mode="after")
    def _consistent(self) -> Body:
        if self.shape is not None and self.shapes:
            raise ValueError("use either 'shape' or 'shapes', not both")
        if self.fixed and self.role not in (None, Role.fixed):
            raise ValueError("a fixed body has role 'fixed'")
        return self

    def all_shapes(self) -> list[Shape]:
        return [self.shape] if self.shape is not None else list(self.shapes)


# --- joints ------------------------------------------------------------------


class _Joint(Record):
    id: Snake | None = None
    between: tuple[BodyId, BodyId]

    @model_validator(mode="after")
    def _two_bodies(self):
        if self.between[0] == self.between[1]:
            raise ValueError("a joint connects two different bodies")
        return self


class Revolute(_Joint):
    """A pin: the two bodies share the point ``at`` and turn freely about it."""

    type: Literal["revolute"]
    at: PointName
    axis: tuple[PointName, PointName] | None = Field(
        default=None,
        description="Spatial only: the line the bodies turn about. In the plane it is the "
        "normal of the plate.",
    )


class Prismatic(_Joint):
    """A slide: the second body moves along ``axis`` of the first, without turning."""

    type: Literal["prismatic"]
    at: PointName
    axis: tuple[PointName, PointName]


class PinInSlot(_Joint):
    """A pin of the second body (``at``) rides in a straight slot (``axis``) of the first."""

    type: Literal["pin_in_slot"]
    at: PointName
    axis: tuple[PointName, PointName]


class Fixed(_Joint):
    """A weld: the two bodies move as one."""

    type: Literal["fixed"]


class Spin(_Joint):
    """The second body is carried by the first and spins about an in-plane ``axis``.

    Used for screws and worms, whose rotation is not a rotation of the plate.
    """

    type: Literal["spin"]
    axis: tuple[PointName, PointName]


class GearMesh(_Joint):
    """Two gears in mesh. Their centres ``at`` are held by ``carrier``."""

    type: Literal["gear_mesh"]
    at: tuple[PointName, PointName]
    teeth: tuple[Expr, Expr]
    internal: bool = Field(default=False, description="The second gear is an internal (ring) gear.")
    carrier: BodyId = GROUND
    axes: tuple[tuple[PointName, PointName], tuple[PointName, PointName]] | None = Field(
        default=None,
        description="Spatial only: the axis of each gear, fixed in the carrier (bevel gears).",
    )
    pitch: PointName | None = Field(
        default=None,
        description="Spatial only: the pitch point, where the two pitch circles touch.",
    )


class RackMesh(_Joint):
    """A pinion (first body, centre ``at``) in mesh with a rack (second body)."""

    type: Literal["rack_mesh"]
    at: PointName
    teeth: Expr
    module_mm: Expr
    axis: tuple[PointName, PointName] = Field(description="Pitch line of the rack.")
    carrier: BodyId = GROUND


class Belt(_Joint):
    """Two pulleys or sprockets joined by a belt, chain or cable loop."""

    type: Literal["belt"]
    at: tuple[PointName, PointName]
    radii_mm: tuple[Expr, Expr]
    crossed: bool = False
    style: Literal["belt", "chain", "cable"] = "belt"
    carrier: BodyId = GROUND


class BeltPulley(Record):
    """One pulley of a belt loop: the body that turns with it, its axle and radius."""

    body: BodyId
    at: PointName = Field(
        description="Axle, where a revolute joint holds the pulley body. Without one the "
        "pulley is a clamp: the belt is fixed to the body there."
    )
    radius_mm: Expr
    side: Literal["inside", "outside"] = Field(
        default="inside",
        description="'inside': the pulley is inside the loop and the belt bends round it the "
        "same way as round the first pulley; 'outside': a back-side idler, bent the other way.",
    )


class BeltLoop(Record):
    """A belt, chain or cable over pulleys in the order it meets them.

    Pulleys may sit on moving bodies (a tensioner arm, a gantry): the belt
    neither slips nor stretches, so spans that grow take length from others.
    """

    type: Literal["belt_loop"]
    id: Snake | None = None
    pulleys: list[BeltPulley] = Field(min_length=2)
    style: Literal["belt", "chain", "cable"] = "belt"

    @model_validator(mode="after")
    def _distinct(self) -> BeltLoop:
        bodies = [p.body for p in self.pulleys]
        if len(set(bodies)) != len(bodies):
            raise ValueError("each pulley of a belt loop is its own body")
        return self

    @property
    def between(self) -> tuple[str, str]:
        return (self.pulleys[0].body, self.pulleys[1].body)


class Screw(_Joint):
    """A screw (first body, a ``spin`` body) drives a nut (second body) along its axis."""

    type: Literal["screw"]
    lead_mm: Expr
    hand: Literal["right", "left"] = "right"


class WormMesh(_Joint):
    """A worm (first body, a ``spin`` body) in mesh with a worm wheel (second body, centre ``at``)."""

    type: Literal["worm_mesh"]
    at: PointName
    starts: Expr
    teeth: Expr
    hand: Literal["right", "left"] = "right"
    carrier: BodyId = GROUND


class CamLawName(StrEnum):
    dwell = "dwell"
    harmonic = "harmonic"
    cycloidal = "cycloidal"
    poly345 = "poly345"
    uniform = "uniform"


class CamSegment(Record):
    """One stretch of the cam turn: move the follower to ``lift`` by ``until_deg``."""

    until_deg: Expr
    law: CamLawName
    lift_mm: Expr | None = Field(
        default=None,
        description="Follower position at the end of the segment (translating follower).",
    )
    lift_deg: Expr | None = Field(
        default=None, description="Follower angle at the end of the segment (oscillating follower)."
    )


class CamContact(_Joint):
    """A disc cam (first body, centre ``at``) moves a follower (second body) by a motion law."""

    type: Literal["cam_contact"]
    at: PointName
    follower: Literal["knife", "roller", "flat"] = "roller"
    tip: PointName = Field(
        description="Knife tip, roller centre, or centre of the flat face, on the follower."
    )
    base_radius_mm: Expr
    roller_radius_mm: Expr | None = None
    segments: list[CamSegment] = Field(min_length=1)
    carrier: BodyId = GROUND


class BarrelCam(_Joint):
    """A drum (first body, a ``spin`` body) with a groove round it slides a follower
    (second body) along the drum axis by a motion law of the drum turn."""

    type: Literal["barrel_cam"]
    segments: list[CamSegment] = Field(min_length=1)


class Scroll(_Joint):
    """A scroll plate (first body, turning about ``at``) moves a jaw (second body)
    along a straight line through the centre: ``lead_mm`` of travel per turn."""

    type: Literal["scroll"]
    at: PointName
    lead_mm: Expr
    hand: Literal[1, -1] = Field(
        default=1, description="1: turning the plate counter-clockwise draws the jaw in."
    )
    carrier: BodyId = GROUND


class GenevaSlot(_Joint):
    """A crank pin (first body) steps a slotted wheel (second body) and locks it in between."""

    type: Literal["geneva_slot"]
    at: tuple[PointName, PointName]
    slots: Expr
    pin: PointName
    carrier: BodyId = GROUND


class Ratchet(_Joint):
    """A rocking arm (first body) turns the toothed wheel (second body) one way only."""

    type: Literal["ratchet"]
    teeth: Expr
    direction: Literal[1, -1] = Field(
        default=1, description="1: the wheel advances counter-clockwise."
    )
    carrier: BodyId = GROUND


class Pawl(_Joint):
    """A pawl (second body, pinned to the first) rides over the teeth of ``wheel``."""

    type: Literal["pawl"]
    wheel: BodyId
    teeth: Expr
    lift_deg: Expr
    direction: Literal[1, -1] = 1


class GripWhen(Record):
    """A grip closes while the coordinate of ``joint`` lies within the limits given.

    The limits take the unit of the joint: ``_deg`` for a revolute joint,
    ``_mm`` for a prismatic one. Measured from the reference pose.
    """

    joint: Snake | int = Field(description="Id or index of a revolute or prismatic joint.")
    min_deg: Expr | None = None
    max_deg: Expr | None = None
    min_mm: Expr | None = None
    max_mm: Expr | None = None

    @model_validator(mode="after")
    def _one_unit(self):
        deg = self.min_deg is not None or self.max_deg is not None
        mm = self.min_mm is not None or self.max_mm is not None
        if deg == mm:
            raise ValueError("give min/max in _deg or in _mm (at least one limit, one unit)")
        return self


class _Grip(_Joint):
    """Base of the grips: a driver (first body) moves a follower (second body).

    With ``axis`` the two move along a common slide line; without it they turn
    about a common axis. Coordinates are measured relative to ``carrier`` from
    the reference pose. Several grips may name the same follower: the first
    whose ``when`` holds (a grip without ``when`` always holds) moves it; with
    none, it stays where it is.
    """

    axis: tuple[PointName, PointName] | None = Field(
        default=None, description="Slide line for a straight grip; omit for turning."
    )
    carrier: BodyId = GROUND
    when: GripWhen | None = None


class OneWay(_Grip):
    """The driver moves the follower one way only: a roller clutch, or with a
    pitch a ratchet (rotary, or a rack along ``axis``)."""

    type: Literal["one_way"]
    pitch_deg: Expr | None = None
    pitch_mm: Expr | None = None
    direction: Literal[1, -1] = Field(
        default=1, description="1: the follower is carried in the positive direction."
    )


class SlipGrip(_Grip):
    """The follower moves with the driver between two stops; at a stop the driver slips."""

    type: Literal["slip"]
    stops_deg: tuple[Expr, Expr] | None = None
    stops_mm: tuple[Expr, Expr] | None = None


class ClutchGrip(_Grip):
    """The follower moves with the driver while ``when`` holds, at the offset it had
    when the grip closed; ``dogs``: it can only close on a whole dog pitch."""

    type: Literal["clutch"]
    dogs: Expr | None = None

    @model_validator(mode="after")
    def _needs_when(self):
        if self.when is None:
            raise ValueError("a clutch needs 'when': the coordinate that closes it")
        return self


class IntermittentMeshJoint(_Joint):
    """A gear with teeth over part of its turn (first body) steps a full gear (second body)."""

    type: Literal["intermittent_mesh"]
    at: tuple[PointName, PointName]
    teeth: tuple[Expr, Expr] = Field(
        description="Teeth of the driver if it were complete, and of the driven gear."
    )
    mesh_teeth: Expr = Field(description="Teeth the driver actually carries.")
    carrier: BodyId = GROUND


class ContactChain(Record):
    """Points joined in order and thickened by ``radius_mm``: one point is a disc,
    two a rounded bar, more a rounded outline (``closed`` joins the last to the first)."""

    points: list[PointName] = Field(min_length=1)
    radius_mm: Expr = 0
    closed: bool = False


class OtherChain(ContactChain):
    body: BodyId


class PressedContact(Record):
    follower: ContactChain = Field(description="The outline on the follower that touches.")
    other: OtherChain = Field(description="The outline on another body that pushes it back.")


class Pressed(_Joint):
    """A spring or gravity presses the follower (second body, on its revolute or
    prismatic joint to the first) one way; the outlines it meets push it back.

    It moves as far as it can towards ``direction`` without overlapping any
    ``contacts``, starting from where it was: so it falls into a notch, rides
    up a ramp, rests on a cam or closes on an object.
    """

    type: Literal["pressed"]
    direction: Literal[1, -1] = Field(description="The way the spring pushes the coordinate.")
    travel_deg: tuple[Expr, Expr] | None = None
    travel_mm: tuple[Expr, Expr] | None = None
    contacts: list[PressedContact] = Field(min_length=1)

    @model_validator(mode="after")
    def _one_travel(self):
        if (self.travel_deg is None) == (self.travel_mm is None):
            raise ValueError("give travel_deg (a turning follower) or travel_mm (a sliding one)")
        return self


class FlexureModel(StrEnum):
    leaf = "leaf"
    notch_circular = "notch_circular"
    cross_strip = "cross_strip"
    cartwheel = "cartwheel"
    fixed_guided = "fixed_guided"


class Flexure(_Joint):
    """A flexure hinge: a pivot at ``at`` with a spring, limited by the strain it can take."""

    type: Literal["flexure"]
    at: PointName
    model: FlexureModel
    length_mm: Expr | None = None
    thickness_mm: Expr
    width_mm: Expr
    radius_mm: Expr | None = None
    modulus_mpa: Expr
    max_strain_percent: Expr
    strips: list[tuple[PointName, PointName]] = Field(
        default_factory=list,
        description="Flexible strips to draw, each from a point of the first body to a point of the second.",
    )


class Beam(_Joint):
    """A slender beam that bends: from ``start`` on the first body to ``end`` on the second.

    The beam is clamped to the first body. At its end it is clamped to the
    second body (``tip: clamped``), or pinned to it (``tip: pinned``). It is
    straight in the reference pose unless ``rise_mm`` gives it a cosine bow,
    and it carries no stress there. Its shape on every frame is the one of
    least elastic energy (large deflections, Euler-Bernoulli).
    """

    type: Literal["beam"]
    start: PointName
    end: PointName
    tip: Literal["clamped", "pinned"] = "clamped"
    rise_mm: Expr | None = Field(
        default=None,
        description="Height of a stress-free cosine bow, to the left of start -> end.",
    )
    sweep_deg: Expr | None = Field(
        default=None,
        description="A stress-free circular arc whose direction turns by this much, "
        "counter-clockwise, from start to end.",
    )
    tangents_deg: tuple[Expr, Expr] | None = Field(
        default=None,
        description="A stress-free cubic curve leaving start and reaching end in these "
        "directions (degrees, counter-clockwise from +x).",
    )
    thickness_mm: Expr
    width_mm: Expr
    modulus_mpa: Expr
    max_strain_percent: Expr
    segments: int = Field(default=24, ge=8, le=48, description="Hinges the beam is computed with.")


class Profile(_Joint):
    """A pin of the second body (``at``) stays on a profile of the first body.

    With ``line: [P, Q]`` the profile is a height to the left of P -> Q as a
    function of the distance along it; with ``center`` it is a radius as a
    function of the angle about the centre (degrees, counter-clockwise from the
    reference position of the pin). ``points`` are (position, height) pairs in
    increasing position; neighbours are joined by a curve that starts and ends
    flat, so the pin's height changes smoothly. Outside the points the height
    stays at the nearest end value. The pin slides along the profile freely.
    """

    type: Literal["profile"]
    at: PointName
    line: tuple[PointName, PointName] | None = None
    center: PointName | None = None
    points: list[tuple[Expr, Expr]] = Field(min_length=2)
    period_deg: Expr | None = Field(
        default=None, description="With center: the profile repeats every this many degrees."
    )
    one_sided: bool = Field(
        default=False,
        description="The pin may leave the profile on the side its height points to, and is "
        "pushed back only where it would cross it (contact). Beam mechanisms only.",
    )

    @model_validator(mode="after")
    def _one_frame(self):
        if (self.line is None) == (self.center is None):
            raise ValueError("a profile needs exactly one of 'line' and 'center'")
        if self.period_deg is not None and self.center is None:
            raise ValueError("period_deg goes with a 'center' profile")
        return self


class Tendon(_Joint):
    """A tendon at ``offset_mm`` from a bending backbone: pulling it by s turns the
    second body relative to the first by s / offset (radians).

    ``puller`` is the body the tendon is tied to, on a slide along ``axis`` of
    the first body; ``at`` is a point of the puller. A positive offset turns
    the second body counter-clockwise when the puller moves towards axis[1].
    """

    type: Literal["tendon"]
    puller: BodyId
    at: PointName
    axis: tuple[PointName, PointName]
    offset_mm: Expr
    route: list[tuple[BodyId, PointName]] = Field(
        default_factory=list,
        description="For the drawing only: the (body, point) pairs the cord passes through, "
        "in order; it is drawn as a thin strip through them on every frame.",
    )


class Spherical(_Joint):
    """Spatial: a ball joint. The two bodies share the point ``at`` and turn freely about it."""

    type: Literal["spherical"]
    at: PointName


class Rod(_Joint):
    """Spatial: a rod with a ball joint at each end, from ``at[0]`` on the first body
    to ``at[1]`` on the second. It keeps the two points at their distance and is
    drawn between them; it is not a body, so its spin about its own line never
    counts. A driver that names the rod changes its length (a telescopic leg).
    ``free: true`` constrains nothing: a taut cable whose length is read by a
    ``distance`` output.
    """

    type: Literal["rod"]
    at: tuple[PointName, PointName]
    free: bool = False
    style: Literal["rod", "cable"] = "rod"
    width_mm: Expr | None = None


class Couple(Record):
    """Spatial: a fixed relation between joint coordinates, measured from the
    reference pose: the sum of coefficient times coordinate stays zero. Angles
    count in radians and slides in millimetres, so a cable over a pulley has the
    pulley radius as coefficient. Used for cables, belts and screws whose shape
    is not computed, and for a controller that makes one joint copy another.
    """

    type: Literal["couple"]
    id: Snake | None = None
    terms: list[tuple[Snake, Expr]] = Field(
        min_length=2, description="(joint id, coefficient) pairs."
    )

    @property
    def between(self) -> tuple[str, str]:
        return (GROUND, GROUND)


class Arc(_Joint):
    """Spatial: a pre-curved tube leaving a straight guide. From ``start`` on the
    first body the tube follows a circular arc of ``radius_mm`` and ends at
    ``end`` on the second body, which it carries. The arc lies in the plane of
    the guide ``axis`` and the point ``toward``; ``length_mm`` is its length in
    the reference pose. ``extend`` names the sliding joint that feeds the tube
    out and ``turn`` the turning joint that rolls it about the guide axis.
    """

    type: Literal["arc"]
    start: PointName
    end: PointName
    axis: tuple[PointName, PointName]
    toward: PointName
    radius_mm: Expr
    length_mm: Expr
    extend: Snake
    turn: Snake | None = None
    width_mm: Expr | None = None


Joint = Annotated[
    Revolute | Prismatic | PinInSlot | Fixed | Spin | GearMesh | RackMesh | Belt | BeltLoop | Screw
    | WormMesh | CamContact | GenevaSlot | Ratchet | Pawl | Flexure | OneWay | SlipGrip
    | ClutchGrip | IntermittentMeshJoint | BarrelCam | Scroll | Pressed | Beam | Profile | Tendon
    | Spherical | Rod | Couple | Arc,
    Field(discriminator="type"),
]  # fmt: skip

JOINT_TYPES = (
    "revolute", "prismatic", "pin_in_slot", "fixed", "spin", "gear_mesh", "rack_mesh", "belt",
    "belt_loop", "screw", "worm_mesh", "cam_contact", "geneva_slot", "ratchet", "pawl", "flexure",
    "one_way", "slip", "clutch", "intermittent_mesh", "barrel_cam", "scroll", "pressed",
    "beam", "profile", "tendon", "spherical", "rod", "couple", "arc",
)  # fmt: skip


# --- drivers, traces, outputs --------------------------------------------------


class Driver(Record):
    """The input: which joint is moved, and over what range.

    A range of a whole number of turns is driven round and round; any other
    range is driven there and back, so the animation always loops.
    """

    joint: Snake | int
    range_deg: tuple[Expr, Expr] | Literal["auto"] | None = None
    range_mm: tuple[Expr, Expr] | None = None
    wave: Literal["linear", "sine", "keyframes"] = "linear"
    phase_deg: float = Field(default=0.0, description="Phase of a sine wave.")
    cycles: int = Field(default=1, ge=1, le=8)
    keyframes: list[tuple[Expr, Expr]] | None = Field(
        default=None,
        min_length=3,
        description="For wave 'keyframes': (fraction of the cycle, fraction of the range) pairs, "
        "from cycle fraction 0 to 1, ending at the value they start with. Equal neighbours hold.",
    )
    ease: Literal["cycloidal", "poly345"] = Field(
        default="cycloidal",
        description="Law joining two keyframes; both start and end at rest.",
    )
    name: Snake | None = None

    @model_validator(mode="after")
    def _one_range(self) -> Driver:
        if (self.range_deg is None) == (self.range_mm is None):
            raise ValueError("a driver needs exactly one of range_deg and range_mm")
        if (self.wave == "keyframes") != (self.keyframes is not None):
            raise ValueError("'keyframes' go with wave: keyframes, and only with it")
        if self.wave == "keyframes" and self.range_deg == "auto":
            raise ValueError("a keyframed driver needs a stated range, not 'auto'")
        if self.phase_deg != 0 and self.wave != "sine":
            raise ValueError(
                f"phase_deg has no effect on wave: {self.wave}; use wave: sine, or keyframes"
            )
        return self


class Trace(Record):
    """Record the path of a point carried by a body."""

    point: PointName
    body: BodyId
    name: Snake | None = None


class OutputKind(StrEnum):
    rotation = "rotation"  # turn of a body since the reference pose, in degrees
    direction = "direction"  # absolute direction of the vector points[0] → points[1], in degrees
    travel = "travel"  # displacement of a point along an axis, in millimetres
    x = "x"
    y = "y"
    z = "z"  # spatial only
    joint = "joint"  # spatial only: the coordinate of a joint since the reference pose
    angle = "angle"  # spatial only: angle between a vector of the body and one of another body
    distance = "distance"  # distance between two points, in millimetres
    spin = "spin"  # turn of a spin body, in degrees


class Output(Record):
    """A named quantity measured on every frame. The name ends in its unit."""

    name: Snake
    kind: OutputKind
    body: BodyId | None = None
    relative_to: BodyId | None = Field(
        default=None,
        description="Measure a rotation, or a travel along an axis fixed in this body, relative to this body.",
    )
    point: PointName | None = None
    points: tuple[PointName, PointName] | None = None
    axis: tuple[PointName, PointName] | None = None
    other: BodyId | None = Field(
        default=None, description="Body carrying the second point of a distance."
    )
    primary: bool = Field(
        default=False, description="The output the summary numbers and the motion graph show first."
    )
    joint: Snake | None = Field(default=None, description="For kind 'joint': the joint's id.")
    minus: Snake | None = Field(
        default=None,
        description="For kind 'joint': a second joint whose coordinate is subtracted "
        "(how far one shaft runs ahead of another).",
    )

    @model_validator(mode="after")
    def _consistent(self) -> Output:
        angle = self.kind in (
            OutputKind.rotation,
            OutputKind.direction,
            OutputKind.spin,
            OutputKind.angle,
        )
        suffix = "_deg" if angle else "_mm"
        if self.kind == OutputKind.joint:
            if self.joint is None:
                raise ValueError(f"output {self.name!r} of kind joint needs 'joint'")
            if not self.name.endswith(("_deg", "_mm")):
                raise ValueError(f"output {self.name!r} must end in _deg or _mm")
            return self
        if not self.name.endswith(suffix):
            raise ValueError(f"output {self.name!r} of kind {self.kind} must end in {suffix}")
        need: dict[str, tuple[str, ...]] = {
            "z": ("body", "point"),
            "angle": ("body", "points", "axis"),
            "rotation": ("body",),
            "spin": ("body",),
            "direction": ("body", "points"),
            "travel": ("body", "point", "axis"),
            "x": ("body", "point"),
            "y": ("body", "point"),
            "distance": ("body", "points"),
        }
        for field in need[self.kind]:
            if getattr(self, field) is None:
                raise ValueError(f"output {self.name!r} of kind {self.kind} needs '{field}'")
        return self


class FourBarAnalysis(Record):
    """Names the four pins of a four-bar loop so its classic properties can be computed."""

    input_pivot: PointName
    input_pin: PointName
    output_pin: PointName
    output_pivot: PointName


class Analysis(Record):
    four_bar: FourBarAnalysis | None = None


class Plate(Record):
    """Optional fixed drawing frame. By default the frame fits the swept motion."""

    center: PointExpr
    size_mm: Expr


class View(Record):
    """Spatial only: where the plate is seen from. The picture is a parallel
    projection; z points up."""

    azimuth_deg: float = Field(
        default=-60.0, description="Direction of the viewer round the z axis, from +x."
    )
    elevation_deg: float = Field(
        default=25.0, ge=-90, le=90, description="Height of the viewer above the xy plane."
    )


class Description(Record):
    derived: dict[Snake, Expr] = Field(
        default_factory=dict,
        description="Named formulas of the parameters, usable in points and shapes.",
    )
    points: dict[PointName, PointExpr]
    bodies: list[Body] = Field(min_length=1)
    joints: list[Joint] = Field(default_factory=list)
    drivers: list[Driver] = Field(min_length=1)
    trace: list[Trace] = Field(default_factory=list)
    outputs: list[Output] = Field(default_factory=list)
    analysis: Analysis = Field(default_factory=Analysis)
    plate: Plate | None = None
    view: View | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Description:
        ids = [b.id for b in self.bodies]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate body ids: {dupes}")
        fixed = [b.id for b in self.bodies if b.fixed]
        if fixed != [GROUND]:
            raise ValueError("exactly one body must be fixed, and its id must be 'ground'")
        known = set(ids)
        joint_ids: list[str] = []
        for n, joint in enumerate(self.joints):
            for body in (
                *joint.between,
                *(p.body for p in getattr(joint, "pulleys", [])),
                getattr(joint, "carrier", GROUND),
                getattr(joint, "wheel", GROUND),
                getattr(joint, "puller", GROUND),
            ):
                if body not in known:
                    raise ValueError(f"joint {n} names unknown body {body!r}")
            if joint.id is not None:
                joint_ids.append(joint.id)
        dupes = sorted({i for i in joint_ids if joint_ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate joint ids: {dupes}")
        for driver in self.drivers:
            if isinstance(driver.joint, int):
                if not 0 <= driver.joint < len(self.joints):
                    raise ValueError(
                        f"driver names joint {driver.joint}, but there are {len(self.joints)} joints"
                    )
            elif driver.joint not in joint_ids:
                raise ValueError(f"driver names unknown joint {driver.joint!r}")
        for item in (*self.trace, *self.outputs):
            for body in (
                item.body,
                getattr(item, "other", None),
                getattr(item, "relative_to", None),
            ):
                if body is not None and body not in known:
                    raise ValueError(f"{type(item).__name__.lower()} names unknown body {body!r}")
        names = [o.name for o in self.outputs]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate output names: {dupes}")
        if sum(o.primary for o in self.outputs) > 1:
            raise ValueError("at most one output can be primary")
        return self
