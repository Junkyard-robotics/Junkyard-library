## What it does

Compares the two basic ways an arm goes between two points. Two copies of one arm start and finish at the same points: one makes a joint move, the other a straight-line move.

## How it works

In a joint move each joint turns evenly from its start angle to its goal angle. That is usually the quickest move, but the tip follows whatever curve results. Here the elbow angle is the same at both ends, so only the shoulder turns and the tip swings along an arc about the shoulder. In a straight-line move the controller places the tip on the line between the points and solves the joint angles for every step. The chord passes closer to the shoulder than the arc, so the elbow folds and opens again while the shoulder turns unevenly. In the plate a slider on a fixed slot stands in for that controller, so the model has two inputs: one shoulder and the slider. Speeds and accelerations are left out.

## Typical uses

Joint moves for travel through free space between tasks. Straight-line moves for approaching and leaving a part, inserting, welding and gluing.

## Choosing parameters

The paths differ more as the angle between the points grows: the arc stands above its chord by the reach times one minus the cosine of half that angle.

## Strengths

A joint move always exists between two reachable poses, and singular poses do not disturb it. A straight-line move has a tip path known in advance.

## Watch out for

The tip of a joint move can swing wide and hit things. A straight line can leave the reachable area or pass near a singular pose, where joint speeds become very high, even when both ends are fine.

## Alternatives

Break a long move into joint moves through a few safe points.
