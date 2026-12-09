## What it does

Moves a small stage sideways over a short distance without letting it turn, with no sliding or rolling parts.

## How it works

A base and a stage are joined by two equal, parallel, stiff links. Each link ends in a circular notch hinge: a thin neck left between two round cuts. The four necks act as the pivots of a parallelogram, so the stage stays parallel to the base while it swings on a shallow arc. The model treats each neck as a pin with a torsion spring, and stops where the surface strain in the neck reaches the chosen limit.

## Typical uses

Fine positioning stages driven by piezo or voice-coil actuators, and guides in measuring probes and force sensors.

## Choosing parameters

Travel each way is the link length times the sine of the hinge angle limit, so longer links give more travel from the same hinge. A thinner neck or a larger cut radius raises the angle limit and lowers the stiffness; hinge stiffness grows with neck thickness to the power two and a half.

## Strengths

No play, friction or wear, so motion repeats down to very small steps. Short necks and stiff links resist buckling under loads along the links far better than thin leaves of similar size.

## Watch out for

Travel is small: the links swing a few degrees at most. The path is an arc, so the stage also approaches the base slightly. Stress concentrates in the necks, so fatigue life falls quickly near the limit, and stiffness is very sensitive to neck thickness. The limit shown is a computed strain limit, not a measured life.

## Alternatives

A parallel leaf-spring guide travels further and is softer. A compound parallelogram guide cancels the arc error. A rolling linear guide gives long travel, with friction.
