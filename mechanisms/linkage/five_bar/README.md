## What it does

Places a tip anywhere inside a region of a plane using two motors that both stay on the frame. Here the motors swing a quarter of a cycle apart, and the tip runs round a closed loop.

## How it works

Two arms turn about two fixed pivots a short distance apart. A forearm is pinned to the end of each arm, and the two forearms are pinned together at the tip. With the frame, that makes a closed chain of five bars and five pins, which has two freedoms. Each pair of motor angles gives one tip position: the tip sits where two circles about the elbows cross.

## Typical uses

Fast pick-and-place arms, drawing and plotting machines, haptic handles, leg mechanisms for small walking robots with both motors in the body, and laser or probe positioners.

## Choosing parameters

Forearms longer than the arms give a wide working area without awkward poses. A small base keeps the area compact and nearly symmetric; a base of zero puts both motors on one axis. Keep the angle between the forearms at the tip well away from zero and from a straight line.

## Strengths

Both motors are fixed, so the moving parts are light and the tip can accelerate hard. The closed chain is stiffer than a serial arm of the same reach. Only pin joints.

## Watch out for

When a forearm lines up with its arm, or the two forearms line up with each other, the tip loses stiffness or the motors fight. The working area is smaller than that of a serial arm. Position depends on the angles in a non-linear way, so straight tip lines need computed motor angles.

## Alternatives

A serial two-link arm reaches further but carries the second motor on the first link. Two crossed linear axes give simple straight moves with more moving mass.
