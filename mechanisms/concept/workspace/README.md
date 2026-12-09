## What it does

Shows the reachable workspace of an arm: the set of all points its tip can be brought to. The plate runs the tip of a two-joint arm over that whole area.

## How it works

The distance from shoulder to tip depends only on the elbow angle. With the elbow straight it is the sum of the two lengths: the outer edge. Fully folded, the law of cosines gives the smallest distance: the inner edge. The shoulder swings this range of distances round, so the area is a curved band between two arcs centred on the shoulder. Here the elbow folds and opens once while the shoulder sweeps six times. The plate shows the tip position only; the direction the tip faces, joint torques and collisions between the links are left out.

## Typical uses

Choosing link lengths and joint ranges, placing a robot relative to its work, and checking that every pick and place point can be reached.

## Choosing parameters

Longer links push the outer edge out. A larger fold angle pulls the inner edge in; with equal lengths and a full fold the tip reaches the shoulder. More shoulder travel widens the band. Put the task in the middle of the band.

## Strengths

The area follows from the lengths and joint limits alone, so it can be drawn before anything is built.

## Watch out for

Reaching a point does not mean reaching it facing a useful direction. On the outer edge the arm is straight and loses one direction of tip motion. An elbow that bends both ways reaches most points in two poses; one that bends one way only, as here, has a single pose for each.

## Alternatives

A gantry has a rectangular working area. A five-bar arm keeps both motors on the frame but reaches a smaller area.
