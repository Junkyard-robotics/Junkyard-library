## What it does

Places a foot anywhere in a region of the leg's plane with two motors, one at the hip and one at the knee. Here the two joints swing a quarter of a cycle apart and the foot runs round a closed stepping loop.

## How it works

The thigh turns about the hip on the body. The shank turns about the knee at the end of the thigh. Hip, knee and foot form a triangle with two sides of fixed length, so the knee angle alone sets the distance from hip to foot, and the hip angle swings that whole triangle forwards and back. Any foot path inside the reach is made by commanding the two angles together.

## Typical uses

Quadruped and biped robots, hopping robots, exoskeletons and legged toys.

## Choosing parameters

Equal thigh and shank give the widest range of leg length and let the leg fold flat. Larger swings give a longer and higher step. Keep the working range of the knee away from straight, where the leg can no longer lengthen.

## Strengths

Few parts and only two pins. The reach is large for the folded size. The foot path is chosen in software and can change from step to step.

## Watch out for

The knee motor rides on the thigh, or needs a belt or rod from the body, which adds moving mass. With the knee nearly straight the foot loses speed and control along the leg. Motor torque for a given foot force changes strongly with the pose.

## Alternatives

A five-bar leg keeps both motors on the body. A crank-driven walking linkage needs one motor only, but its foot path is fixed.
