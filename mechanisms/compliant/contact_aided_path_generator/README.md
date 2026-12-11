## What it does

Makes the tip of a flexible strip follow a path whose shape changes part way, because a fixed stop starts to hold the strip once it bends far enough.

## How it works

A slender strip stands up from a base. A slider pushes its tip from side to side; the tip rides in a slot in the slider, so it is free to drop as the strip bends. Pushed to the left, the whole strip bends as one cantilever and the tip drops gently. Pushed to the right, the middle of the strip soon meets a stop. From then on the stop holds the middle sideways, so the strip bends as two shorter spans: it becomes stiffer and the tip drops faster for the same push: the path has a corner in its curvature, and the two sides of the motion differ. The model finds the strip's bent shape of least stored energy on every frame; the stop pushes but never pulls, and friction against it is left out.

## Typical uses

Stiffening springs, one-sided flexure guides, compliant switches and grippers that change behaviour mid-stroke.

## Choosing parameters

The height of the stop and the gap decide when and how sharply the path changes: a smaller gap brings the change sooner, a higher stop makes the strip stiffer once it touches. The travel sets how far past the change the tip goes.

## Strengths

A change of path or stiffness with no extra joint, from one strip and a fixed stop.

## Watch out for

Rubbing at the stop adds friction and wear that the model leaves out. The change is abrupt, which can excite vibration in fast motion. Small changes in the gap shift the point where the path changes.

## Alternatives

A pinned linkage gives a fixed path without contact; a distributed compliant gripper keeps its bending smooth and even.
