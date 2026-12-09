## What it does

Lets a peg held by a robot find its way into a hole. The peg can shift sideways and tilt about a point near its own tip, so contact forces steer it straight instead of jamming it.

## How it works

Two flexure stages are stacked. The first is a parallelogram: two parallel links let an intermediate plate shift sideways without turning. The second is a trapezoid: two slanted links hang from that plate and carry the tool. Their centre lines meet at a point further down, and for small motions the tool can only turn about that point, the remote centre. With the peg tip there, a sideways push at the tip gives shift without tilt, and a turning moment gives tilt while the tip stays in place. Every pivot is a leaf hinge, modelled as a pin with a spring. The device is passive and has no actuator: the plate drives shift and tilt directly to show the two freedoms, and the contact with the hole is left out.

## Typical uses

Robotic peg-in-hole assembly: inserting pins, shafts and bearings with small clearance.

## Choosing parameters

The focus distance places the remote centre; it should lie at or near the tip of the peg, so a different peg length needs a different setting.

## Strengths

Purely mechanical and immediate: no sensor or control loop. It takes up sideways and angular error at once.

## Watch out for

It only helps with errors small enough for the chamfers to catch. The centre is exact only for small tilts; the computed tip position drifts slightly as the tilt grows. Real devices work in three dimensions, often with rubber-and-metal pads instead of hinges; the plate shows one plane.

## Alternatives

Force-controlled insertion with a sensor is more adaptable but slower. A pin-jointed remote-centre linkage suits driven tilting.
