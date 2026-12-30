# Spatial mechanisms: the solver in space

The planar solver moves bodies in the plate. The spatial solver
(`src/junkyard/kin/spatial.py`, `solver: spatial`) moves them in space. This
page states the model, what is checked, how the picture is made and what is
left out.

## Model

Every body but the ground has six coordinates: where its reference origin is
and how it is turned. A pose is kept as the displacement of the origin and a
rotation matrix; Newton steps are a translation and a small rotation vector in
the world frame, so no angle set runs into a singular pose.

Joints remove freedoms as equations between two bodies:

| joint | equations | what they say |
|---|---|---|
| `revolute` | 5 | the two bodies share a point, and two directions square to the axis stay square to it |
| `prismatic` | 5 | a point stays on the axis line (2) and the bodies do not turn relative to each other (3) |
| `spherical` | 3 | the two bodies share a point |
| `fixed` | 6 | a shared point and no relative turn |
| `rod` | 1 | two points keep their distance; a driven rod's distance is the input |
| `gear_mesh` | 1 | no slip at the pitch point: pitch radius times turn is equal on both gears, each turn measured about the gear's own axis in the carrier |
| `couple` | 1 | a weighted sum of joint coordinates stays zero |
| `arc` | 6 | the tip body sits at the end of a circular arc of given radius whose length and roll are two joint coordinates |

A rod is not a body: a bar between two ball joints can spin about its own
line, and counting that as a freedom would hide a real one. The direction of
turning in a gear mesh is not declared; it follows from the pitch point, and
the compile step refuses a pitch point whose distances from the two axes do
not match the tooth counts.

Joint coordinates (the turn of a revolute joint, the travel of a prismatic
joint, the stretch of a rod) are measured from the reference pose. Turns are
counted through whole revolutions from one accepted step to the next.

## Solving

The inputs are moved from frame to frame; at each frame Newton's method
closes the equations starting from the previous pose, by least squares, so
redundant equations (a universal joint has three) do no harm. A step is
halved when Newton fails, or when a body would move more than a fifth of the
mechanism size or turn more than half a radian in one step; nine halvings
without success stop the solve.

On every frame the solver reports the largest joint error, the mobility
(six times the bodies, less the rank of the joint equations), the
conditioning with the drivers in place, and the velocity of every body per
unit of the first input.

## Gates

`mobility`, `closure` and `closed_form` are the planar ones. `continuity`
compares the directions of the velocity on consecutive frames, with turn
rates scaled by the mechanism size. `cycle` asks every body to return to its
starting place, and every point it is drawn with to land on a point it is
drawn with: a wheel with four spokes may come back a quarter turn on, a shaft
drawn as a bar along its own axis may have turned by any angle. `frame`
looks at the projected picture.

## Traced paths

A path in space is measured and compared in its own best plane (principal
axes), which is exact for a flat path. `computed.traces.<name>` adds
`width_mm`, `depth_mm`, `height_mm` along x, y, z and `out_of_plane_mm`, the
thickness of the path across that plane.

## The picture

The plate shows a parallel projection from the direction given by `view`
(azimuth round z from +x, elevation above the xy plane; z is up). Bars, rods
and tubes are projected to lines with round ends, plates and discs to
outlines, balls to dots. On every frame the items are drawn farthest first:
where two pictures overlap, a plate or disc goes behind whatever lies wholly
on the viewer's side of its plane, and otherwise the item whose middle is
farther goes first. Among the orders that respect every such pair the one
closest to the previous frame's is kept. The motion document lists the
projected items, the distinct orders and the order in force on each frame
(`space.items`, `space.order`, `space.order_at`), and
`render/svg.py`, `web/src/scripts/plate.js` and `render/png.py` draw exactly
that. The same document carries each body's shapes and pose in space
(`space.bodies`, `space.links`), from which the glTF model is built as true
solids, with z turned up.

## What it leaves out

Forces, friction, gravity and inertia; tooth contact (a bevel mesh is its
pitch point; the teeth of a `bevel` shape are drawn in step with it); collisions between bodies; joint limits other than the input
ranges; the stiffness of rods, cables and tubes. A `free` rod is a cable
assumed taut. An `arc` is a tube taken as rigid in bending once it leaves its
guide and as perfectly guided inside it; real concentric tubes share their
curvature according to their stiffness and twist along their length. A
`couple` states a relation without computing the belt, cable or controller
that makes it hold.
