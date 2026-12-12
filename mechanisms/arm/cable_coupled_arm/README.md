## What it does

Moves a two-joint arm with motors that stay on the base. Cables carry each motor's turn out to its joint, so the links carry pulleys instead of motors.

## How it works

Motor 1 pulls a cable wound on a pulley fixed to the upper arm; the shoulder angle is the motor angle times motor radius over shoulder radius. Motor 2's cable takes a full turn round a free idler on the shoulder axis, then runs along the upper arm to a pulley fixed to the forearm. When the shoulder turns, the upper arm carries the cable round the idler: one run winds on, the other pays off, and that turns the elbow even with motor 2 at rest. The elbow angle is therefore motor 2's share minus the shoulder angle times idler radius over elbow radius. In the computed cycle motor 1 turns, then motor 2, then each returns. The cables are stated as two relations between angles; their stretch, tension and wrap limits are not computed, and the thin lines only mark their runs.

## Typical uses

Light, fast arms that work near people, haptic devices, robot fingers and wrists, and long slender arms for inspection.

## Choosing parameters

Small motor pulleys with large joint pulleys give reduction without gears. An idler equal to the elbow pulley keeps the forearm's direction in space fixed while only the shoulder moves.

## Strengths

Low moving mass, no backlash when the cables are preloaded, smooth and easily driven backwards.

## Watch out for

Cables stretch and creep, so they need tensioning and limit stiffness. Each further joint adds a cable past every earlier axis. Small pulleys shorten cable life.

## Alternatives

A three-joint arm with motors at the joints is simpler to control. A parallelogram arm brings the elbow drive down with rigid bars. A capstan drive serves a single axis.
