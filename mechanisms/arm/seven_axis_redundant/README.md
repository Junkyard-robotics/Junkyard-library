## What it does

Places and aims a tool like a six-axis arm, with one joint to spare. The spare freedom lets the elbow move while the hand stays exactly where it is.

## How it works

Three joints at the shoulder have axes that meet in one point, as in a ball joint. The elbow is a single hinge. Three more joints meet in a point at the wrist. A tool pose needs six numbers and the arm has seven, so one freedom is left over. Shoulder centre, elbow and wrist centre form a triangle with fixed sides; the triangle can turn about its base, the line from shoulder to wrist. In this model the hand is welded to a post, which leaves exactly that one freedom. The upper-arm roll is driven through a full turn; the other six joints follow and the elbow runs round a circle.

## Typical uses

Reaching round obstacles, working inside car bodies and cabinets, arms that share a bench with people, and humanoid arms.

## Choosing parameters

The elbow circle is largest when the wrist is near the shoulder and shrinks to nothing as the arm straightens. Similar upper arm and forearm lengths keep the circle central between shoulder and wrist.

## Strengths

The elbow can dodge obstacles, stay away from joint limits and avoid poses where the arm loses a direction of motion, all without disturbing the tool.

## Watch out for

One more motor and gearbox to carry and pay for. The controller must choose the elbow position by some extra rule. On a real arm, joint limits and the arm's own body cut the circle to an arc; the model leaves out limits, collisions and forces, and shows a hand that does not move at all.

## Alternatives

A six-axis arm is simpler where the elbow has room. A SCARA arm suits flat work from above.
