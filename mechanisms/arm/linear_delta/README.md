## What it does

Moves a small platform in three directions without letting it tilt or turn. The three motors only push carriages up and down fixed vertical rails.

## How it works

Three rails stand 120 degrees apart. Each carriage holds two parallel rods of equal length, with a ball joint at every end, that reach inwards to the platform. A pair of rods and the two joint lines it connects form a parallelogram, so the platform edge stays parallel to the carriage; three such pairs keep the whole platform level. Raising all carriages by the same amount lifts the platform by that amount. Raising one carriage alone pulls the platform towards that rail and lifts it a little. The cycle shows a straight lift, one carriage alone, then a loop.

## Typical uses

Delta 3D printers, small pick-and-place machines, dispensing heads and tall, narrow positioning stages.

## Choosing parameters

Rods of about 0.7 to 0.8 times the rail circle diameter give a wide flat area. Longer rods stand steeper: the area grows but sideways accuracy and stiffness fall. A small platform reaches closer to the rails. Rail length adds working height one for one.

## Strengths

All motors are fixed and the moving parts are light, so it can accelerate hard. Three identical axes. Height is limited only by the rails.

## Watch out for

Carriage positions for a wanted point need a calculation at every step, and straight lines are made of many short moves. Sideways resolution changes across the area. The two rods of a pair must match in length, or the platform tilts as it moves. A rod that comes level with the platform, or in line with a rail, loses control; the model does not check rod collisions.

## Alternatives

A delta robot with swinging arms is quicker over a wide, shallow space. A SCARA arm covers a wide flat area and can turn the tool.
