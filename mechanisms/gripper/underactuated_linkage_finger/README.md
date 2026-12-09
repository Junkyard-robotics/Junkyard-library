## What it does

Wraps a two-phalanx finger around objects of different shapes using a single actuator. The finger settles by itself how much each joint bends, according to where it touches the object.

## How it works

The first phalanx pivots on the palm. An actuator link turns about the same axis and, through a coupler, pushes a short lever on the second phalanx. This closed loop has two freedoms but one actuator. In a real finger a light spring and a stop hold the tip straight, so the whole finger first swings as one piece. When the first phalanx meets the object it stops; the actuator link keeps turning, runs ahead of the phalanx and curls the tip until it also touches. The model has no contact, so it moves the two freedoms directly: the swing of the first phalanx, and the lead of the actuator link over it, a sixth of a cycle later.

## Typical uses

Adaptive robot hands, industrial adaptive grippers, prosthetic fingers, grasping of irregular or unknown objects.

## Choosing parameters

The ratio of actuator link to tip lever sets how fast the tip curls for a given lead, and how the actuator torque is shared between the phalanges. A longer first phalanx suits larger objects. Keep lever and coupler well away from a straight line at full curl.

## Strengths

One motor for several joints. Envelops the object and spreads the contact forces. Tolerant of position errors.

## Watch out for

The final posture depends on the object, so the fingertip position is not known from the motor angle alone. With unfavourable proportions the first phalanx can lift off and the finger slides off the object. The spring force is subtracted from the grip.

## Alternatives

A tendon over pulleys gives the same adaptation in less space. A fully actuated finger has a motor for each joint.
