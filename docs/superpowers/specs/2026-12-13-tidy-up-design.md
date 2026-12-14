# Tidy Up: a duck puts five things away, with its real mouth, as at home — design

A new challenge contributed by @jrubiosainz, in the line of Sock Heist (#3): a microduck tidies a room,
taking things off the floor in its real mouth and putting each in its own place, running what a
microduck runs.

## Why

Every challenge so far asks a duck to walk: fast, uphill, on rollers, backwards against a string,
or stopping on cue. None asks it to handle anything. Pollen's robot has a mouth, and since 2026-12
Pollen's model has it too: a jaw on a hinge, opened and shut by a servo of the same class as its
other fourteen. Tidy Up asks the duck
to use it: open, take a thing between its two rubber pads, shut, lift, carry and let go, every one
of those a matter of contact physics, nothing welded or snapped into the beak.

And it asks it where things are in a house: on the floor, as they were dropped, at their real height,
with real physics; the phone sticking out over a footstool's edge. What the duck runs is what a
microduck runs: Pollen's official walk, and the robot's own ground pick fine-tuned to bring its mouth
down to a thing's real height, in the same 61 → 14 interface, driven the way the robot's daemon drives
them. So what the room shows is what will happen when the real microduck arrives, and what a better
policy changes.

The aim is a target that rewards better policies over a whole season, not one that is won in a week.
Five real things of five kinds each ask for something different: a superball that rolls, a crumpled
sock, a ballpoint pen, a phone off a footstool, and a sneaker too heavy for the mouth, which has to be
pushed under a shoe bench. Each scores its own points, the harder to put away the more, so every thing put away
shows on the board.

## The show, as a viewer sees it

1. **The start.** A room at the microducks' scale, 2.4 m square inside low walls. The duck stands
   behind its start line, facing the far wall. Each thing wears a colour of its own, and its place the
   same: a yellow superball, a pink crumpled sock and a blue ballpoint pen lie on the floor; a
   vermilion smartphone lies on a wooden footstool, its end sticking out over the edge, its basket on
   the floor beside it; a green sneaker waits in a lane painted green on the floor, its arrows pointing
   at a green shoe bench against the right wall. The yellow toy box, the pink laundry basket and the
   blue wastebasket stand along the far wall.
2. **The phone.** The duck walks up to the footstool, lines up, aims its beak level at the phone's
   end, opens its mouth, slides it on, shuts it, draws the phone in and lifts it off; it backs off and
   sidesteps to the basket, and lets go: the plate over the basket gets its tick. An inset films the
   head from the side while the mouth is open.
3. **The sneaker.** Lined up behind it, the duck pushes it along its arrows onto the floor under the
   shoe bench, where shoes go in a hall.
4. **The floor.** At each thing on the floor the duck lines up with short steps and bends down to it
   with the robot's ground pick, its mouth open going down and shut at the bottom; what it takes it
   carries to its place, its beak raised.
5. **The end.** When the last thing is put away, or when the duck falls or the time runs out.

## Goals

- A new perpetual event, `tidy-up`, titled "Tidy Up": a room (`[course] kind = "room"`) with its
  rules in `[tidy]`, scored by a new metric, `mean_tidy_points`.
- The robot's real mouth: Pollen's jaw on its hinge, as on the robot, in the room's duck; a thing
  held only by the contacts of its two pads. No weld, no equality, no mocap, no teleport.
- Real things at their real sizes, heights and weights, lying where a house has them, each in its own
  colour and its place the same (Okabe and Ito's colours, told apart with every kind of colour
  vision), drawn as what they are.
- A reference duck that is what the robot runs: Pollen's official walk and its ground pick, the pick
  fine-tuned for the floor in the same 61 → 14 interface, combined in one ONNX by a flag in the
  command, as the daemon switches networks.
- Points by difficulty, set from what the reference duck measurably puts away (see Scoring), so the
  board rewards the harder things and a season of better policies shows on it.
- Every published policy can enter as it is (61 observations, 14 actions): the event says what to do
  through the command, as Sock Heist's lights do, the ground pick's phase and flag included, and drives
  the mouth as Pollen's runtime does for a policy that does not drive it itself.
- The room, the mouth and its bites drawn on the event, run and clip pages from the physics' own
  numbers and the run's own file.
- No other event changes behaviour.

## Non-goals

- No perception: the policy never sees the room or the things. The Arena's guide stands in for the
  robot's perception (the Microduck's camera and time-of-flight sensor): it reads where each thing
  really is, turns it into the policy's command, and lines the duck up in the pick's pose to `LINE_UP`'s
  tolerances (4 mm along the way it faces; 4 to 25 mm across, per thing), the precision the pick's
  bench is run at. A policy that finds the things with its own vision is the step after one that
  drives its mouth.
- No policy driving the mouth yet. Pollen's 65 → 15 policies move the mouth themselves (their ONNX's
  `mouth` metadata says so); a room that let such a policy drive its jaw is the next step (see
  "Left to the owner").
- No cloth: the sock is a rigid heap of the shape a dropped sock takes.
- No training code in this pull request. The floor pick was fine-tuned outside the Arena, in Pollen's
  own training code (`microduck_rl`, Apache-2.0), from `alpha_ground_pick`; the Arena vendors its ONNX
  with its provenance (`arena/assets/PROVENANCE.md`). The walk is Pollen's, as published.

## Design

### The scale and the mouth

A microduck stands 27 cm tall and weighs 737 g, its head and neck 280 g. The Arena's vendored robot
predates the mouth: its jaw is fixed to the head. `arena/mouth.py` articulates the room's duck from
Pollen's own model (`pollen-robotics/microduck_rl` at `5cb94acc14fd`, Apache-2.0, credited in
`arena/assets/PROVENANCE.md`):

- the `jaw` body at Pollen's placement, its mass (15.75 g), centre of mass and inertia moved out of
  the head's (the head and jaw together weigh what the head weighed);
- the `mouth` hinge, from −5° (shut, squeezing what it holds) to +30° (open);
- its servo, Pollen's `chosen_actuator`: a position servo, kp 0.55 N m/rad, at most 0.96 N m, with
  the class's damping, friction loss and armature;
- the two rubber pads as boxes fitted to the surfaces of their meshes (`soft_mouth_top.stl`,
  `jaw_soft.stl`) and the jaw's hard front edge to `jaw.stl`'s, at a friction of 1.0 with priority over
  the things', so rubber grips; the two convex hulls that filled the space between the pads replaced
  by boxes behind and under the mouth;
- a site between the pads, `mouth/grip`, 2.3 mm under the upper pad's face and 1.2 cm behind its lip:
  where the guide aims what the mouth is to take.

The mouth is two flat rubber faces. The upper pad is a sheet whose face runs 2 cm back from its lip
and 8.3 cm across, its lip and side rims hanging 2.1 mm lower; the jaw's pad is a slab 8 mm thick
whose top is flat across the mouth, its rounded front and side edges 2 mm lower, so that shut, the
upper lip and rims close over them, and the two faces meet flat, 0.3 mm apart. Before the jaw's pad,
its hard front edge stands 0.7 mm under the pad's top. Open at +30°, the faces are 27 mm apart at the
front of the jaw's pad (9.9 mm at +10°, 18.9 mm at +20°). Opening swings the jaw's front edge 2.7 cm
down and 1.7 cm back; shutting, it sweeps a circle 61 mm round the hinge.

How they were measured, and an error put right: each mesh's surface is sampled (40 points a square
millimetre, a triangle's own share of them), carried into the Arena head's frame through the bottom
head shell's placement in each export (which lands `soft_mouth_top` on its box to 0.1 mm), and read
column by column for the levels of its faces (`tests/test_tidy.py` holds them, and checks every box
against them to 0.3 mm). The first fit of this room (the design's earlier drafts) read the same meshes
off their vertices; a flat face is two triangles with no vertex in its middle, so the jaw's pad read
as a tray, a 0.7 mm floor inside walls 8 mm high, and the room gave the jaw a pocket 7.6 mm deep with
side walls the real jaw does not have: a pen across the beak rested on those walls' front corners.
The pads are fitted to the surfaces now, and the floor pick is trained on them. The reference walker walks as before
with the jaw shut: 8 s at 0.35 m/s on five seeds, 1.258 m with the jaw and 1.256 m without, no fall.

What a standing duck reaches, running `velstand` with the head command (nothing slaved; velstand
tracks a head command itself, the neck short of it by about 0.2 rad), the mouth open:

| Beak | Grip site over the floor | Ahead of the trunk |
| --- | --- | --- |
| level (0 to 15° down) | 20.6 to 23 cm | 7 to 10.5 cm |
| pointing down (70 to 85°) | 14 to 16 cm | 6 to 8 cm |

So a standing duck takes nothing off the floor: the phone waits on a footstool 20.5 cm high, where the
beak reaches level, and everything else needs the ground pick.

### The room, the furniture and the places

A 2.4 m square of floor inside walls 15 cm high, the duck 0.3 m in from the back wall:

- **The footstool**: a wooden top 30 × 26 cm at 20.5 cm, on four legs, against the left wall, its near
  edge facing the room.
- **The places**, open boxes on the floor: the toy box (24 × 24 cm), the laundry basket (24 × 18 cm)
  and the wastebasket (22 × 22 cm) along the far wall, 8 cm high; the phone's basket (16 × 14 cm, 6 cm
  high) on the floor beside the footstool, in line with its front edge, where a duck sidestepping from
  the footstool brings the phone.
- **The shoe bench**, a hall's, against the right wall: 70 × 32 cm, its seat 45 cm up on two side
  panels and a back 2 cm thick, a cushion on the seat. Shoes go on the floor under the seat: open at the
  front, no lip and no ramp, so a sneaker pushed there slides in, and a duck (27 cm tall) walks under
  it. A sneaker lying still with its middle under the seat, 2 cm in from the front, is put away.
- **The lane**, paint on the floor: the sneaker's outline, from half a metre out to the bench's front,
  and three chevrons pointing at the bench.

### The things

| Thing | Real thing | Size, mass | Lies | Place |
| --- | --- | --- | --- | --- |
| ball | a superball | 22 mm, 6 g; rubber on the floor, a rolling resistance of 0.5 % of its weight (applied by the room: see below) | on the floor: it rolls when nudged | toy box |
| sock | a child's cotton sock, size 27 to 30 | 18 g; its foot flat, the heel on it, its leg folded over into a ridge 4.6 cm high, two layers of knit (6 mm) | on the floor, in a heap | laundry basket |
| pen | a ballpoint the shape of a BIC Cristal | 14.9 cm, an 8.5 mm barrel and a 10 mm cap, its clip 2.5 mm proud, 5.8 g | on the floor, the clip up | wastebasket |
| phone | a Palm Phone (2018) | 96.6 × 50.6 × 7.4 mm, 62.5 g | on the footstool, its end 3 cm out over the edge | phone basket |
| sneaker | a child's sneaker | 18 cm, 200 g, its worn sole at a friction of 0.25 | in its lane, half a metre from the bench | under the shoe bench |

Every thing the mouth takes fits the jaw's 27 mm opening where it is bitten: the ball 22 mm, the sock's
ridge 6 mm, the pen's cap 10 mm, the phone 7.4 mm. Measured, an iPhone SE's 113 g and an iPhone 14's
172 g (a normal phone) slip out of the pads within half a second of being lifted off the footstool
(table below): the real jaw holds a small phone, not a normal one.

The ball's rolling resistance is the room's: MuJoCo's own rolling friction, at the ball's coefficient,
barely holds a 6 g ball back (measured: launched at 5 cm/s it rolled 0.9 m and was still rolling 20 s
on; a contact dimension of 4, without rolling friction, rolled it just as far). Before each control step
the room (`_Room.roll`) pushes against a ball rolling on the floor with 0.5 % of its weight, no more than
stops it within the step: launched at 5, 10 and 20 cm/s it now stops after 3.5, 13.9 and 54.6 cm (3.6,
14.3 and 57.1 by the book, a solid ball rolling with 7/5 of its mass). The coefficient is a hard rubber
ball's on a wooden floor, above a steel ball's 0.0001 to 0.001 on a hard surface (R. Cross, "Coulomb's
law for rolling friction", Am. J. Phys. 84, 221, 2016) and below a rubber tyre's 0.01.

### The mess: seeds

Each seed lays the things out from its own stream of the seed family
(`np.random.default_rng([crc32(event_id), seed, 5])`): the ball, the sock, the pen and the sneaker in
their regions on the floor, at random headings, at least `spacing_m` (22 cm) from one another and clear
of the footstool; the phone on the footstool, anywhere along the middle 8 cm of its edge, turned up to
8°, its end 3 cm out. Every entrant faces the same five layouts, and every thing lies still where it is
laid out.

### The mouth: in it, held, put away

Nothing moves a thing but the physics: the room only reads contacts (`_Room`).

- A thing is **in the mouth** while it touches the upper pad and a pad of the jaw.
- It is **held** once it has been in the mouth for `HOLD_S` (0.5 s), touching nothing but the duck,
  at least `HOLD_UP_M` (1 cm) over where it waited.
- It is **put away** once it lies still (slower than 5 cm/s) for `REST_S` (0.3 s) inside its own
  place, under its rim, out of the mouth. It stays put away as long as it stays in its place, over
  its opening and no higher than 5 cm over its rim, however it jiggles there; taken or knocked out of
  it, it is no longer put away, scores nothing and is to be put away again (the guide goes for it
  again). A thing knocked into another thing's place is not put away.

### The reference duck

`arena/assets/policies/tidy-duck.onnx`, two networks in one graph (both credited in
`arena/assets/PROVENANCE.md`):

- `velstand.onnx`, Pollen's default walk since its v5 (huggingface.co/pollen-robotics/
  microduck-policies@236d1835, Apache-2.0), as published: it walks, and stands still at a zero command.
- `tidy_floor_pick.onnx`, the robot's ground pick fine-tuned for the floor. Pollen's
  `alpha_ground_pick` (the same release) stops its beak 2.8 cm over the floor by design (measured
  below: its training penalises the head touching it), above all three things Tidy Up lays there. Its
  actor was fine-tuned on a GPU in Pollen's training code (`microduck_rl@5cb94acc`, Apache-2.0), with
  the room's mouth and things in the loop: the gap between the pads brought down to a thing's
  height, the beak tipped 60 to 75° below level and the jaw's lip on the floor, held there 0.8 s, and
  brought back up with 10 to 60 g in it, then handed back to velstand standing. It keeps Pollen's
  interface and phase: 61 observations and 14 actions at 50 Hz, `[cos 2πφ, sin 2πφ, 0]` in the twist,
  φ from 0 over its 4 s period, and its own timing, as trained: down by φ 0.35, the bottom held to
  φ 0.55, back up by φ 0.90, handed back at φ 0.95 (3.8 s). Like Pollen's it is blind: it never sees the thing, whose
  place is the guide's to know (see Non-goals).

The robot runs one at a time, its daemon switching (robotd's `route`: the ground pick while a pick
runs, the gait otherwise). The Arena runs one ONNX a duck, so `arena/selector.py` puts both in one
graph: the command's `body[5]` (the body's yaw, obs[60]) is the flag, over 0.5 the ground pick, else
the walk; neither network uses that slot (velstand tracks only the body's height, roll and pitch, its
x, y and yaw kept in a tiny "alive" range in training; robotd feeds the ground pick its body zeroed),
and the selector zeroes it before either sees the observation. The output is the chosen network's own,
bit for bit (`tests/test_tidy.py`). A participant's one network can read the same flag and do both.

### The guide

The policy sees only its command, so the course says what to do, as Sock Heist's lights and the long
lane's heading hold do. Every control step, `_Guide` reads the physics and writes the twist, the
head's neck pitch, head pitch and head yaw, and during a pick its phase and flag; and it drives the
mouth's servo, as Pollen's runtime does for a 61 → 14 policy, whose mouth belongs to the robot. It
drives the duck as the robot's daemon does (`robotd/src/intents.rs`, `autod/src/brain.rs` in
`pollen-robotics/microduck`): walk, stop, line up, pick, carry.

- **What next.** The phone first, then the sneaker (each quick, and near where the duck starts), then
  the things on the floor, the more points first, as the scoring asks of any entrant; a thing it
  failed at after the others; a phone fallen off its footstool, or a sneaker slid out of its
  lane, it leaves, and so a thing off the floor lying in a bin or within 3 cm of its wall: in its own
  bin it is being put away as it settles (a ball let go bounces), in another the mouth cannot reach in,
  and walked up to, the duck treads on the bin's wall (measured: going back for a ball bouncing in its
  toy box, the beak hit the box's wall and the duck fell, 3 seeds in 16).
- **The walk.** At the guide's cruising speed (the sweep's), never under 0.45: velstand stands still
  under about 0.35 (measured: 0.2 m/s and 0.5 rad/s on the spot leave it standing). It turns on the
  spot (2.2 rad/s asked, about 0.9 turned) when it faces more than 40° away; round anything in its
  way, 12 cm clear, the thing it is walking to as well (a foot swinging past a ball kicks it). Between things
  the head is at `walk_head` (the neck level, the head raised 0.3 rad).
- **Lining up.** It walks to a stand 20 cm behind where it takes the thing, facing the way the take
  wants (a sock's ridge across the beak from its free side, the heap away from the feet; a pen across
  the beak from the side nearer the duck, unless the stand on that side lies where the walk keeps clear
  of (by the shoe bench, a bin, the footstool or a wall, where the duck circled for 80 s), the mouth over
  the joint of its cap and its barrel, 3 cm from its middle toward the cap,
  where the cap, 10 mm across, and its clip stand the barrel up off the floor, the jaw's lip slides in
  under it and the thicker cap squeezes harder (measured on 16 seeds, the pen alone: over its middle,
  2 put away; over the cap's joint, 8); a ball any way, so for a ball where the mouth comes down is reckoned along the way the
  duck faces as it stands; the phone square to the footstool), walks on to 10 cm short, and then
  nudges the duck into place with velstand's measured nudges, each followed by 0.6 s standing still:
  forward 0.5 m/s for 0.1 s (12 to 16 mm on), back −0.45 for 0.3 s (3 to 5 mm), sideways 0.4 for 0.1 s
  (4 to 7 mm), turning 2.5 rad/s for 0.1 s (8 to 12°), and longer ones when further off; until the
  thing lies within 4 mm (along the way it faces) of where the open mouth comes down.
- **The ground pick.** Standing still 0.6 s, the head and body commands zero, the flag goes to 1 and the
  twist carries the phase, word for word as robotd writes it. The mouth opens at φ 0 and shuts at
  φ 0.45, halfway through the 0.8 s the pick holds the bottom (robotd leaves the mouth to its client
  during a pick: "the mouth stays live, so a client can close the beak on what the pick is reaching
  for"). At φ 0.95 the flag drops and the walk stands. After 0.8 s standing, the mouth shut, it asks the room whether the thing is held.
  A pick that took something (between the pads, or 1 cm up off the floor) has the head pitch going from
  0 toward −1 rad at 0.03 rad a step from the walk's second step, during those 0.8 s: velstand's head at
  zero tips the beak 9° down (measured: +9.3° standing), and a sock the pick lifted slides off the jaw
  there. An empty mouth keeps the head at zero (raised anyway, a duck wedged against a toy box leaning
  25° tipped over). Held, it walks the thing to its bin with the beak raised (head pitch −1 rad, measured
  on velstand: 24.6° up standing, 35 to 38° walking at 0.45 m/s; carried beak down, a sock slips out),
  square to it: to a stand 15 cm out in front of it, turned there to face the wall it stands against,
  then straight on until 7 cm short of its wall (walked up from aside and turned at its wall, a foot
  treads on the wall: the sock alone, 2 falls in 16), aside from the bin's middle by as much as the
  thing's middle is from the beak's (a pen held by its cap's joint, 3 cm: let go over the middle, it
  falls in; over the beak's, its end catches the rim, 3 in 16). There the head reaches out over the
  opening (neck −1.2, head −0.5: the grip site 9.9 cm ahead of the trunk), a forward nudge or two if
  that is not far enough, and the mouth opens (0.8 s), the beak tipped down so the thing rolls off the
  open jaw (carried beak up, an open jaw keeps a ball on it); then it backs off. A pick that takes nothing is
  tried again once: a ball is nudged back into place from where the duck stands if it still lies within
  10 cm of where the mouth comes down, anything else after backing straight off it 1 s (turning on the
  spot beside a ball, a foot kicks it away; measured on 16 seeds, the ball alone: no foot touches it
  before or between its picks. A missed pick drags a sock toward the feet: nudged back to it from there,
  a foot treads on its crest, one fall in 16 seeds; backed off first, none, and as many put away).
  A thing given up on is backed straight off too before the duck turns away.
- **The phone.** Lined up with its end 8 cm ahead of the trunk, the head command aims the beak level
  in a closed loop on the grip site (damped least-squares steps on MuJoCo's Jacobians, from the head
  last asked for): over the phone first, 1.5 cm up and 3 cm back from where it bites, the mouth open
  from the first step (shut, the jaw is level with the phone and knocks it off), then down to its
  height, in 1.5 cm past its end, shut (0.6 s), drawn 3 cm in (velstand steps back as the head reaches
  out, and the bite ends at the edge of what a level beak reaches), lifted 2 cm with the beak tipped
  up 29° (0.5 rad) so the phone, held by its end, clears the footstool. It backs off 1 s and sidesteps
  at 0.4 to the basket, its heading held, the beak tipped a further 0.4 rad up, and the phone kept on
  the basket's line (measured: walking forward shakes the phone out of the pads within 2 to 4 s;
  sidestepping holds it). Tipped up, the phone's weight draws it into the mouth: held level by its end,
  MuJoCo's soft friction lets it creep out of the pads at 2 mm a second (below, "Holding"), out of a
  1.5 cm bite within the 4 s it takes to draw, lift and back off (measured on 16 seeds, the phone alone:
  lifted at 14° and carried level, 9 put away; at 29° and tipped up, 14, no fall).
- **The push.** It lines the duck up behind the sneaker, 15 cm further back first, and walks it on at
  0.45 straight in under the bench where it is (aimed no nearer a side panel than 12 cm), holding that
  heading and turning toward a sneaker that slides aside, until the sneaker's middle is 3 cm inside the
  bench's opening; then it backs straight off. It never lines up again from under the bench (out
  first), and a sneaker that slid by a side panel's front edge is let be (followed there, the duck trips
  on the panel). Measured on 16 seeds, the sneaker alone: 16 put away, in 7 to 18 s, no fall. (A crate
  at the top of a ramp, the first design, took 0 in 16 and tipped velstand over: a pushed sneaker turns
  across the duck and slides aside as velstand veers, and the ramp's side edges and the crate's rim
  are steps a walking duck falls off.)
- **A stall.** A duck asked to move that has got nowhere for 1.5 s is asked a fifth harder.

The guide's numbers a contestant needs are in the manifest's `[tidy]`; its own constants, with their
measurements, are in `arena/tidy.py` (`Pick` holds the ground pick's period, end, mouth timing and
where its mouth comes down, so a retrained pick changes one line).

### States, falls and the time limit

A seed ends when its last thing is put away (`finish`, timed to the control step), when the duck
falls (`fall`, the races' rule; a step MuJoCo had to reset is a fall too), or at the time limit,
180 s (`timeout`). Every seed records how many things it ended with put away, their points and when
the last of them was put away.

### Scoring

`mean_tidy_points`, the higher the better. Each thing is worth points by how hard it is to put away:
the manifest's `[tidy] points`, a whole number above 0 for each of the room's five things and for
nothing else (`load_manifest` refuses any other table). They are set from the reference duck, by a
rule fixed before measuring: each thing alone in the room (the others lying where the seed lays
them), 32 seeds of 55 s, the share `s` of seeds it ends put away; its points are
10 × round(1 + 4 × (1 − s)), halves rounded up: 10 for a thing always put away, 50 for one never.
Measured (below, "Each thing alone"): the sneaker, the sock and the ball 10, the phone 20 and the
pen 40. A thing a better policy puts away more often is still worth what it was: the table is the
event's, and moves only with the manifest.

- A seed scores the points of the things it ends with put away (`seed_points`): one put away and
  then taken or knocked out of its place scores nothing, unless it is put away again.
- Its `points_at`: when the last of those was put away, the time limit for a seed that scored none.
  At equal points the sooner wins.
- The score is the seeds' mean points, the sooner first at equal points, in the one number the board
  ranks by:

      score = mean points + EPS × (1 − mean points_at / time limit),   EPS = gcd(points) / (2 × seeds)

  Every seed's points are a sum of the table's, so two different means of points differ by
  gcd(points) / seeds at least, twice EPS, while the time's term stays between 0 and EPS: no time
  outweighs a point. With these points (their gcd is 10) over five seeds EPS is 1.0, and two means
  of points differ by 2 at least.

A seed still ends when all five are put away, which changes nothing in the ranking: it has every
point, and its points_at is its finish. No room run is a DNF on the board. The sweep is the guide's
cruising speed, 0.45 to 0.90 m/s in 0.05 steps, as a race sweeps its command: every speed on the
first seed, the two best by that seed's points (then the sooner) over every seed, the best score
kept, ties to the slower speed. The replay is the median seed by its points, the sooner first.

### The trace

A room's run keeps its traced seed in its one file (`arena/trace.py`), the things and the mouth
beside the duck: `things`, every thing's pose a frame ((frames, 5, 7)), `things_settle` the same for
the settle, `tidied`, the frame each thing was put away on (−1 for one the seed did not end with put
away), `away`, every stretch of frames a thing lay put away ((thing, from, to) rows, −1 for a `to` at
the end), and `mouth` and `mouth_settle`, how far the mouth is open a frame (rad). A file stored
without `away` is from when a thing put away stayed so: its stretches run from its `tidied` frame to
the end. `/api/runs/{id}/things` serves the poses as float32 with `X-Thing-Count`, `X-Frame-Count`,
`X-Settle-Frame-Count`, `X-Tidied` and `X-Away` (`thing:from:to`, comma-separated);
`/api/runs/{id}/mouth` serves the mouth's angle as float32 with `X-Frame-Count` and
`X-Settle-Frame-Count`. The event summary serves the room: its walls, its places', its furniture's
and its lane's geoms, its things' shapes, models and points, and the mouth's hinge and range, the
physics' own numbers and the manifest's (`arena.tidy.served`).

### The site

- `app/src/tidy.js` builds the room from the summary, each thing, place and piece of furniture as
  what it is (`app/src/tidy-models.js`: a marbled superball, a knitted crumpled sock with its ribbed
  cuff, a clear BIC-like pen with its cap and clip, a smartphone lying screen up, a sneaker, a wooden
  footstool, woven and painted baskets, a hall's shoe bench), and poses the things from the run's file;
  each place has a plate naming its thing, ticked while it lies put away.
- On the event and run pages, a legend in the picture's corner lists the five things, each in its
  colour with its points, ticked while it lies put away and unticked if it leaves its place, and the
  points of those that do: the replayed seed's score as it stands.
- The viewer hangs the duck's lower beak on Pollen's hinge and opens it frame by frame as the run
  recorded. With `closeUp`, an inset in the corner films the head from the side while the mouth is
  open and 2.5 s after, so each bite reads as one.
- The pages film the room with the event's clip camera, a chase from in front of the duck, three
  quarters to its side, looking back at it; it follows the duck round the room.
- The board, the round card and the score never say DNF on a room: its score reads in points
  ("58.18 pts"). A run's stamp says how many things its seeds ended with put away, each seed's line
  its points too ("30 pts · 1/5 put away · timeout"); the clip's stamp says how the replayed seed
  ended: ALL TIDY when it put all five away, else its points ("30 POINTS"), a pass for any.

### What stays as it was

Every new line runs behind `course.kind == "room"`: the jaw is articulated in the room's model only,
and the runner only gained an optional `observe` hook in its settle, which no other event passes.
`arena/selector.py` is new and used by nothing else. The sweep, the golden run and `RUNNER_VERSION`
are unchanged for every other event.

## Measured on this Mac (Darwin-arm64)

### Pollen's ground pick in the Arena

Twenty picks from standing with the real jaw, the official networks unretrained:

- **20 of 20 end upright**, no fall, the trunk back at 11.6 cm, 2 to 3 mm from where it stood; it
  tilts at most 33°, inside the fall rule.
- **Pollen's `mouth_tip` site comes down to 2.80 to 2.82 cm** over the floor (2.83 to 2.85 with the
  robot's low-pass filters, head 0.5 and legs 0.7), the beak pointing straight down, at 1.34 s; the
  pads then span 3.0 to 6.2 cm over the floor. Set to the same trunk pose and joint angles, Pollen's
  own `robot_walk.xml` (microduck_rl@5cb94acc) puts the tip within 1 mm of the Arena's: the transfer
  is faithful, and the height is the network's own. Its training rewards bringing the mouth "as close
  as possible to the ground without touching it", with a strong penalty on the head touching it.
- So it takes nothing that lies flat: a 22 mm ball, a 2.2 cm rolled sock and a pencil, each put
  exactly where its open mouth comes down, two mouth timings, 0 of 40, never touched.
- Which heights a pick can reach, the head's lowest point on the floor and the mouth open: with the
  beak pointing straight down the grip site cannot come below 2 cm (the bill's tip touches first); at
  30 to 60° below level, the jaw's lip lies on the floor (3 to 4 mm) and the upper pad 1.8 to 3.2 cm up:
  a pick that scoops reaches a pen.

### Tidy Up's floor pick in the Arena

The same twenty picks with `tidy_floor_pick.onnx` (sha256 `e810717f…`) and the faithful mouth: **20 of
20 end upright**; the pocket's middle, between the jaw's front and the upper pad, comes down to 0.73 cm
over the floor, the beak 66° below level and the mouth's tip on the floor, 8.4 cm ahead of the trunk
and 5.0 cm to its left (the guide lines the duck up for 8.1 and 5.0, as first measured, inside its
4 mm). Each thing laid exactly where the mouth comes down, five picks, lifted at least 1 cm and held at
least 3 s walking 1 m with velstand: the ball 5 of 5, the sock 5 of 5, the pen 0 of 5 laid across the
mouth's middle (over its cap's joint, as the guide takes it, the duck puts it away alone 11 times in
32: below).

### Holding: MuJoCo's soft friction

MuJoCo's contacts are soft: a constraint lets a little of what it resists through, and under a steady
sideways load a thing held by friction creeps, however far under its friction's limit the load is. A
phone's end squeezed between two of the mouth's pads at the servo's force (2.6 N: its gain times how
far short of shut the jaw stops on 7.4 mm, over 5 cm), pulled sideways at a share of the load their
friction holds (Coulomb's, both faces: 2 μN), the room's solver (`tests/test_tidy.py`):

| Friction cone | Slid in 5 s at 50 % | at 80 % | at 120 % |
| --- | --- | --- | --- |
| pyramidal, impratio 1 (the room's, every event's) | 204 m | 559 m | 1211 m |
| elliptic, impratio 10 | 2.35 mm | 3.76 mm | slides |
| elliptic, impratio 30 | 0.78 mm | 1.25 mm | slides |
| elliptic, impratio 100 | 0.24 mm | 0.38 mm | slides |

The elliptic cone with `impratio` above 1 is MuJoCo's own remedy: friction forces "harder" than
normal ones, "having the general effect of preventing slip, without increasing the stiffness of normal
forces" (MuJoCo's documentation, `option/impratio`); mjlab grips on it (`impratio=10, cone="elliptic"`,
its lift-cube task, and its Go1 walk). At 100 it shoots light things out of a squeeze (a pen 1 m away).
The room keeps the pyramidal cone all the same: Pollen trains `velstand` and its ground pick on it, with
impratio 1, and under the elliptic cone velstand's measured nudges no longer line the duck up: the
floor pick's first pick lands 2 to 25 cm off (on the pyramidal cone, within 1.3 cm), and each thing
alone, 16 seeds, the reference duck with the faithful mouth (and the guide as it was then, before the
fixes this section's numbers led to):

| Thing | pyramidal | elliptic 10 | elliptic 100 |
| --- | --- | --- | --- |
| ball | 14 | 2 | 0 |
| sock | 13 | 10 | 0 |
| pen (over its cap's joint) | 8 | 0 | not run |
| phone | 9 | 11 | 0 |
| sneaker | 16 | 15 | 14 |

So the creep stays, a known limit of soft contacts: what the mouth holds, it holds for seconds, not
indefinitely, and the guide carries a thing so that its weight draws it into the mouth (the phone's
beak tipped up), as quickly as it can. A policy trained on the room meets the same physics.

### Each thing alone

What the reference duck puts away, each thing alone in the room (the others where the seed lays them),
55 s a seed. The rule, fixed before measuring: a thing can be put away if the duck puts it away in at
least 3 of seeds 1 to 5 with no fall. Seeds 1 to 16 were measured as the guide was put right; seeds 17
to 32, never run before, once, on code frozen beforehand (its files' hashes the same before and after),
to check the rates hold: within 3 in 16 of seeds 1 to 16's, and no fall.

| Thing | Seeds 1 to 16 | 1 to 5 | Seeds 17 to 32 | Within 3 in 16 | 32 seeds | Falls | Points |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sneaker | 16 | 5 | 14 | yes | 30 (94 %) | 0 | 10 |
| sock | 15 | 5 | 14 | yes | 29 (91 %) | 0 | 10 |
| ball | 14 | 3 | 15 | yes | 29 (91 %) | 0 | 10 |
| phone | 14 | 3 | 10 | no | 24 (75 %) | 0 | 20 |
| pen | 8 | 4 | 3 | no | 11 (34 %) | 0 | 40 |

Every thing can be put away, with no fall in 160 starts. The phone's carry and the pen's grip were set
looking at seeds 1 to 16; on the new seeds they come lower (10 and 3 in 16), which is why the points
come from all 32. In the whole room, the run below puts all five away in one seed.

### The phone off the footstool

Bitten standing with velstand, the beak level, at a footstool 20.5 cm high, the end 3 cm out:

| Phone | Lifted off | Held, walking forward | Held, sidestepping 1 m (≥ 3 s of 5) |
| --- | --- | --- | --- |
| Zanco tiny t1, 13 g | 3.8 to 4.0 cm, 5 of 5 | under 2 to 4 s | 5 of 5 (11 to 13 s) |
| Palm Phone, 62.5 g | 3.0 to 3.4 cm, 5 of 5 | under 2 to 4 s | 5 of 5 (6 to 26 s) |
| iPhone SE, 113 g | 1.1 to 2.6 cm | under 1 s | 0 of 5 |
| iPhone 14, 172 g | 1.3 to 2.6 cm | under 1 s | 0 of 5 |

### velstand

Standing still under a command of about 0.35 (0.25 m/s walks 0.48 m in 5 s, 0.4 m/s 0.94 m, drifting
15 to 30° of heading); backward from −0.4; sideways from 0.35; on the spot at 2 to 3 rad/s. Its head
follows the head command (head pitch ±0.5 to ±0.49, yaw 0.4 to 0.38), the neck about 0.2 rad short.

### The score

Our reference duck (`tidy-duck.onnx`: velstand and Tidy Up's floor pick) scores **58.18** on
`tidy-up` (`arena score`; the sweep keeps 0.90 m/s): 58 points a seed on average of 90, 17 things put
away of 25, **all five in two seeds**:

| Seed | Put away | Points | The last at | Ends |
| --- | --- | --- | --- | --- |
| 1 | all five | 90 | 177.1 s | finish |
| 2 | the ball, the sock | 20 | 131.8 s | timeout |
| 3 | all five | 90 | 162.4 s | finish |
| 4 (the replay) | the sneaker, the pen, the ball | 60 | 151.6 s | timeout |
| 5 | the phone, the sneaker | 30 | 114.4 s | a fall, at 130 s |

Seed 5 falls at the sweep's 0.90 m/s (each thing alone, at the guide's 0.45, no fall in 160 starts).
The Arena replays the median seed, 4; the demo shows seed 3, the same evaluation's best, to show all five
put away. A 180 s seed runs in about 10 s.

## What a walker cannot do here yet

These are the challenge's headroom: a policy trained for the room has to learn them.

- **A pick that lifts a pen.** Tidy Up's floor pick brings its pocket down to a thing's height, but
  its jaw's lip rides up on a pen's barrel and, shutting, pushes the pen along the floor: the reference
  duck never puts the pen away, the 50 points no entrant has yet.
- **A surer pick of a sock.** Lined up within a centimetre of where the mouth comes down, the reference
  pick puts the sock away alone 5 times in 16.
- **A carry that does not shake.** Walking forward, velstand shakes a phone out of the pads within
  seconds; the guide sidesteps instead.
- **Speed.** The reference duck takes 77 to 129 s for what it puts away; three minutes are time
  enough for all five.

## Left to the owner

- Measuring the time limit, the sweep and the guide on Linux-x86_64, the Space's platform, as every
  event's numbers are.
- A room whose duck may drive its mouth itself: a 65 → 15 policy (`mouth` metadata "policy") would
  take the mouth's servo from the guide.
- Re-vendoring the robot from Pollen's current model, with its jaw, rather than articulating it in
  the room (a `RUNNER_VERSION` bump for every event).
- A training folder in `microduck-challenges`: the floor pick's fine-tuning (its reward, and the room's
  mouth and things in Pollen's training loop) for others to start from; a pick that lifts a pen and a
  steady carry are what a policy has to learn next.
- The clip's length (`tape_max_s` 180 s, the whole run today) and any sound for a bite or a drop.
