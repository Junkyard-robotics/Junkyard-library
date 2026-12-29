## What it does

Lets a person guide a remote arm by moving a small copy of it. The follower's tool repeats the path of the leader's handle, enlarged by the size ratio of the two arms.

## How it works

Both arms have the same layout: a waist turning about a vertical axis, then a shoulder and an elbow about horizontal axes. The person holds the handle of the leader and moves it freely. Each follower joint is kept at the same angle as the matching leader joint. Equal angles make the two arms similar figures, so every distance on the follower is the leader's distance times the scale. Here the copying is stated as three joint-to-joint relations; the sensors, motors and controller, or the cables and tapes, that make it hold are not computed.

## Typical uses

Handling material behind a shield, remote work in hazardous places, recording demonstrations for robot learning, and puppeteering animated figures.

## Choosing parameters

A scale above one enlarges the hand's motion and its errors alike; a scale of one keeps them equal. Match the leader's lengths to a comfortable hand range. Keep the elbow away from straight, where reach stops changing.

## Strengths

No path planning or inverse kinematics: the operator's hand does the thinking. Joint-to-joint copying has no singular computation, and the operator sees the follower's posture in the leader.

## Watch out for

The follower lags and may overshoot when it is heavy. Without force feedback the operator does not feel contact. Both arms must start in matching poses, and leader joint limits must lie inside the follower's.

## Alternatives

A pantograph copies and scales a flat path with links alone. A programmed six-axis arm replaces the operator for repeated tasks.
