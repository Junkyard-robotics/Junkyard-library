## What it does

Moves a rod over a long distance in very small, exact steps. Here it takes two steps forward and two steps back, drawn about a thousand times larger than a real step.

## How it works

The rod passes through two clamps. The rear clamp is part of the housing; the front clamp sits on the end of a piezo stack, a column of ceramic layers that lengthens slightly under voltage. A step goes: close the front clamp, open the rear one, stretch the stack so the front clamp pushes the rod forward, close the rear clamp, open the front one, and let the stack shrink back. To reverse, the same moves run in the opposite order: stretch with the front clamp open, close it, open the rear, and shrink, pulling the rod back. The clamps are small piezo or flexure grippers; the model treats them as perfect grips and the stack as rigid, without slip, hysteresis or creep, and leaves out the drive electronics.

## Typical uses

Microscope stages, fibre and mirror alignment, wafer probing, and cryogenic, vacuum and space positioners.

## Choosing parameters

Each step is the stretch of the stack, a few micrometres at most; smaller steps are made by applying part of the voltage. Clamp force sets the holding force; the stack's own force and stiffness limit the load it can push.

## Strengths

Nanometre resolution over a travel limited only by the rod length, no lubricant and no magnetic field. With clamps closed by springs it holds its place with the power off.

## Watch out for

Slow compared with screw drives. The clamp timing must be exact: both clamps open drops the rod, both closed while the stack moves strains it. The rod must be straight and of even diameter.

## Alternatives

A lead screw is faster and cheaper but has backlash; a stick-slip piezo drive is simpler but holds less force.
