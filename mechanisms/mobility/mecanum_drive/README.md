## What it does

Moves a wheeled base forwards, sideways or round on the spot without steering a wheel; only the speeds of its four wheels change.

## How it works

Each wheel carries a ring of free rollers set at 45 degrees to its axle. A roller grips the floor along its own axis and rolls freely across it, so a turning wheel pushes the base along a diagonal. Wheels on opposite corners have rollers lying the same way; neighbours are mirrored. With all four turning forwards the sideways parts cancel; with the two diagonal pairs turning in opposite senses the base moves sideways. Each wheel turns by the forward travel plus or minus the sideways travel, divided by its radius.

The plate, a top view, moves the base round a circle without turning it and computes the angle each wheel must turn; each floor contact is written as a screw relation along the axis of the roller on the floor. A real base has four motors and three freedoms. Turning of the base and slip of the rollers are left out.

## Typical uses

Factory transport platforms that dock sideways, mobile manipulator bases, and competition robots.

## Choosing parameters

A wider track and a longer wheelbase slow the turn on the spot. All four wheels must stay loaded, so fit a suspension or a frame that can twist.

## Strengths

Free motion in the plane from four fixed wheel mounts, with no steering gear.

## Watch out for

A wheel that lifts or slips changes the motion, so position worked out from wheel angles drifts. In sideways travel the wheels push partly against each other, which costs traction. The rollers collect dirt and run roughly on uneven ground.

## Alternatives

Two driven wheels are simpler but cannot move sideways. Three omni wheels give the same freedom with one motor less.
