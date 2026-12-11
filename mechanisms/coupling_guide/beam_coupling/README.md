## What it does

Joins two shafts that are not quite in line, so one turns the other without play, while bending to take up a small angle between them.

## How it works

The coupling is one piece of metal: a hub on each shaft and, between them, a tube with a helical slot cut round it. The slot leaves a coiled beam that bends easily but is much stiffer in twist, so the turn passes through without backlash. When the shafts meet at an angle, the slotted section bends into a gentle arc. The plate is a side view: the output shaft turns in a bearing on a yoke that tilts about the middle of the flexible section, and the model finds the bent shape of least stored energy, letting the coil give a little lengthwise. The slotted tube is modelled as a flat strip of the same bending stiffness, and the animation sweeps the angle between the shafts; their turning, out of the plate, is not drawn.

## Typical uses

Encoders, small servo and stepper drives, lead screws on desktop machines, instruments and pumps.

## Choosing parameters

A longer flexible section, or a thinner coil, bends more easily and lowers the strain and the load on the bearings, but winds up more in twist. On a turning shaft the bend reverses every turn, so fatigue sets the limit; the strain computed here is only a rough guide to it.

## Strengths

No play, no wear, no lubrication, and a single part that is cheap to make.

## Watch out for

It takes only small angles and very small offsets; beyond them it cracks quickly. Twist wind-up makes it a poor choice for high torque or stiff servo loops. Every misalignment pushes sideways on the shaft bearings.

## Alternatives

An Oldham coupling takes larger parallel offsets; a universal joint takes large angles; a bellows coupling is stiffer in twist.
