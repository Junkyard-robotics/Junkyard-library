## What it does

Passes rotation from one shaft to another until the output meets more resistance than a set torque, then lets the input slip so nothing breaks. Here the output arm swings between two end stops while the input turns further, and the clutch takes up the difference.

## How it works

A friction disc on the input shaft is squeezed against a plate on the output by a spring. Friction carries the two round together as one part. When the output is held, by a stop, a jam or a heavy load, the torque needed to keep it moving rises; once it exceeds what the spring force and the friction can transmit, the faces slide over each other. The output stays put while the input keeps going, and as soon as the input reverses the faces grip again. In this model the clutch slips only at the two stops; the spring, the faces and the slipping torque are not computed.

## Typical uses

Protecting gearboxes and motors from jams, homing an axis against a hard stop, winding reels that must keep tension, toy and appliance drives.

## Choosing parameters

The slipping torque is roughly the spring force times the friction coefficient times the mean radius of the faces, times the number of sliding faces. A larger disc or more spring force raises it. Set it between the working torque and what the weakest part can take.

## Strengths

Simple, compact and adjustable with one nut. It resets by itself and keeps working after an overload.

## Watch out for

Friction changes with wear, heat, oil and humidity, so the slipping torque is only approximate and drifts. The output position is lost after each slip, so it needs a stop or a sensor to find home.

## Alternatives

A dog clutch joins two shafts positively but gives no overload protection; a ball detent torque limiter releases more sharply and repeatably.
