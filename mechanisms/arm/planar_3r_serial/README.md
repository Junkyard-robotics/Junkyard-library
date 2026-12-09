## What it does

Places a tool in a plane and also sets its angle. Three joints give three freedoms: two for position and one for orientation. Here the first two joints carry the wrist round a loop while the third turns back by just enough to keep the tool pointing straight down.

## How it works

Three links form an open chain from the base: upper link, forelink and tool. Each pin has its own motor. The angle of the tool in the plane is the sum of the three joint angles. The shoulder and elbow set where the wrist is, exactly as in a two-link arm, and the wrist joint then sets the tool angle without moving the wrist point.

## Typical uses

The in-plane part of many industrial arms (shoulder, elbow and wrist pitch), robot fingers with three phalanges, and planar arms for teaching and research.

## Choosing parameters

Upper link and forelink of similar length give the largest working area. Keep the tool link short, so the wrist motor carries a small load and the tip stays close to the wrist point. Keep the working range of the elbow away from straight.

## Strengths

Position and angle of the tool are both free within the reach. The working area is large for the size of the base. All joints are plain pins.

## Watch out for

Each motor carries every link and motor after it, so the moving mass is high. Angle errors add up along the chain. With the elbow straight the wrist cannot move outwards. The same tool pose can be reached with the elbow on either side, and the controller has to choose.

## Alternatives

A parallelogram linkage holds the tool angle without a wrist motor, but cannot change it. A five-bar arm keeps its motors on the frame and gives position only.
