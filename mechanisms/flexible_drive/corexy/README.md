## What it does

Moves a carriage anywhere in a rectangle with two motors fixed to the frame and two long belts.

## How it works

A gantry slides front to back, and the carriage slides along it. Each belt is clamped to the carriage at both ends, runs out along the gantry to idlers at its ends, then round pulleys at the corners of the frame and over one motor. When the gantry moves, one stretch of each belt grows as another shrinks by the same amount, so the belt length stays the same. Turning both motors the same way moves the carriage along X; turning them in opposite senses moves it along Y. The carriage moves along X by the radius times half the sum of the motor angles, along Y by the radius times half their difference; the signs depend on which way the belts run. Here the carriage is driven round a square. The belts sit at two heights; the drawing shows them in one plane. Belt stretch and friction are left out.

## Typical uses

Desktop 3D printers, laser cutters and plotters.

## Choosing parameters

A smaller motor pulley gives finer steps and more force for less speed. The frame size sets the travel.

## Strengths

Neither motor rides on a moving axis, so the moving mass is small and fast moves are possible. Along X or Y both motors share the load.

## Watch out for

The two belts must have equal tension, or the gantry twists and the carriage moves off square. Long belts stretch and soften the carriage under load. Moves along X or Y need both motors at once, while a diagonal turns only one, so speed and force vary with direction.

## Alternatives

A Cartesian gantry with one motor per axis is simpler but carries a motor. An H-shaped single-belt layout uses one belt and pushes a twisting load on the gantry.
