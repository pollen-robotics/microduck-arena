# Vendored assets

Do not edit these by hand. Re-vendor with `scripts/vendor_assets.sh <simulator-checkout>`.

| field | value |
| --- | --- |
| source | https://huggingface.co/spaces/pollen-robotics/microduck-simulator |
| commit | `10c600e54ea52f239887308387cb8fc458ecb3e4` |
| vendored | 2026-09-09T14:37:11Z |

## Why this is pinned

The MJCF is the physics every recorded time was measured against. Re-vendoring can change
what a policy scores, which invalidates the leaderboard. When it happens, bump
`RUNNER_VERSION` in `arena/constants.py` in the same commit so old and new runs are never
compared.

Browser rig assets come from the same commit: `kinematics.json` and
`kinematics_rollers.json` (one per rig), `microduck.glb` holding every shared mesh, and
`meshes/` holding the five the roller rig adds and the GLB does not carry. Mesh names
match the kinematics' `geom.mesh` values.

## The tug's reference duck

Every tug rating is five bouts against this duck (`[rating]` in `arena/events/tug-of-war.toml`).
It walks backwards upright, as the robot walks, and drags the other duck towards the pit. In ten
bouts on the Mac against the golden walker (`BEST_alpha_walking.onnx`) it stayed upright on its feet
alone the whole bout, stepped 3.7 to 6.6 times a second, slid 11 to 14 % of its foot travel, and
dragged the walker into the pit every time, in 6.7 to 11.1 s (median 8.8 s). A duck that pulls bowed
onto its head beats it: the reference it replaces dragged it into the pit in ten bouts out of ten,
in 6.8 to 8.5 s, this duck upright throughout.

| field | value |
| --- | --- |
| source | `Nico-robot/mjlab-tugofwar-microduck-t20`, checkpoint 500, exported to ONNX |
| recipe | microduck-challenges `tug-of-war` at `8391bf7`, with `--agent.actor.class-name microduck_challenges.tug_of_war.opponent:WalkerActor --env.actions.opponent.onnx walker.onnx` |
| sha256 | `245869c02049f29f453d48619969b2ef51d73d9751813ddac2b979be6a3b2e44` |
| vendored | 2026-10-22 |
| history | trained walking upright on the ring and the string (stay upright 1.0, Win ground 4.0), warm-started from BEST_alpha_walking and against it, frozen; replaces t15-250, which pulled bowed onto its head (owner, 2026-10-22): every rating changed |

It is frozen: replacing it changes every rating, so never without the owner's decision on the
board.

## The room's mouth

Tidy Up's duck has the jaw on the hinge Pollen's model has had since 2026-12: the vendored robot above predates
it, its jaw fixed to the head. `arena/mouth.py` articulates the room's duck only (no other event's
physics changes, so `RUNNER_VERSION` stands), with numbers taken from Pollen's own model:

| field | value |
| --- | --- |
| source | `pollen-robotics/microduck_rl`, `src/mjlab_microduck/robot/microduck/robot_walk.xml` |
| commit | `5cb94acc14fd` (branch `develop`, 2026-12-08) |
| licence | Apache-2.0 |
| taken | the `jaw` body's placement, mass (15.75 g), centre of mass and inertia; the `mouth` hinge's axis and range (−5° to +30°); its servo's class (`chosen_actuator`: kp 0.55, force ±0.96 N m, damping, friction loss and armature) |

No mesh or file is copied: the jaw's own meshes are the vendored robot's above. The rubber pads'
collision boxes, their friction (1.0) and the grip site between them are the Arena's own.

## Tidy Up's reference duck

Tidy Up's reference duck is what a microduck runs: Pollen's official networks, vendored as published, the
walk unretrained and the ground pick fine-tuned to reach the floor (below), combined into one ONNX by
`arena/selector.py` (the command's `body[5]` chooses between them, as the robot's daemon chooses its network;
the slot is zeroed before either sees it). The official ground pick is kept beside it, as published: it stops
its beak 2.8 cm over the floor, by design.

| field | value |
| --- | --- |
| source | https://huggingface.co/pollen-robotics/microduck-policies |
| commit | `236d1835b03ac7b45d962efbf2fe3a6940206112` |
| licence | Apache-2.0 |
| `velstand.onnx` | sha256 `ce894d30b3343036d499bfac1102bdaa58d59a21c1b58401ecb70fb6a2f63e0a`: the walk and stand (trained at `pollen-robotics/microduck_rl@53fb7d1`, its manifest says) |
| `alpha_ground_pick.onnx` | sha256 `ffbf5109982ff999b0ba53afe86b9ae731bbec679d67fb7f8ab4c52152c88872`: the ground pick, run by its manifest's phase (period 4 s, handed back at 0.7) |
| vendored | 2026-12-14 |

## Tidy Up's floor pick

`tidy_floor_pick.onnx` is Pollen's ground pick taught to reach the floor, so the reference duck can take what
lies on it. Its actor started bit for bit from `alpha_ground_pick.onnx` above (Apache-2.0) and was fine-tuned in
`pollen-robotics/microduck_rl` (Apache-2.0) with the Arena's mouth and things replicated in its training, its
critic trained anew; it is credited to the Apache-2.0 network it derives from. Its contract is the official one:
61 observations, 14 actions at 50 Hz, the phase in the twist. It sees neither the room nor the things: the
Arena's guide stands in for the robot's camera and time-of-flight sensor and lines the duck up.

| field | value |
| --- | --- |
| derived from | `alpha_ground_pick.onnx`, sha256 `ffbf5109982ff999b0ba53afe86b9ae731bbec679d67fb7f8ab4c52152c88872` (microduck-policies@`236d1835`, Apache-2.0) |
| training code | `pollen-robotics/microduck_rl@5cb94acc14fd` (Apache-2.0) |
| trained | 2026-12-14, on one T4, run r2c, iteration 200 |
| `tidy_floor_pick.onnx` | sha256 `e810717f19cbb5a5aebe1c14a11e918ca067182ce3070dfc95cee51a9637c237`: period 4 s, the mouth open from 0 and shut from 0.45, handed back at 0.95 |
| `tidy-duck.onnx` | sha256 `32740c8f590eaa76e0f72cd7b2b1f076f43ba71948d577f4c76e09802da3d41b`: `python -m arena.selector velstand.onnx tidy_floor_pick.onnx tidy-duck.onnx` |

No other file of the set, and nothing of `microduck_rl`'s meshes (CC BY-NC-SA 4.0), is copied; the
things', places' and footstool's looks on the site are drawn procedurally.
