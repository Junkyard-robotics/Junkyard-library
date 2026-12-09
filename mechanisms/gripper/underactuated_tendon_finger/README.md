## What it does

Closes a finger of two segments with one tendon and one actuator. The finger wraps round objects of different shapes because the tendon travel is free to divide itself between the two joints.

## How it works

The tendon comes up from the actuator, passes over a free pulley on the axis of the first joint and ends on a pulley fixed to the fingertip segment. The length pulled in equals the first pulley radius times the first joint angle plus the second pulley radius times the second joint angle. One pull therefore leaves two joint angles open: light return springs and contact decide the split. Typically the whole finger swings until the first segment meets the object, then the fingertip segment curls on. The model has no contact and no springs: the first joint angle is given as a second input in step with the pull, so the drawing shows both joints closing together, not that sequence.

## Typical uses

Adaptive robot hands and grippers, prosthetic hands, and grasping produce and irregular parts.

## Choosing parameters

The ratio of the two pulley radii, together with the spring stiffnesses, sets how the grip force is shared between the segments. A larger pulley at a joint gives that joint more torque per unit of tendon force and uses more travel per degree.

## Strengths

One actuator for several joints. The grasp adapts to the object without sensing. Light fingers.

## Watch out for

The pose is not fixed by the actuator alone, so precise fingertip placement is difficult. Unsuitable radius ratios can make the finger roll off the object. A tendon only pulls: opening needs springs or a second tendon. Friction in the tendon path weakens the far joint.

## Alternatives

A linkage finger closes along a fixed path. A fully actuated finger with a motor per joint gives control of every joint at higher cost and weight.
