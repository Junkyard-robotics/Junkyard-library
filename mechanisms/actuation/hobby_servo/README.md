## What it does

Holds an output horn at a commanded angle within a limited swing. Motor, gears, angle sensor and control electronics sit together in one small case.

## How it works

A small motor turns a pinion. Several gear stages in series cut the speed and raise the torque; the last gear sits on the output shaft, which carries the horn outside the case. A sensor on the output shaft, usually a potentiometer, reports its angle. The electronics compare that with the commanded angle, sent as the width of a repeating pulse, and drive the motor until the two agree. The overall gear ratio is the product of the stage ratios. The plate shows two equal stages and the horn swinging through its travel; real servos usually have three or four stages. The motor, sensor, electronics and end stops are left out.

## Typical uses

Control surfaces and steering of model aircraft and cars, joints of small robot arms and walkers, and pan and tilt heads.

## Choosing parameters

The force at the horn hole is the shaft torque divided by the horn length, so a longer horn gives more travel and less force. More reduction gives more torque and less speed. Pinions as small as these have fewer than 17 teeth, where a standard 20 degree tooth form is undercut; they need a corrected profile.

## Strengths

A complete position-controlled joint in one cheap part with three wires.

## Watch out for

Play in the gears and the resolution of the sensor limit accuracy. Travel is limited by the sensor and the end stops. A stalled servo overheats. Whether the horn can be turned by hand with the power off depends on the ratio and the motor.

## Alternatives

A gearmotor with an encoder for continuous rotation; a worm drive where the joint must hold without power.
