# Tidy Up

A room is a mess: put five things away, each in its own place, with the duck's real mouth. Everything
lies where it was dropped, as in a real house, and the duck runs what a microduck runs. Each thing
scores points, the harder to put away the more; the highest average score wins.

## The room

A 2.4 m square room at the microducks' own scale, inside walls 15 cm high. The duck starts behind its
start line, facing the far wall. Each thing wears a colour of its own, and its place the same; the
floor is laid out anew on each of the five starts, the same for every entry:

| Thing | Size and weight | Where it lies | Its place |
| --- | --- | --- | --- |
| A yellow superball | 22 mm across, 6 g | on the floor; it rolls (and stops: 0.5 % of its weight holds it back) | the yellow toy box |
| A pink child's sock, crumpled | 18 g; its leg folded over into a ridge 4.6 cm high, two layers of knit (6 mm) | on the floor, in a heap | the pink laundry basket |
| A blue ballpoint pen (a BIC Cristal's shape) | 14.9 cm long, an 8.5 mm barrel and a 10 mm cap, its clip 2.5 mm proud, 5.8 g | on the floor | the blue wastebasket |
| A vermilion smartphone (a Palm Phone's) | 9.7 × 5.1 × 0.74 cm, 62.5 g | on a footstool 20.5 cm high, its end 3 cm out over the edge | the vermilion basket beside the footstool |
| A green sneaker | 18 cm long, 7.5 cm high, 200 g | in its lane, painted green on the floor | under the green shoe bench |

The toy box, the laundry basket and the wastebasket stand along the far wall, 8 cm high; the phone's
basket, 6 cm high, stands on the floor beside the footstool, in line with its front edge. A hall's
shoe bench stands against the right wall, 70 × 32 cm, its seat 45 cm up on two side panels and a
back: shoes go on the floor under the seat, open at the front, with no lip (a duck walks under it).
The sneaker's lane runs from half a metre out to the bench's front, its arrows pointing at the bench.

## The mouth

The duck has the mouth Pollen's robot has: a lower jaw on a hinge, opening to **+30°** and shutting
to **−5°**, its servo squeezing whatever it shuts on, with a rubber pad on each side. Nothing welds a
thing to the beak: a thing stays in the mouth only as long as the pads grip it. The pads are two
flat rubber faces, 8.3 cm across, that meet flat when the mouth shuts; open, they are 27 mm apart at
the front of the jaw's pad.

A thing is **held** once it has been between both pads for 0.5 s, touching nothing but the duck, at
least 1 cm over where it waited. It is **put away** once it lies still inside its own place, out of
the mouth, for 0.3 s, and stays put away as long as it stays in its place: taken or knocked out of
it, it has to be put away again.

The sneaker is too heavy for the mouth: push it, with the feet, the body or the head, along its
lane and under the shoe bench; it is put away once it lies still with its middle under the seat, 2 cm
in from the front. Its worn sole slides: about 0.5 N moves it.

## What the policy sees

Only its command, as on every race. The Arena's guide writes it every step, as the heading hold does
on a long lane, and drives the mouth's servo as Pollen's runtime does for a policy that does not
drive the mouth itself. It drives the duck the way Pollen's daemon drives a microduck (robotd's
intents, autod's brain): walk, stop, line up, pick, carry. It also stands in for the robot's
perception (the Microduck's camera and time-of-flight sensor): it reads where each thing really is
and lines the duck up in the pick's pose to the tolerances below, the precision the pick's bench is
run at. A policy that finds the things with its own vision is a step beyond this event.

- **Walk:** the twist walks the duck toward the next thing (the phone first, then the sneaker, then
  the things on the floor, the more points first; a thing lying in a bin, or against its wall, it leaves
  be) at the guide's cruising speed, never under 0.45 (Pollen's
  `velstand` stands still under about 0.35), round anything in its way, the thing it walks to included. Turned
  more than 40° away, it turns on the spot. Between things the head is carried with the neck level and
  raised 0.3 rad.
- **Line up:** 20 cm short of where it takes a thing, facing the way the take wants it (a sock's
  ridge across the beak; a pen across it, the mouth over the joint of its cap and barrel, 3 cm from its
  middle toward the cap, where the cap stands the barrel up off the floor), it walks on, stops, and nudges the duck into place with short
  commands: forward 0.5 m/s for 0.1 s, back −0.45 for 0.3 s, sideways 0.4 for 0.1 s, turning 2.5 rad/s
  for 0.1 s, each followed by 0.6 s standing still, until the thing lies where the open mouth comes
  down (within 4 mm along the way it faces).
- **Ground pick:** standing still, the duck is asked for the robot's ground pick, word for word as
  robotd asks for it: the **flag**, `body[5]` (the body's yaw, obs[60]), goes to **1**; the twist
  carries the pick's phase, `[cos 2πφ, sin 2πφ, 0]` with φ rising from 0 at 1/4 a second; the head
  and the rest of the body are zero. The mouth opens at φ = 0 and shuts at φ = 0.45. At φ = 0.95 the
  flag drops back to 0 and the walk is asked to stand, the mouth shut, for 0.8 s. The duck is lined up
  for where the reference pick's mouth comes down: 8.1 cm ahead of the trunk and 5.0 cm to its left. If the pick took
  something (between the pads, or 1 cm up off the floor), the head pitch goes from 0 toward −1 rad at
  0.03 rad a step from the walk's second step: velstand's head at zero tips the beak 9° down, and what
  the pick lifted slides off the jaw. An empty mouth keeps the head at zero. A thing held, the twist
  walks it to its bin with the beak raised (head pitch −1 rad: 25° up standing, 35 to 38° walking),
  square to it: to a stand 15 cm out in front of it, turned there, straight on to 7 cm short of its
  wall, aside so that the thing's middle goes in over the bin's; the head reaches out over the opening
  and the mouth opens, the beak tipped down. A pick that takes nothing is tried again once: a ball nudged back
  into place from where the duck stands, unless it rolled further than 10 cm; anything else after
  backing straight off it (turned on the spot beside a ball, a foot kicks it away; nudged back to a
  sock the missed pick dragged toward the feet, a foot treads on it).
- **Phone:** at the footstool's edge the head command aims the beak level at the phone's end, in a
  closed loop on where the grip site between the pads is: over it first, the mouth open, then down to
  its height, in 1.5 cm, the mouth shut, drawn 3 cm back, lifted with the beak tipped up 29°. The duck
  backs off and sidesteps to the basket, holding its heading, the beak tipped a further 0.4 rad up, and
  the mouth opens over it.

What the mouth holds, it holds by friction, and MuJoCo's contacts are soft: under a steady load a held
thing creeps, a few millimetres a second, so it slips out within seconds unless it is carried so that
its weight draws it in (the guide tips a phone held by its end beak up). The room keeps the friction
cone Pollen trains `velstand` and the ground pick on (pyramidal); the design spec has the measurements.
- **Push:** it lines the duck up behind the sneaker and walks it straight in under the bench, until
  the sneaker's middle is 3 cm under the seat, then backs straight off; it never lines up again from
  under the bench, and a sneaker that slid by a side panel is let be.

A duck asked to move that has got nowhere for 1.5 s is asked a fifth harder.

## The reference duck

`arena/assets/policies/tidy-duck.onnx` is two networks in one ONNX, `body[5]` choosing between them
as the daemon chooses, zeroed before either sees it (`arena/selector.py`):

- Pollen's official walk, `velstand` (huggingface.co/pollen-robotics/microduck-policies, Apache-2.0),
  as published;
- Tidy Up's floor pick: Pollen's `alpha_ground_pick` fine-tuned on a GPU, in Pollen's own training code
  (microduck_rl, Apache-2.0), to bring the gap between its pads down to a thing's height, 0.9 cm
  over the floor. The official pick stops its beak 2.8 cm over the floor, as it is trained to: as
  close to the floor as it can come without touching it.

It scores **58.18**, and puts all five things away in two of its five starts.

## Train

There is no training folder for this challenge yet. The reference floor pick shows where to start:
Pollen's ground pick, fine-tuned with the room's mouth and things in its training loop, reaches the
floor, its beak 60 to 75° below level and the jaw's lip on the floor. What it does not do yet is lift
a pen (its jaw's lip rides up on the barrel and, shutting, pushes the pen along) or take a sock
surely; a walk that carries without shaking is the other half. One network can read the flag and do
both, walk and pick, or drive its head and mouth itself.

## Scoring

A start lasts up to **180 s**, and ends sooner when all five things are put away or the duck falls.
Each thing scores its points if the start ends with it put away; one that left its place scores
nothing unless it was put away again. The harder a thing is to put away, the more it scores: the
points are set from how often the reference duck puts each thing away alone in the room (32 starts,
a share `s`), 10 × round(1 + 4 × (1 − s)), from 10 for a thing always put away to 50 for one never:

| Thing | Put away alone | Points |
| --- | --- | --- |
| The sneaker | 30 of 32 | 10 |
| The sock | 29 of 32 | 10 |
| The ball | 29 of 32 | 10 |
| The phone | 24 of 32 | 20 |
| The pen | 11 of 32 | 40 |

A start scores the points of its things, and at equal points the sooner wins: its time is when the
last of them was put away, the whole 180 s for a start that scored nothing. The score is the average
of the five starts, the higher the better, in one number:

```
score = average points + 1.0 × (1 − average time / 180 s)
```

The 1.0 is half the smallest gap two averages of points can have (the points' greatest common
divisor, 10, over twice the five starts): the time breaks a tie in points and never outweighs one.

The Arena scans the guide's cruising speed from **0.45 to 0.90 m/s** in 0.05 steps, tests the two
best over five starts, and keeps the best score.

For example, the reference duck's five starts score 90, 20, 90, 60 and 30 points, the last of them
put away at 177.1, 131.8, 162.4, 151.6 and 114.4 s: 58 points on average, at 147.5 s, so they score
58 + (1 − 147.5 / 180) = **58.18**.

[How the workshop works, and the shell path →](../train-a-policy.md)
