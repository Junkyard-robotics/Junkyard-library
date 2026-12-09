## What it does

Moves a small platform in a plane with three freedoms, two of position and one of rotation, using three motors that all stay on the frame. Here the motors swing at different rates, so the platform shifts and turns at once.

## How it works

Three identical legs join three pivots on the frame to the three corners of the platform. Each leg is a crank turned by a motor and a link, with a pin at each end of the link, which makes three pins per leg. The three links together hold the platform at one position and one angle. Turning all three cranks by the same amount turns the platform about its centre without shifting it; unequal amounts also shift it.

## Typical uses

Fine alignment stages that need x, y and rotation, micro-positioners built with flexure hinges, and research on parallel robots.

## Choosing parameters

Place the legs evenly round the platform, so it behaves alike in every direction. Choose crank and link lengths so that every elbow stays clearly bent over the whole range. Keep the motion small compared with the link lengths.

## Strengths

All motors are fixed, so the moving parts are light. Three legs brace the platform from three sides, which makes it stiff. Leg errors partly average out instead of adding up along a chain.

## Watch out for

The working area is small for the size of the frame. Inside it there can be poses where the platform is no longer held, for example when the lines of the three links meet in one point, and poses where a leg is stretched straight. Finding the platform pose from the motor angles has several solutions.

## Alternatives

A serial three-joint arm has a far larger working area but carries its motors. A five-bar arm with two motors places a point without controlling its angle.
