## What it does

Opens and closes two pivoting fingers symmetrically from a single servo, like a pair of tongs whose two halves are geared together.

## How it works

Each finger is fixed to a gear, or to a sector of one, and the two gears are in mesh. They have the same number of teeth, so when the servo turns one finger through some angle the other turns through the same angle in the opposite sense. The tips therefore move apart or together on mirror image arcs and meet on the centre line. The gears are drawn as full circles; only the teeth near the mesh are needed.

## Typical uses

Hobby and teaching robot arms, small rover and drone claws, toy grabbers and light pick-up tools.

## Choosing parameters

The pivots are one pitch diameter apart. Longer fingers open wider and move faster at the tip for the same swing, but grip with less force, since tip force is servo torque shared between two fingers and divided by their length. Shape the fingers to lean inward so the tips meet when closed.

## Strengths

Very few parts, one actuator, symmetric motion without any linkage, and easy to print or laser-cut. Pushing the fingers apart turns the servo back.

## Watch out for

The fingers swing, so the contact faces are parallel at one opening only and a round part tends to be squeezed outward; add pads, a V notch or curved tips. The tips also move along the finger direction as they close, so the grip point shifts with part size. Tooth backlash leaves the driven finger loose.

## Alternatives

A rack-and-pinion gripper keeps the jaws parallel. A parallelogram linkage on each finger keeps the pads parallel with pin joints only.
