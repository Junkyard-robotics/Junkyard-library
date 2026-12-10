## What it does

Holds a shaft still whenever the power is off and lets it turn only while a solenoid is energised. Here it holds a hoist drum: the motor raises the load, the brake holds it at the top, the motor lowers it, and the brake holds it again.

## How it works

Two shoe arms pivot below the drum, one each side, with a pad facing the drum. Their upper ends carry pins that run in two slanted slots of a plunger. A spring pushes the plunger down; the slots then draw the tops of the arms together and press the pads on the drum, so friction holds the shaft. When the solenoid is switched on it lifts the plunger against the spring, the slots push the arm tops apart, and the pads leave the drum. The drawing shows the movements only: spring, solenoid, rope and load are not drawn, no friction is computed, and the drum stands still because its motor is scheduled to stop while the shoes are on.

## Typical uses

Lift hoist machines, cranes and winches, and other drums that must stay put when switched off; servo motors use the same idea with a spring-pressed disc.

## Choosing parameters

The holding torque is the spring force times the friction coefficient times the drum radius, multiplied up by the lever ratio of the arms and the slope of the slots, here 45 degrees. The plunger lift sets the running clearance of the pads.

## Strengths

Safe by default: a power failure applies the brake.

## Watch out for

The solenoid must overcome the full spring force. A holding brake is not meant to stop a moving load often; used that way it overheats and fades.

## Alternatives

A self-locking worm drive holds a load with no extra part but cannot be released; a ratchet and pawl holds one way only and is noisier.
