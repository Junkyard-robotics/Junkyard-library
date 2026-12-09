## What it does

Joins two panels of a single plastic part with a thin flexible web, so the part can fold and unfold many times without a separate hinge.

## How it works

The web is a short, very thin band moulded or printed between two thicker sections. Being so thin, it bends easily while the panels stay rigid, and they turn about the web as about a pin. The model here treats the web as a short leaf flexure and stops at the strain the material takes elastically.

## Typical uses

Bottle caps and box lids, cable clips, folding enclosures, printed grippers and fold-flat robot bodies.

## Choosing parameters

A thinner or longer web folds further within the same strain and is softer. Polypropylene is the classic material because it tolerates very large strains; the default strain limit here is set higher than for the other flexure hinges for that reason. Printed hinges should run the filament across the web.

## Strengths

Costs nothing extra: it is made with the part, needs no assembly, and has no play. Good ones survive a very large number of folds.

## Watch out for

The computed range covers elastic bending only. Real moulded hinges fold flat because the plastic is drawn and oriented on the first folds, which this model does not describe. The web is weak against twisting and pulling, tears from nicks, and gives little restoring force or stiffness.

## Alternatives

A leaf hinge in spring steel carries load and returns precisely. A pin joint is stronger and turns freely. A fabric or tape hinge suits parts that cannot be moulded thin.
