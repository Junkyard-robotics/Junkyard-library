## What it does

Moves a platform in all six ways a rigid body can move: along three directions and turning about three axes. Six legs of adjustable length between a fixed base and the platform do all of it together.

## How it works

Each leg has a ball joint at both ends and a slide in the middle, so it only sets the distance between its two joints. Six such distances pin the platform completely. Lengthening all legs equally lifts the platform level; lengthening the legs on one side tilts it; lengthening every second leg and shortening the others twists it about the vertical. Finding leg lengths for a wanted pose is simple geometry; the reverse, done here by the solver, needs iteration. The cycle shown lifts, lowers, tilts and then twists.

## Typical uses

Flight and driving simulators, machine tool heads, telescope mirror supports, precise alignment stages and vibration tables.

## Choosing parameters

A platform smaller than the base is steadier. For the same stroke, longer legs give more sideways travel and twist, slightly less lift and tilt, and more height. Keep the joints in pairs, with the platform pairs turned 60 degrees from the base pairs: evenly spaced joints on both rings make the platform loose in twist.

## Strengths

Very stiff and strong for its weight, because the legs carry load along their length only. Errors of the legs do not add up as they do in a chain of joints. All motors sit near the base.

## Watch out for

Small working space and modest tilt angles compared with the footprint. Certain poses leave the platform free to move with all legs locked, and control degrades near them. Legs can collide at large tilts; the model does not check that, nor the joint angle limits.

## Alternatives

A six-axis articulated arm reaches much farther. A planar 3-RRR platform is enough for motion inside one plane.
