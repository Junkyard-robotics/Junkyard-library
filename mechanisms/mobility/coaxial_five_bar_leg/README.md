## What it does

Places a foot in a plane with two motors that both sit on the hip axis. Turning the motors the same way swings the leg; turning them opposite ways makes it longer or shorter. Here they do both and the foot runs round a closed loop.

## How it works

Two upper links turn about the same hip axis, each on its own motor. A lower link is pinned to the end of each upper link, and the two lower links are pinned together at the foot. The four links form a diamond that is symmetric about the line from hip to foot. That line always bisects the angle between the upper links, and its length depends only on that angle.

## Typical uses

Small quadrupeds and jumping robots with direct-drive or low-ratio motors, bipeds and force-controlled test legs.

## Choosing parameters

Make the lower links longer than the upper links, so the diamond cannot collapse at any motor angle. In theory the leg length runs from the difference to the sum of the two link lengths; keep the working range inside those limits. A wider spread gives a shorter, more folded stance.

## Strengths

Both motors are fixed to the body, so the leg is light and can move fast. Both motors share the push along the leg. Swing and length are separate, simple combinations of the two motor angles.

## Watch out for

Near full stretch the leg can push no further and force control along the leg is lost. The force at the foot for a given motor torque changes strongly with leg length. Two shafts on one axis need nested bearings or a motor on each side of the leg.

## Alternatives

A five-bar linkage with separated motor pivots avoids the shared axis. A serial hip and knee leg has fewer links and a larger reach.
