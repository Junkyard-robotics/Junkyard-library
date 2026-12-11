## What it does

Moves a tool to any point of a box-shaped space using three straight slides, one for each direction. The frame stands over the work and the tool comes down from above.

## How it works

Two parallel rails are fixed on legs. A bridge spans them and runs along them. A carriage runs along the bridge, at right angles to the rails. A vertical ram slides through the carriage and carries the tool at its lower end. Each slide moves the tool along one axis without disturbing the other two, so the three travels are the three coordinates. In the computed motion the bridge goes back and forth once while the carriage does so twice and the ram three times.

## Typical uses

Pick-and-place over pallets and conveyors, machine loading from above, dispensing, cutting tables, 3D printers, routers and measuring machines.

## Choosing parameters

Each travel is simply the size of the working box in that direction. A longer bridge sags and twists more, so span is usually the shorter horizontal axis. The ram needs clear height above the rails equal to its travel.

## Strengths

The same accuracy and stiffness everywhere in the box. Straight moves need no computed angles. Each axis can be sized on its own, and the rails can be made very long. The legs carry the load straight to the floor.

## Watch out for

The frame is larger than the space it serves and blocks access from the sides. A bridge driven at one end only can skew and jam; drive both ends or guide one rail loosely. The model treats the two rails as one slide and leaves out drives, belts or screws, and any wrist on the ram.

## Alternatives

A SCARA arm is faster on a small area. A CoreXY belt layout keeps two motors on the frame. A six-axis arm tilts the tool.
