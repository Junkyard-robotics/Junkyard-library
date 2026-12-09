## What it does

Turns a joint with two tendons that pull against each other, as a pair of muscles does. The actuators sit away from the joint, and each one only ever pulls.

## How it works

A pulley is fixed to the moving link at the joint axis. One tendon wraps over the top of it and one under the bottom, and each runs back to its own actuator. Pulling the upper tendon turns the link one way while the lower actuator lets out the same length; pulling the lower one turns it back. The link turns by the tendon travel divided by the pulley radius. Pulling both at once does not move the joint: it raises the tension and removes slack. The plate shows stiff tendons and one pull; the second actuator simply follows.

## Typical uses

Robot fingers, wrists and hands, humanoid limbs with motors moved towards the body, surgical instruments, and muscle-like pneumatic drives.

## Choosing parameters

A larger pulley gives more torque for the same tendon force but needs more tendon travel for the same angle. The torque is the difference of the two tendon forces times the radius. Keep the pulley large enough for the tendon to bend round without fatigue.

## Strengths

Light moving links, because the actuators stay behind. No backlash while both tendons are taut. With tendons or springs that stiffen as they stretch, pulling both changes the joint stiffness in use.

## Watch out for

Two actuators for one joint. Tendons stretch, creep and wear, so tension must be kept up and position measured at the joint. If the moment arms are not equal and constant, one tendon goes slack or over-tight as the joint turns. Friction in tendon guides adds hysteresis.

## Alternatives

A closed cable loop on one motor is simpler but has fixed pretension. A motor and gears at the joint avoid tendons but add moving mass.
