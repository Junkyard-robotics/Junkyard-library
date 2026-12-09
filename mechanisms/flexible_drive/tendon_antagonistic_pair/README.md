## What it does

Drives a chain of joints from actuators kept at the base, with two opposed tendons for each joint. Each tendon only pulls. Two joints need four tendons, hence the name 2N routing.

## How it works

Each joint has a pulley fixed to its outer link. One tendon wraps over it and one under; taking one in and letting the other out turns the joint by the travel divided by the pulley radius. The tendons of the tip joint must pass the base joint. They run over an idler that turns freely on the base axis, so when the base joint turns they wrap onto or off the idler. Tip tendon travel is therefore idler radius times base angle plus tip radius times tip angle. To turn the base joint alone, the tip tendons must be moved by the idler part as well. The plate drives one tendon of each pair, a quarter cycle apart, and the partner follows. A real drive has four actuators; the model has two inputs. Stretch, pretension and friction are left out.

## Typical uses

Robot fingers and hands, wrists of surgical instruments, and light arms with their motors at the base.

## Choosing parameters

Larger pulleys give more torque per tendon force and need more travel. A smaller idler couples the joints less; here it is fixed at 0.55 of the base pulley radius. Equal radii for both tendons of a pair keep the pair taut over the whole swing.

## Strengths

Light moving links. No backlash while both tendons of a pair are taut.

## Watch out for

The control must take out the coupling between joints. Tendons stretch and creep, and friction adds up at every pulley on the way to a far joint.

## Alternatives

Routing with one tendon more than the number of joints saves actuators but couples every joint.
