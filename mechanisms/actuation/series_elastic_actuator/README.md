## What it does

Drives a joint through a deliberately soft spring, so that the output torque can be measured and controlled from the spring's twist and shocks are cushioned before they reach the gears.

## How it works

A motor turns a pinion, which turns a larger hub gear more slowly. The hub does not carry the output arm directly: a spring of known stiffness joins the two. Whatever torque the arm carries twists the spring by that torque divided by the stiffness. Sensors on both sides of the spring give the twist and therefore the torque. Here the spring is a four-spoke flexure on the hub axis. The model has two inputs, the motor angle and the spring twist; a real actuator has one motor, and the load sets the twist. No forces are applied: the plate swings the motor and, in step with it, twists the spring to its strain limit, so the arm lags the hub. Sensors and control are left out.

## Typical uses

Joints of legged and humanoid robots, collaborative arms, exoskeletons and rehabilitation devices.

## Choosing parameters

A softer spring gives finer torque resolution and more cushioning but lowers the speed at which force can be controlled. The largest torque the spring can carry is its stiffness times the twist at the strain limit. Thicker or shorter spokes are stiffer and twist less.

## Strengths

Good force control from an ordinary geared motor. The spring cushions impacts and can store and return energy.

## Watch out for

The spring lowers position stiffness and control bandwidth, and it can oscillate with the load. The limit shown is a computed strain limit, not a fatigue life.

## Alternatives

A rigid geared drive is stiffer and simpler. A low-ratio drive can control torque through motor current.
