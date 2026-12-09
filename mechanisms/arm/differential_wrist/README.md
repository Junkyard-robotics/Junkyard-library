## What it does

Gives the end of an arm two rotations, pitch and roll, from two motors that both stay on the fixed side of the joint.

## How it works

Two bevel gears face each other on the pitch axis, each driven by its own motor. A third bevel gear meshes with both. Its shaft is the roll axis, held in a yoke that swings about the pitch axis. If both side gears turn the same way at the same speed, the third gear is carried round bodily and the yoke pitches. If they turn opposite ways, the yoke stays put and the third gear spins. Pitch is half the sum of the two side gear angles, and roll is half their difference times the tooth ratio of side gear to output gear. The plate looks along the pitch axis. The rear side gear is drawn whole, the front one cut back to its hub, and the output gear is seen from the side: its roll shows only as moving marks. The meshes are written as tooth-count relations; tooth contact is not modelled. The side gears swing equally, a quarter cycle apart.

## Typical uses

Wrists and shoulders of robot arms and other compact two-axis joints.

## Choosing parameters

The roll gain is side teeth over output teeth. Size the teeth for the torque of both motors together.

## Strengths

Neither motor rides on the moving part, so the wrist is light. For pure pitch or pure roll the two motors add their torque.

## Watch out for

The motions are coupled: each motor moves both axes, so the controller must mix the commands. The backlash of both meshes reaches the output.

## Alternatives

Two joints in series are simpler to control but carry the second motor on the first axis. One bevel pair serves a single axis.
