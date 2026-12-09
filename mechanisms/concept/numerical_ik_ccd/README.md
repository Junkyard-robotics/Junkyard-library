## What it does

Finds joint angles that bring the tip of an arm to a target without solving an equation for the whole arm. The plate shows the first sweep on a three-joint arm.

## How it works

Take the last joint. Draw one line from it to the tip and one from it to the target, and turn the joint by the angle between them. The tip then lies on the line to the target. Do the same at the next joint towards the base, and so on to the first: that is one sweep. No step can increase the distance to the target, so repeated sweeps usually close in on a target within reach. Here the arm starts straight; the wrist turns, then the elbow, then the shoulder. The plate then undoes the three steps in reverse order to close its cycle, where the method would start a second sweep. Each joint is driven directly in its own time slot and holds in between; these timed inputs stand in for the program. Later sweeps, joint limits and the stopping test are left out.

## Typical uses

Arms with more joints than the task needs, snake arms, limbs of animated characters, and first guesses for a more exact solver.

## Choosing parameters

Starting at the last joint makes the far joints do most of the turning, so the chain tends to curl at its end.

## Strengths

Each step needs only the angle between two lines: no matrix and no derivative. Any number of joints will do.

## Watch out for

Progress slows close to the target. The pose found depends on the starting pose and the joint order. The direction the tip faces is not controlled.

## Alternatives

A closed formula serves arms with two or three joints. Jacobian methods move all joints together.
