# Snowboard Slalom ■ (blue square)

A microduck rides a snowboard down Halcyon Peak's Long Meadow, through four giant slalom gates, and
the lowest average time wins. Blue square is the intermediate trail: the same course on a steeper **6°**
slope, **6.5 m** long, so the duck arrives at every gate faster.

## The board

The duck stands sideways on one board, as on a real snowboard, with both feet fixed to it. Hidden
skateboard trucks sit under the board: each rolls against a spring and steers as the board tips, so
tilting the board onto an edge turns it, and it carves rather than skids. The duck tips the board by
pitching its hips, knees and ankles. Nothing in the policy's own action space changes: it is the same
legs and the same joints as every other event.

## The gates

Four gates, red and blue in turn, **1.5 m** apart from 1.0 m down the lane, alternating either side of
the fall line. A giant slalom gate is a turning panel: two poles and a banner standing **inside** the
turn. The duck must cross the gate's line **outside** the turning pole, in a window 6 to 24 cm out
from the centre line, so it rides around each panel on the outside. Riding straight down the middle
misses every gate.

A missed gate is a **DNF**, like a fall: the seed counts as the time limit, **20 seconds**, even if the
duck crosses the finish line, as a skier who misses a gate is out.

## What the policy sees

Its command, as on every race, with one addition: a slalom needs the duck to turn before the gate, so
the Arena steers for it. Each tick the lane's heading hold aims at a drawn racing line, which
reaches its widest 25 cm before each gate and crosses the gate 4.5 cm inside its centre, a gentle
curve. The hold sets the yaw rate (at gain 3, up to 1.5 rad/s) and also writes two **tilt targets**
into the command's body slots: how far to roll the board onto the edge the turn needs, and how far
to lean. The policy is told where to tip and does the tipping; it never sees the gates themselves.

## What changes from green

Only the slope: 6° instead of 4.5°. The gates, the line, the hold and the board are the same. The
extra speed is the whole difficulty: a duck that makes green can still run wide at the last gate,
which arrives at about 1.9 m/s, the run's fastest point.

## Train

A policy that ignores the command falls or misses the first gate. The tilt targets are the hint: a
policy that follows them, rolls the board towards the turn and holds the lean, makes the gates. Race a
trained `.onnx` here with:

```bash
uv run --group workshop arena score policy.onnx --event snowboard-slalom-blue
```

[How the workshop works, and the shell path →](../train-a-policy.md)

## Scoring

The Arena scans forward commands from **0 to 3.0 m/s** in 0.25 steps (a duck that rides rather than
walks can be asked for 0 and still go downhill). It tests three shortlisted speeds over five starts
and keeps the best average. Each fall, missed gate or timeout counts as **20 seconds**, the time
limit.

For example, four 5.5-second finishes and one missed gate score **8.4 seconds**.
