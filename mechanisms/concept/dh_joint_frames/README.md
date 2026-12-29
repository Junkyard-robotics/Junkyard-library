## What it does

Shows a standard way to write down the geometry of an arm: one coordinate frame per link, placed by rule, so that four numbers per joint give the position of every link.

## How it works

Each frame has its z axis along a joint axis and its x axis along the common normal, the shortest line between that joint axis and the one before. The thin bars on the plate are these axes. Going from one frame to the next takes four steps: turn about z by the joint angle, move along z by the link offset, move along the new x by the link length, turn about x by the link twist. For a turning joint the angle is the variable and the other three are fixed by the shape of the link. Here two identical links swing on a fixed base.

## Typical uses

Describing a robot in a table, computing tool position from joint angles, comparing arm layouts, and feeding simulation and control software.

## Choosing parameters

Length and offset together set the distance between frame origins. A twist of 90 degrees puts successive axes square to each other; zero makes them parallel and the arm planar. Try the twist to see the second axis lean.

## Strengths

Four numbers per joint instead of six. The rule leaves little freedom, so two people usually arrive at the same table.

## Watch out for

Several variants of the convention exist; they number frames and order the four steps differently, so always say which one a table uses. Parallel axes have no unique common normal, and the offset is then a free choice. The plate has turning joints only; for a sliding joint the offset is the variable.

## Alternatives

The workspace plate shows where an arm reaches. The six-axis arm shows a complete chain.
