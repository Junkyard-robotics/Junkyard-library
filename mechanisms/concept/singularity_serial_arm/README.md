## What it does

Shows a pose in which an arm loses one direction of tip motion. The plate moves the tip of a two-joint arm out and back along an arch. Each time the elbow passes through straight, the tip touches the edge of its working area and turns back.

## How it works

The distance from shoulder to tip depends only on the elbow angle. It is greatest, the sum of the two lengths, with the elbow straight, and near that pose it hardly changes when the elbow turns. Both joints then move the tip in the same direction, square to the arm, and neither can move it along the arm. To pull the tip straight inwards at a steady speed the elbow would have to start infinitely fast. The same happens when the forearm folds back onto the upper arm.

## Typical uses

The idea matters when planning any arm path: straight tip moves near full stretch, wrists whose axes line up, and parallel robots at the edge of their range.

## Choosing parameters

Choose the lengths so the task sits well inside the reachable ring, with the elbow bent between about 30 and 150 degrees. Equal lengths let the tip reach the shoulder, but that point is singular too.

## Strengths

A stretched arm carries a load along its length with almost no joint torque, which legs and cranes exploit.

## Watch out for

Close to the pose, small tip moves along the arm ask for very high joint speeds, and controllers that follow a tip path can jerk or stop. The arm can leave the pose bent either way, so a path through it is ambiguous.

## Alternatives

Stay away from the boundary with a longer arm, add a redundant joint, or plan the move in joint angles. A five-bar arm trades reach for stiffness.
