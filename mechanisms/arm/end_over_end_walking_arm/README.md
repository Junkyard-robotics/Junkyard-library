## What it does

Moves itself across a structure. Each end of the arm carries a foot that can grip; one foot holds while the arm carries the other to a new hold.

## How it works

Two equal links join at an elbow, with an ankle at each end. The held foot provides a turn about its vertical axis and a pitch; the elbow and the free ankle also pitch. To step, the arm tips up about the held ankle, which lifts the free foot. It turns about the held foot while the elbow opens, then lowers the free foot flat onto the new hold. The free ankle counter-turns throughout, so that foot stays level. The plate shows one step and back. On the real machine the feet then swap roles: the foot just planted grips, the other lets go, and the walk continues. The solver cannot swap the held end within a cycle. The grippers are not modelled, nor is the free foot's own turn joint, idle in this step.

## Typical uses

Arms relocating along a space station, climbing robots on trusses, poles and steel frames, and inspection arms stepping between sockets.

## Choosing parameters

Longer links give longer steps but need more ankle torque. The planted span is twice the link length times the cosine of the fold angle. Space the holds within the spans the elbow can reach.

## Strengths

One arm both travels and works. It needs no rails or wheels, crosses gaps, and holds on in any orientation.

## Watch out for

The held ankle carries the whole arm at full stretch. Each new hold must be met in position and angle before gripping. Power and signals must pass through whichever foot is holding.

## Alternatives

An arm on a wheeled base is simpler on a floor. A fixed six-axis arm suffices when everything is within reach. Legs suit carrying a body.
