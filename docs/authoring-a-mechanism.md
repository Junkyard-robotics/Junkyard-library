# Authoring a mechanism

A mechanism is a folder `mechanisms/<family>/<slug>/` with three files. Start
from a working one (`junkyard new-mechanism <id> --template four_bar`), change
it, and run `junkyard build --only <id>` until every gate passes.

## `mechanism.yaml`: the record

Copy the shape of an existing record. Points that matter:

- `id` is `<family>.<slug>` and matches the folder. `family` and `subfamily`
  come from `vocab/families.yaml`; `functions`, `input_motion`, `output_motion`
  from `vocab/functions.yaml` and `vocab/motions.yaml` (`junkyard vocab …`).
- `params`: every dimension a reader may change, with `unit` (`mm`, `deg`,
  `count`, `ratio`, `percent`, `mpa`), `default` and `range`. The name ends in
  its unit (`crank_mm`, `swing_deg`, `pinion_teeth`, `slots_count`). The build
  solves the default, five values across the range of each `hero_params` entry
  (at most two) and both range edges of the others, so **every value in a
  range must give a mechanism that assembles and completes its cycle**. Narrow
  the range until it does.
- `traits`: `null` when unknown, never a guess.
- `checks`: closed-form formulas the computed motion must match within 0.5 %.
  `quantity` is a dotted path into the computed block (see below); `formula`
  uses the parameters. Give at least one real textbook relation per mechanism.
- `alternatives[].target`, `variant_of`, `composed_of` may only name mechanisms
  that exist in the library.

## `description.yaml`: the kinematic model

A drawing of the mechanism in one pose, the reference pose.

```yaml
derived:            # optional named formulas of the parameters
  half_mm: ground_mm / 2
points:             # in mm; evaluated in order; formulas of params and earlier points
  A: [0, 0]
  B: polar(A, crank_mm, 60)
  C: intersect(B, coupler_mm, D, rocker_mm, 1)
bodies:             # exactly one body is {id: ground, fixed: true}
  - {id: ground, fixed: true}
  - {id: crank, role: input, shape: {bar: [A, B]}}
joints:
  - {type: revolute, between: [ground, crank], at: A}
drivers:
  - {joint: 0, range_deg: [0, 360], name: crank_angle_deg}
trace:
  - {point: P, body: coupler, name: coupler_point}
outputs:
  - {name: rocker_angle_deg, kind: direction, body: rocker, points: [D, C], primary: true}
```

**Point helpers** (angles in degrees): `polar(origin, radius, angle)`,
`intersect(p, rp, q, rq, side)` (two circles; side 1 is left of p→q),
`line_circle(p, angle, centre, r, side)`, `mid`, `lerp(p, q, t)`,
`along(p, q, distance)`, `offset(p, dx, dy)`, `perp(p, q, t, h)` (fraction t
along p→q, then h to the left), `rot(p, centre, angle)`, `mirror(p, a, b)`,
`dist`, `angle(p, q)`, `x(p)`, `y(p)`; numbers: `sqrt abs min max hypot floor
ceil round gcd lcm sind cosd tand asind acosd atand atan2d`, constant `pi`.
Quote a formula with a comma inside a `[low, high]` range.

The reference pose must satisfy every joint: build closed loops with
`intersect` and `line_circle`, never with rounded numbers.

**Roles** colour the bodies: `input`, `output`, `moving`, `flexible`; the
ground is drawn as fixed. **Shapes** only draw; they never change the motion:
`bar: [P, Q]`, `plate: [P, Q, R, …]`, `polygon`, `disc` and `pulley`
(`center`, `radius_mm`), `ring` (`center`, `outer_mm`, `inner_mm`), `gear`
(`center`, `teeth`, `module_mm`, `internal`, `rim_mm`, and `teeth_from_deg`
with `teeth_to_deg` for teeth over part of the rim), `rack` (`line`, `module_mm`, `side`), `slot` (`line`, `width_mm`),
`block: [P, towards]` with `length_mm` and `width_mm`, `screw` (`line`,
`diameter_mm`, `lead_mm`), `cam`, `geneva`, `ratchet`, `spiral` (the groove of a
scroll plate: `center`, `lead_mm`, `inner_mm`, `outer_mm`, `width_mm`, `hand`),
`groove` (a barrel cam's groove, redrawn each frame on the near half of the
drum: `joint`, `pin`, `radius_mm`, `width_mm`). Use `shapes: [...]` for
several, `layer: n` to draw a body nearer the viewer. `symmetry_count: n` on
a body says it looks the same after 1/n of a turn about its pivot (a hexagonal
hub: 6), so the cycle gate accepts a turn of 1/n; the gate checks the claim
against the points of the drawing.

**Joints**

| type | meaning | fields |
|---|---|---|
| `revolute` | pin | `at` |
| `prismatic` | slide without turning; second body moves along `axis` of the first | `at`, `axis: [P, Q]` |
| `pin_in_slot` | a pin of the second body rides in a straight slot of the first | `at`, `axis` |
| `fixed` | weld | |
| `spin` | second body spins about an in-plane axis (screws, worms) | `axis` |
| `gear_mesh` | two gears; `carrier` holds their centres (default ground) | `at: [A, B]`, `teeth: [na, nb]`, `internal` |
| `rack_mesh` | pinion (first) and rack (second) | `at`, `teeth`, `module_mm`, `axis` (pitch line, one pitch radius from the centre) |
| `belt` | belt, chain or cable loop | `at`, `radii_mm`, `crossed`, `style` |
| `belt_loop` | belt, chain or cable over any number of pulleys, some of them on moving bodies (tensioner arm, gantry); no `between` | `pulleys` (each `body`, `at`, `radius_mm`, `side: inside \| outside`), `style` |
| `screw` | spin body drives a nut | `lead_mm`, `hand` |
| `worm_mesh` | spin body drives a wheel | `at`, `starts`, `teeth` |
| `cam_contact` | disc cam (first) and translating follower (second, which also needs a `prismatic` joint) | `at`, `tip`, `follower`, `base_radius_mm`, `roller_radius_mm`, `segments` |
| `geneva_slot` | crank pin (first) steps a slotted wheel (second) | `at: [A, B]`, `slots`, `pin`; centre distance must be crank radius / sin(180/slots) |
| `ratchet`, `pawl` | one-way stepping | see `cam_intermittent/ratchet_and_pawl` |
| `one_way` | the driver (first) moves the follower one way only: a roller clutch, or with `pitch_deg` / `pitch_mm` a ratchet | `direction`, `axis`, `carrier`, `when` |
| `slip` | the follower moves with the driver between two stops; at a stop the driver slips | `stops_deg` or `stops_mm`, `axis`, `carrier`, `when` |
| `clutch` | the follower moves with the driver while `when` holds; with `dogs: n` it locks only on a dog gap, waiting for the next one | `when`, `dogs`, `axis`, `carrier` |
| `intermittent_mesh` | a gear with teeth over part of its rim (first) steps a full gear | `at: [A, B]`, `teeth: [na, nb]`, `mesh_teeth` |
| `barrel_cam` | a groove round a drum (first, a `spin` body) slides a follower (second, on a `prismatic` joint parallel to the drum) by a motion law | `segments` with `lift_mm` |
| `scroll` | a scroll plate (first, turning about `at`) moves a jaw (second, on a `prismatic` joint through the centre) by `lead_mm` per turn | `at`, `lead_mm`, `hand`, `carrier` |
| `pressed` | a spring or gravity pushes the follower (second, on its `revolute`, `flexure` or `prismatic` joint to the first) one way; outlines of other bodies push it back | `direction`, `travel_deg` or `travel_mm`, `contacts` (each `follower` and `other`: `points`, `radius_mm`, `closed`; `other` also `body`) |
| `flexure` | pivot with a spring and a strain limit | `at`, `model`, `thickness_mm`, `width_mm`, `length_mm` or `radius_mm`, `modulus_mpa`, `max_strain_percent`, `strips` |
| `beam` | a slender elastic strip clamped to the first body at `start` and to the second at `end` (or pinned there with `tip: pinned`); solved for its bent shape of least energy | `start`, `end`, `tip`, one of `rise_mm`, `sweep_deg`, `tangents_deg`, `thickness_mm`, `width_mm`, `modulus_mpa`, `max_strain_percent`, `segments` |
| `profile` | a pin of the second body stays on a profile of the first: a height over a `line` or a radius about a `center`, through `points` joined smoothly; `one_sided: true` makes it a contact that pushes but never pulls (beam mechanisms only) | `at`, `line` or `center`, `points`, `period_deg`, `one_sided` |
| `tendon` | a puller (second body, on a `prismatic` joint) moves by `offset_mm` times the turn of `between[1]` relative to `between[0]`; `route` draws the cord as a cable through (body, point) pairs | `puller`, `at`, `axis`, `offset_mm`, `route` |

**Drivers.** One per degree of freedom, on a `revolute`, `prismatic`
(`range_mm`) or `spin` joint, named by index or `id`. A range of whole turns
with the default `wave: linear` goes round and round; any other range goes
there and back. Use `wave: sine` to go there and back over whole turns.
`range_deg: auto` swings a flexure to its strain limit. After one cycle every
body must be back where it started (a gear may have turned by whole teeth).

**Outputs**: `rotation` (turn since the reference pose; `relative_to`
optional; also on `travel`, to measure along an axis fixed in a moving body), `direction` (absolute direction of `points`), `travel` (`point`
along `axis`), `x`, `y`, `distance`, `spin`. Names end in `_deg` or `_mm`.

## Spatial mechanisms (`solver: spatial`)

A spatial description is the same drawing in space: points are `[x, y, z]`
in millimetres with z up, and the model is in `docs/kinematics/spatial.md`.
What differs:

- **Points.** `mid`, `lerp`, `along`, `dist` and `offset(p, dx, dy, dz)` work
  on spatial points; `polar(o, r, a)` and `rot(p, c, a)` work in the
  horizontal plane (about a vertical axis through `c`); `rotx(p, c, a)` and
  `roty(p, c, a)` turn about a line through `c` along x or y; `z(p)` reads a
  height. Planar-only helpers (`intersect`, `line_circle`, `perp`, `mirror`,
  `angle`) see only x and y.
- **Shapes.** `bar: [P, Q]` (a round rod, `width_mm` optional),
  `plate: [P, Q, R, …]` (a flat convex polygon; its points must be in one
  plane and are joined in the order given, so list them round the outline), `disc` with `axis: [P, Q]` (a disc square to that line; `spokes: n`
  adds marks that show it turning), `disc` without `axis` (a ball), and
  `bevel: {center, apex, teeth, module_mm, face_mm, mark}` (a straight bevel
  gear with its teeth: `center` is the middle of the pitch circle at the large
  end, `apex` where the shafts cross; teeth of meshing gears are put in step
  through their `gear_mesh`). Nothing else. Shapes only draw.
- **Joints.**

| type | meaning | fields |
|---|---|---|
| `revolute` | a hinge about a line | `at`, `axis: [P, Q]` (required) |
| `prismatic` | a slide along a line, no turning | `at`, `axis` |
| `spherical` | a ball joint | `at` |
| `fixed` | a weld | |
| `rod` | a bar with a ball joint at each end; not a body; a driver that names it changes its length; `free: true` is a taut cable that constrains nothing | `at: [P on first, Q on second]`, `free`, `style: rod \| cable`, `width_mm` |
| `gear_mesh` | bevel gears: no slip at the pitch point | `at: [A, B]` (centres), `teeth`, `carrier`, `axes: [[P, Q], [R, S]]`, `pitch` |
| `couple` | sum of coefficient × joint coordinate stays zero (radians and millimetres); no `between` | `terms: [[joint_id, coefficient], …]` |
| `arc` | a pre-curved tube leaving a guide (first body) and carrying the second | `start`, `end`, `axis`, `toward`, `radius_mm`, `length_mm`, `extend` (a prismatic joint id), `turn` (a revolute joint id) |

  Give every joint an `id`: drivers, `couple`, `arc` and `joint` outputs name
  joints by id. A body between two ball joints spins freely about their line
  and fails the mobility gate: use a `rod`. A ball-and-socket wrist is three
  revolute joints with small bodies between them.
- **Drivers** name a `revolute` or `prismatic` joint or a `rod` (`range_mm`,
  the change of its length). With several drivers use `wave: keyframes` (or
  sines) so that every input returns to its start.
- **Outputs**: `x`, `y`, `z`, `distance`, `travel` (along an `axis` fixed in
  the ground or in `relative_to`), `joint` (`joint: id`, the joint's
  coordinate since the reference pose in `_deg` or `_mm`; `minus: id`
  subtracts another joint's), `angle` (between the vector `points` of `body`
  and the vector `axis` of `relative_to` or the ground, 0 to 180: keep it
  away from 0, where it has a corner).
- **View.** `view: {azimuth_deg: -60, elevation_deg: 25}` places the viewer;
  there is no `plate` and no `layer`. Choose a view in which no two axes
  hide each other.
- **`dof`** is the number of inputs, up to 16.
- With several inputs no speed ratio is computed; check positions
  (`outputs.<name>.min|max|stroke`). Traces report `width_mm` (x),
  `depth_mm` (y), `height_mm` (z) and `out_of_plane_mm`.

Start from `coupling_guide/universal_joint` (one loop), `arm/delta_robot`
(rods), `arm/six_axis_articulated` (keyframed inputs), `gear/bevel_differential`
(meshes) or `arm/concentric_tube_robot` (`arc`).

## What the build computes

`junkyard simulate <id> --json` prints the computed block. Common paths for
`checks`: `outputs.<name>.min|max|stroke|at_min|at_max|net_per_cycle`,
`ratios.<body>.value` (turns per input turn), `ratios.<body>.slide.value` (mm
per input radian), `quick_return_ratio`, `four_bar.class`,
`transmission_angle_deg.min|max`, `traces.<name>.length_mm|width_mm|height_mm|
straight_fraction`, `cams.0.max_lift_mm`, `genevas.0.step_deg`,
`flexures.0.…`, `elastic.beams.0.peak_strain_percent`,
`elastic.input_stiffness_n_per_mm`, `elastic.input_effort_n.max`,
`outputs.<name>.velocity_ratio.start` (output speed per input speed in the
reference pose). Angles of `at_min`/`at_max` are input values counted from the
reference pose.

## Gates

`mobility` (degrees of freedom on every frame equal `dof`), `closure`,
`continuity` (no branch flip), `cycle`, `closed_form`, `frame`, `contact`
(cams), `text`. A failed gate says which variant failed and why. Never widen a
tolerance or delete a check to pass: change the geometry or the range.

## `README.md`

Seven sections, in this order: What it does, How it works, Typical uses,
Choosing parameters, Strengths, Watch out for, Alternatives. 150 to 300 words
in total. Plain words, written fresh, no web addresses, no mention of where the
mechanism was found, and none of the words "tested", "proven", "validated",
"verified".

## Notes from the first 50

- **Ratchet and pawl.** A `ratchet` joint takes `wheel`, `teeth`, `direction`
  (1 or -1) and `lift_deg`; a `pawl` joint holds the wheel against return. The
  reference pose is "pawl hard against a tooth". Put the overtravel of the
  driving arm on the return side (a negative range start). `lift_deg` is not
  tied to `direction`: a pawl that trails the tooth face needs a negative
  value. The `ratchet` shape puts tooth faces at whole pitches from 0°.
- **Crossed loops.** The side picked by `intersect` decides the assembly
  branch; the closed-form check is what catches the wrong one.
- **Angles near ±180°** jump by 360°: measure a direction that stays away
  from the cut.
- **A quantity that is exactly 0** cannot be checked within a percentage;
  check a speed ratio or a path length instead.
- **Inputs that do not turn fully.** With `wave: sine`, several `cycles` or
  two drivers, extremes are taken over the whole cycle at the sampled frames
  (not refined between frames).
- **Shapes.** `disc` shapes get marker holes; `slot` shapes are drawn unfilled
  on top; `plate` corners are rounded, so sharp tips look blunt.
- `junkyard simulate` answers only for mechanisms that have built; use
  `junkyard build --only <id>` to see why one fails.
- The 150 to 300 words count the section bodies, not the headings.

## Notes from step 2C: events

- **Grips.** `one_way`, `slip` and `clutch` are grips: the first body drives
  the second, turning about a common axis, or along `axis` for a straight
  one. Several grips may name the same follower; the first in the file whose
  `when` holds moves it, and with none it stays where it is (a brake, a
  closed clamp in the housing). `when` names a revolute or prismatic joint and
  limits in its unit (`min_mm`, `max_deg`, …), from the reference pose.
- **Schedules.** Drive the controls with `wave: keyframes`. Two closed
  `clutch` grips that pull the follower different ways are refused (the
  closure gate fails): close one, open the other, and only then move. A grip
  closes at the first step where its control passes the limit, so put the
  crossing in the middle of a ramp, where nothing else moves.
- **Seamless loops.** A record whose output keeps advancing needs a cycle that
  brings it back, or a body that looks the same after its step: reverse it
  (the linear ratchet and the inchworm walk out and back), give the body
  `symmetry_count`, or step a gear by whole teeth.
- **Dogs.** A `clutch` with `dogs` closed out of line holds the follower until
  the driver brings the next gap round, then locks without a jump.
- **`backdrivable`** is `true` when pushing the output moves the input over
  most of the cycle; dead points are a caveat for the README, not a reason
  for `false`. Use `false` only where the mechanism locks (worm, ratchet,
  Geneva wheel at rest, cams with dwells) and `null` where it depends on
  friction or lead (screws).
## Notes from step 2C: cams and latches

- **`pressed`.** The follower moves as far towards `direction` as it can
  without overlapping any of its `contacts`, starting from where it was: a
  ball drops into a notch, a hook rides up a bevel and snaps back, jaws close
  on a part. Outlines are chains of named points thickened by `radius_mm`:
  one point is a disc, two a rounded bar. Give solid parts a `closed` outline;
  two bare open lines can pass through each other between steps. The joint
  remembers where the follower was, so its record steps (no smoothness test).
- **One part per contact.** Two `pressed` followers that push on each other
  have no defined answer (which one gives way?). Let one of them be driven,
  or carry a payload with a `clutch` gated by the joint that locks it, as the
  tool changer and the grapple do.
- **Exact checks.** When a follower tilts as it is pushed (collet fingers,
  latch hooks, jaws on a cam), the contact moves to a corner and the
  textbook formula is off by several percent. Solve the triangle in
  `derived` and check against that; the build publishes the formula.
- **Tooth counts.** A standard 20 degree pinion undercuts below 17 teeth; say
  so when a default is smaller.
- A planar `plate` is drawn as the convex hull of its points: build an L or a
  fork from several rectangles.
- The `belt` joint wraps exactly two pulleys on one carrier. For more
  pulleys, or pulleys on moving bodies, use `belt_loop`: list the pulleys
  counter-clockwise in the order the belt meets them, the first one an
  ordinary pulley inside the loop; mark back-side idlers `side: outside`.
  Each pulley needs a `revolute` joint at its `at`; a pulley without one is a
  clamp, where the belt is fixed to that body (give it `radius_mm: 0` for a
  point clamp). The belt neither slips nor stretches, so a loop over moving
  pulleys must keep its length by geometry or leave a body free to take it up
  (a tensioner arm). See `flexible_drive/belt_tensioner` and
  `flexible_drive/corexy`.

## Notes from step 2C: beams

- **Beams** are cut into `segments` rigid pieces joined by hinge springs (EI
  over the piece length) and solved for the shape of least stored energy, in
  the strip's own length (the strip does not stretch). The hidden pieces are
  not bodies you can name; give each strip's ends their own bodies. A beam
  must be slender (thickness at most a quarter of its length). The model and
  its error are in `docs/kinematics/beams.md`.
- **Mobility** of a beam mechanism counts the inputs plus every way the
  bodies could move that no spring resists. Mount every free body on at least
  two beams, or on one beam and a joint.
- **Exact checks** for beams: in the reference pose, strips that keep their
  length fix the velocities, so `velocity_ratio.start` has a closed form
  (crossed strips, the trailing edge, the distributed gripper); stiffness at
  rest (`elastic.input_stiffness_*`) follows small-deflection beam theory to
  about 1/(4 N²). Strain and stroke checks at large deflection need the
  corrections written out in `derived` (see the snap-fit and the snap-fit
  gripper).
- **Snap-through** under a driven input is followed while an equilibrium
  exists nearby: a bistable beam driven by its centre passes its hump, and an
  unstable equilibrium is never kept. A shape that ceases to exist (a pawl
  slipping off a tooth face) stops the solve. The continuity gate judges only
  the named bodies.
- **Contacts.** `profile` with `one_sided: true` needs beams. Extremes of
  outputs of such mechanisms are taken at the sampled frames, not fitted:
  keep a short flat (a land on a tooth) where a check reads a maximum.
- **Drivers turn counter-clockwise** and slide towards larger values: a
  `range_deg` must go from low to high, so mirror the design if the free
  direction is clockwise.

