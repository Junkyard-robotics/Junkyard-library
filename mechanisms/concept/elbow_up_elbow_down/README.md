## What it does

Shows that a two-link arm can reach the same point in two ways. The plate draws both at once: two arms of equal lengths share a shoulder and a tip, one with its elbow above the line between them and one below. A real arm has a motor at each joint and two freedoms; the plate has one input, which slides the tip in and out along a straight line.

## How it works

Shoulder, elbow and tip form a triangle whose three sides are known: the two link lengths and the distance to the target. The triangle can be laid on either side of the line from shoulder to tip, which gives two elbow positions that are mirror images. The shoulder angles of the two solutions differ by twice the angle between the upper arm and that line. As the tip moves out, the triangle flattens and the two solutions close up; at full stretch they become one.

## Typical uses

Choosing a posture for SCARA and articulated arms, legs with knees that bend forwards or backwards, and avoiding an obstacle or a joint limit by taking the other branch.

## Choosing parameters

Longer links open the triangle wider at a given target, so the two elbows sit further apart. A controller normally keeps one branch for a whole move and picks the one that stays clear of limits and obstacles.

## Strengths

Two postures for one target give freedom to dodge obstacles and to keep joints inside their ranges.

## Watch out for

Changing branch means passing through the stretched pose, which is singular. A solver that jumps between branches makes the arm flip. Calibration errors show up differently in the two postures.

## Alternatives

A five-bar arm uses both branches together as one closed chain. A sliding axis in place of the elbow has a single solution.
