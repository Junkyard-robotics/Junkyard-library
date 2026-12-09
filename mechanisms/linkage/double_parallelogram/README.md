## What it does

Carries a tool or platform to any point of a plane region while keeping it at a fixed orientation. Two rotary inputs set the position; nothing has to correct the tilt.

## How it works

The upper arm and a link of equal length beside it join the frame to an elbow plate. They form a parallelogram, so the elbow plate moves on a circle without turning. The forearm and a second link join the elbow plate to the end plate in a second parallelogram, so the end plate does not turn either. Shoulder and elbow move independently, which gives two freedoms. The model swings the shoulder once and the elbow twice per cycle.

## Typical uses

Palletising robot arms, balanced desk lamps and monitor arms, drafting machines, camera cranes, manipulators that keep a load level.

## Choosing parameters

The arm lengths set the reach, as in any two-link arm. The offset between each arm and its link sets how well the end plate resists a tilting moment: wider is stiffer. Arrange each offset so that its arm never lines up with it inside the working range.

## Strengths

Orientation is held by geometry alone, with no extra motor or sensor. The elbow angle is measured from a plate that never turns, so it sets the forearm direction directly. Pin joints only.

## Watch out for

When an arm lines up with the offset of its parallelogram, that parallelogram can fold into its crossed form and the plate is free to tilt. Unequal link lengths make the end plate nod as it moves. Each parallelogram adds pins, and their play adds up at the tool.

## Alternatives

A single parallelogram does the same along one arc. A belt or chain between equal pulleys keeps orientation without the folding positions. A serial arm with a wrist motor can also change the orientation at will.
