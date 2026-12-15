"""Tidy Up: a duck puts five things away in a playroom, with its real mouth, as the robot would.

The room (`[course]` kind "room") is a floor fenced by low walls, the duck at its start line facing
the far wall. In it lie five things a microduck's house is full of, at their real sizes and
weights, each in a colour of its own and its place painted the same (Okabe and Ito's colours, told
apart by every eye). Everything but the phone lies on the floor, as it was dropped: a yellow
superball, which rolls; a pink child's sock, crumpled, its leg folded over; a blue ballpoint pen,
its cap's clip standing proud; and a green sneaker in a lane painted on the floor in front of a
shoe bench. The vermilion phone lies on a footstool, its end sticking out over the edge. The ball goes
in the yellow toy box, the sock in the pink laundry basket, the pen in the blue wastebasket, the
phone in the vermilion basket beside the footstool, and the sneaker is pushed along its lane's arrows
onto the floor under the green shoe bench, where shoes go in a hall. Every seed lays the floor out
anew.

The duck has a real mouth (arena/mouth.py): Pollen's jaw on its hinge, as on the robot, opening to
+30 degrees and shutting to -5, its servo squeezing whatever it shuts on. Nothing welds, snaps or
teleports a thing: every thing is a free body all along, and it stays in the beak only as long as
the two rubber pads grip it. A thing is in the mouth while it touches the upper pad and a jaw pad;
held once it has been in the mouth HOLD_S, touching nothing but the duck, HOLD_UP_M over where it
waited; put away once it lies still REST_S inside its place, out of the mouth. It stays put away as
long as it stays in its place: taken or knocked out of it, it is to be put away again. The sneaker
is too heavy to lift: the duck pushes it, with its feet, its body or its head, along the floor and
under the bench's seat.

The reference duck is what a microduck runs, in one ONNX (`arena/assets/policies/tidy-duck.onnx`, see
`arena.selector`): Pollen's official `velstand` walks and stands, and `tidy_floor_pick`, the robot's
ground pick (`alpha_ground_pick`) fine-tuned to reach a thing's real height, bends down to the floor
(arena/assets/PROVENANCE.md). The command's body yaw slot
(`body[5]`, obs[60], which neither network uses) says which: 1 the ground pick, 0 the walk. Things
on the floor are taken with the ground pick, as the robot's daemon runs it (`_Guide`); the phone
off its footstool with the walk's head, the beak level.

The policy sees what it sees on every race, its command, and the Arena's guide writes it, as the
heading hold writes a lane's yaw rate: every control step, the twist that walks the duck toward
what it is to tidy next, the head pose that takes, carries and lets go, and the ground pick's
phase and flag; and it drives the mouth's servo as Pollen's runtime does for a policy that does not
drive the mouth itself (`_Guide`).

A seed ends when its last thing is put away (a finish, timed to the control step), when the duck
falls (as on a race), or at the time limit. It scores the points of the things it ends with put away,
each thing's by how hard it is (the manifest's `[tidy] points`), and at equal points the sooner the
better: when the last of them was put away, the time limit for a seed that scored none
(`seed_points`).

A trace frame is a runner frame; beside the duck's, every frame records each thing's pose, its
position and its quaternion w, x, y, z (`things`, (frames, THINGS, 7), settle included), and how far
the duck's mouth is open (`mouth`, radians).
"""

import math
import zlib
from dataclasses import dataclass

import mujoco
import numpy as np

from . import mouth
from .constants import CTRL_DT, DEFAULT_POSE, JOINT_NAMES, TRACE_WIDTH
from .course import _compiled, _motorized, build_course_xml
from .manifest import Manifest
from .runner import _WORLD_DOWN, _reset_by_mujoco, _start

TIDY_STREAM = 5  # the seed_rng family's stream: 1 the servo delays, 2 and 3 a troupe's, 4 the giant's lights
HEAD = "jaw_soft"  # the duck's head: its shells and its beak, on the head_roll joint
HEAD_JOINTS = ("neck_pitch", "head_pitch", "head_yaw")  # what the guide aims the mouth with
THING = "thing/"  # a thing's body and free joint thing/{name}, its geoms thing/{name}/{k}
PLACE = "place/"  # a place's static body place/{name}, its geoms place/{name}/{part}
FURNITURE = "furniture/"  # a piece of furniture's static body furniture/{name}, its geoms .../{part}
POSE_WIDTH = 7  # a thing's recorded pose: position, then quaternion w, x, y, z

REST_S = 0.3  # how long a thing must lie still in its place to be put away
REST_SPEED = 0.05  # m/s: still enough
HOLD_S = 0.5  # a thing in the mouth this long, off everything but the duck and HOLD_UP_M up, is held
HOLD_UP_M = 0.01
# The floor's rolling resistance on a thing that rolls (its coefficient: the resisting force over the thing's
# weight): a hard rubber ball on a wooden floor, above a steel ball's 0.0001 to 0.001 on a hard surface (R. Cross,
# "Coulomb's law for rolling friction", Am. J. Phys. 84, 221, 2016) and below a rubber tyre's 0.01. MuJoCo's own
# rolling friction, at this coefficient, barely holds a 6 g ball back (measured: launched at 5 cm/s, it rolled
# 0.9 m and was still rolling 20 s on), so the room applies it as a force against the rolling (`_Room.roll`).
ROLLING = {"ball": 0.005}


@dataclass(frozen=True)
class Shape:
    """One geom of a thing, in the thing's frame: MuJoCo's type and size (a box's half extents, a
    sphere's radius, an ellipsoid's three radii, a capsule's or a cylinder's radius and half length
    along x), where it sits, turned `yaw_deg` about z, its mass and the colour the page paints it."""

    kind: str
    size: tuple[float, ...]
    pos: tuple[float, float, float]
    mass: float
    rgba: tuple[float, float, float, float]
    yaw_deg: float = 0.0


@dataclass(frozen=True)
class Thing:
    """A thing to tidy: its shapes about its frame, whose origin is `rest_z` over what it waits on;
    where it waits, on the floor in `region` (x then y ranges, in metres) or `on` a piece of furniture;
    and its place. `grip` is how the duck moves it: "floor", taken off the floor by the ground pick;
    "edge", bitten off the edge it sticks out over, the beak level; or "push". `model` is what the page
    draws it as."""

    name: str
    title: str
    place: str
    shapes: tuple[Shape, ...]
    rest_z: float
    model: str
    region: tuple[tuple[float, float], tuple[float, float]] | None = None
    on: str | None = None
    grip: str = "floor"
    friction: tuple[float, float, float] = (0.8, 0.005, 0.0001)
    condim: int = 3

    @property
    def mass(self) -> float:
        return sum(s.mass for s in self.shapes)


@dataclass(frozen=True)
class Place:
    """Where a thing is put away: a "bin" (an open box it is let go over) or a "bench" (a shoe bench
    against the wall, the floor under its seat open at the front, a thing pushed under it). Square to
    the room, `half` its outside half extents along x and y, `height` its rim's (a bench's seat's),
    `wall` its walls' (a bench's panels') thickness."""

    name: str
    title: str
    kind: str
    centre: tuple[float, float]
    half: tuple[float, float]
    height: float
    rgba: tuple[float, float, float, float]
    wall: float = 0.008
    model: str = "bin"

    def inside(self, x: float, y: float, inset: float = 0.0) -> bool:
        """Is (x, y) over this place's opening, `inset` in from its walls?"""
        return (abs(x - self.centre[0]) <= self.half[0] - self.wall - inset
                and abs(y - self.centre[1]) <= self.half[1] - self.wall - inset)


@dataclass(frozen=True)
class Furniture:
    """A piece of furniture fixed to the room, at `centre`: a "stool", a footstool whose top is
    `height` up, `half` its top's half extents across (along x when `facing` is +y) and deep. `facing`
    is the heading of a duck standing at its near edge, reaching for what sticks out over it."""

    name: str
    title: str
    kind: str
    centre: tuple[float, float]
    height: float
    facing: float
    rgba: tuple[float, float, float, float]
    half: tuple[float, float] = (0.0, 0.0)

    @property
    def radius(self) -> float:
        """How far it reaches out of its centre, over the floor."""
        return math.hypot(*self.half)

    def edge(self) -> np.ndarray:
        """The middle of its near edge, the one a duck reaching for it stands at (x, y)."""
        face = np.array([math.cos(self.facing), math.sin(self.facing)])
        return np.array(self.centre) - face * self.half[1]


def _okabe(hex_rgb: int) -> tuple[float, float, float, float]:
    """One of Okabe and Ito's colours, sRGB hex, as the linear rgba the physics and the page take."""
    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    channels = ((hex_rgb >> 16) & 0xFF, (hex_rgb >> 8) & 0xFF, hex_rgb & 0xFF)
    return (*(round(linear(c / 255.0), 4) for c in channels), 1.0)


# Okabe and Ito's colours (2008), told apart with every kind of colour vision: each thing wears one,
# and its place the same.
BLUE = _okabe(0x0072B2)
PINK = _okabe(0xCC79A7)  # their "reddish purple", which reads as pink
YELLOW = _okabe(0xF0E442)
VERMILION = _okabe(0xD55E00)
GREEN = _okabe(0x009E73)
_WHITE = (0.93, 0.93, 0.90, 1.0)
_INK = (0.12, 0.14, 0.18, 1.0)

# The sock: a child's cotton sock (size 27 to 30, 18 g) dropped on the floor in a heap, its foot lying
# flat with the heel on top, its leg folded over into a ridge standing 4.6 cm high, two layers of knit
# (6 mm). The ridge runs along y in its own frame, at x 0, the heap lying on beyond it (+x): a duck
# takes it from the ridge's free side, the heap away from its feet. The foot lies flat on the floor (a
# heap does not rock), and the leg is folded over onto it, its ridge rising from the foot's edge.
SOCK_CREST_M = 0.046
SOCK_FOLD_M = 0.006
_SOCK_FOOT_M = 0.008  # where the folded leg leaves the foot
_SOCK_WALL_M = SOCK_CREST_M - SOCK_FOLD_M / 2 - _SOCK_FOOT_M
SOCK_SHAPES = (
    Shape("box", (0.034, 0.026, 0.006), (0.031, 0.0, 0.006), 0.0072, PINK),
    Shape("ellipsoid", (0.014, 0.013, 0.009), (0.046, 0.012, 0.015), 0.0018, PINK),
    Shape("box", (SOCK_FOLD_M / 2, 0.026, _SOCK_WALL_M / 2), (0.0, 0.0, _SOCK_FOOT_M + _SOCK_WALL_M / 2), 0.0054, PINK),
    Shape("capsule", (SOCK_FOLD_M / 2, 0.024), (0.0, 0.0, SOCK_CREST_M - SOCK_FOLD_M / 2), 0.0036, PINK, yaw_deg=90.0),
)
# The pen: a ballpoint the shape of a BIC Cristal, 149 mm and 5.8 g: an 8.5 mm barrel, its tip, and a
# 10 mm cap with its clip standing 2.5 mm proud. It lies along its own x, the clip up.
PEN_SHAPES = (
    Shape("cylinder", (0.00425, 0.050), (-0.018, 0.0, 0.0), 0.0043, BLUE),
    Shape("capsule", (0.0015, 0.0025), (-0.0715, 0.0, 0.0), 0.0002, _WHITE),
    Shape("cylinder", (0.005, 0.0225), (0.0525, 0.0, 0.0), 0.0010, BLUE),
    Shape("box", (0.0165, 0.0015, 0.00125), (0.047, 0.0, 0.00625), 0.0003, BLUE),
)
# The phone: a Palm Phone (2018), 96.6 x 50.6 x 7.4 mm and 62.5 g, a real smartphone the jaw can lift.
# Measured: an iPhone SE's 113 g and an iPhone 14's 172 g slip out of the pads within half a second.
PHONE_HALF = (0.0483, 0.0253, 0.0037)

# Real things at their real sizes: a microduck is 27 cm tall and weighs 737 g, its head 280 g.
THINGS: tuple[Thing, ...] = (
    # A superball, 22 mm across and 6 g, lying on the floor where it stopped rolling. Rubber on a hard
    # floor: a rolling resistance of half a percent of its weight (MuJoCo's rolling friction is that
    # times its radius), so it rolls on when nudged.
    Thing("ball", "the ball", "toybox", (Shape("sphere", (0.011,), (0.0, 0.0, 0.0), 0.006, YELLOW),),
          rest_z=0.011, model="ball", region=((0.55, 0.95), (0.15, 0.50)),
          friction=(0.9, 0.005, 0.005 * 0.011), condim=6),
    Thing("sock", "the sock", "laundry", SOCK_SHAPES, rest_z=0.0, model="sock",
          region=((1.10, 1.45), (-0.15, 0.25)), friction=(1.0, 0.01, 0.002), condim=4),
    Thing("pen", "the pen", "wastebasket", PEN_SHAPES, rest_z=0.005, model="pen",
          region=((0.40, 0.70), (-0.75, -0.30)), friction=(0.45, 0.005, 0.0001), condim=4),
    # The phone lying on the footstool, screen up, its near end OVERHANG_M out over the edge.
    Thing("phone", "the phone", "phonebasket", (Shape("box", PHONE_HALF, (0.0, 0.0, 0.0), 0.0625, VERMILION),),
          rest_z=PHONE_HALF[2], model="phone", on="stool", grip="edge", friction=(0.5, 0.005, 0.0001)),
    # A child's sneaker, 18 cm long and 200 g: too heavy for the mouth. It waits in its lane, half a
    # metre short of the shoe bench, its worn sole sliding at a friction of 0.25 (its own: priority):
    # 0.49 N pushes it along the floor.
    Thing("sneaker", "the sneaker", "bench",
          (Shape("box", (0.090, 0.0325, 0.0125), (0.0, 0.0, -0.025), 0.090, _WHITE),
           Shape("box", (0.050, 0.030, 0.025), (-0.035, 0.0, 0.0125), 0.090, GREEN),
           Shape("box", (0.030, 0.029, 0.012), (0.045, 0.0, 0.0), 0.020, GREEN)),
          rest_z=0.0375, model="sneaker", region=((0.86, 1.04), (-0.66, -0.56)), grip="push",
          friction=(0.25, 0.005, 0.0001)),
)
OVERHANG_M = 0.03  # how far the phone's end sticks out over the footstool's edge

PLACES: tuple[Place, ...] = (
    Place("wastebasket", "the wastebasket", "bin", (1.97, 0.62), (0.11, 0.11), 0.08, BLUE, model="wastebasket"),
    Place("toybox", "the toy box", "bin", (1.96, 0.04), (0.12, 0.12), 0.08, YELLOW, model="toybox"),
    Place("laundry", "the laundry basket", "bin", (1.96, -0.55), (0.12, 0.09), 0.08, PINK, model="laundry"),
    # A basket on the floor beside the footstool, in line with its front edge: the phone, backed off the
    # footstool and carried sideways, is let go over it, 15 cm up.
    Place("phonebasket", "the phone basket", "bin", (0.66, 0.80), (0.08, 0.07), 0.06, VERMILION, 0.006,
          model="basket"),
    # A hall's shoe bench against the wall, 70 cm wide, 32 cm deep, its seat 45 cm up: shoes go on the
    # floor under the seat, between its side panels and in front of its back, open at the front (no
    # lip: a sneaker pushed there slides in). The duck, 27 cm tall, walks under the seat.
    Place("bench", "the shoe bench", "bench", (0.95, -1.04), (0.35, 0.16), 0.45, GREEN, 0.02, model="bench"),
)
BENCH_SEAT_M = 0.03  # the seat's thickness, on top of the panels
BIN_FLOOR_M = 0.004  # a bin's inside floor, over the room's

_OAK = (0.62, 0.45, 0.28, 1.0)
# A footstool, its top 20.5 cm up: what a standing duck reaches with its beak level (measured on velstand:
# the grip site between the pads goes from 20.6 to 23 cm up, 7 to 10.5 cm ahead of the trunk).
STOOL_TOP_M = 0.02
STOOL_LEG_R_M = 0.012
FURNITURE_LIST: tuple[Furniture, ...] = (
    Furniture("stool", "the footstool", "stool", (0.40, 0.95), 0.205, math.pi / 2, _OAK, half=(0.15, 0.13)),
)
# The sneaker's lane, painted on the floor in the bench's green: x then y ranges, from its arrows'
# tail to the bench's front; and the arrows themselves, chevrons pointing at the bench.
LANE = ((0.80, 1.10), (-0.86, -0.46))
LANE_LINE_M = 0.012
ARROWS_Y = (-0.50, -0.72, -0.80)

N_THINGS = len(THINGS)
PLACE_OF = {place.name: place for place in PLACES}
FURNITURE_OF = {piece.name: piece for piece in FURNITURE_LIST}
# What the guide walks the duck round, and out of before it turns: every piece of furniture and every
# place, `(name, centre, radius)`, a place's radius its corner's.
_FIXTURES = tuple([(piece.name, piece.centre, piece.radius) for piece in FURNITURE_LIST]
                  + [(place.name, place.centre, math.hypot(*place.half)) for place in PLACES])
# The order a seed lays the floor things out in: the most hemmed-in first.
DRAW_ORDER = tuple(sorted((k for k in range(N_THINGS) if THINGS[k].region), key=lambda k: (
    (THINGS[k].region[0][1] - THINGS[k].region[0][0]) * (THINGS[k].region[1][1] - THINGS[k].region[1][0]), k)))


def _quat_z(yaw: float) -> list[float]:
    return [math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)]


# MuJoCo lays a capsule or a cylinder along its geom's z; a thing's lie along its x, so each is turned onto x.
_ALONG_X = (math.cos(math.pi / 4), 0.0, math.sin(math.pi / 4), 0.0)


def shape_quat(shape: Shape) -> list[float]:
    """A shape's orientation in its thing's frame: its yaw about z, and a capsule or cylinder turned onto x."""
    quat = np.array(_quat_z(math.radians(shape.yaw_deg)))
    if shape.kind in ("capsule", "cylinder"):
        turned = np.zeros(4)
        mujoco.mju_mulQuat(turned, quat, np.array(_ALONG_X))
        quat = turned
    return [float(v) for v in quat]


def place_boxes(place: Place) -> list[tuple[str, tuple[float, float, float], tuple[float, float, float]]]:
    """A place's boxes, `(name, pos, half_extents)` in the room's frame: a bin's four walls round a thin
    bottom; a bench's two side panels and back, from the floor up to its seat, and the seat on them."""
    (cx, cy), (hx, hy), h, t = place.centre, place.half, place.height, place.wall
    if place.kind == "bench":
        panel = (h - BENCH_SEAT_M) / 2
        return [
            ("side_nx", (cx - hx + t / 2, cy, panel), (t / 2, hy, panel)),
            ("side_px", (cx + hx - t / 2, cy, panel), (t / 2, hy, panel)),
            ("back", (cx, cy - hy + t / 2, panel), (hx - t, t / 2, panel)),
            ("seat", (cx, cy, h - BENCH_SEAT_M / 2), (hx, hy, BENCH_SEAT_M / 2)),
        ]
    # a bin's bottom 4 cm thick, sunk into the floor to its 4 mm top: a ball let go from 20 cm as the beak
    # tips down lands at 2 m/s, a centimetre a physics step, and passes through a 4 mm board (measured; a
    # 2 cm one gives way at 3 m/s)
    return [
        ("bottom", (cx, cy, BIN_FLOOR_M - 0.02), (hx, hy, 0.02)),
        ("wall_px", (cx + hx - t / 2, cy, h / 2), (t / 2, hy, h / 2)),
        ("wall_nx", (cx - hx + t / 2, cy, h / 2), (t / 2, hy, h / 2)),
        ("wall_py", (cx, cy + hy - t / 2, h / 2), (hx - t, t / 2, h / 2)),
        ("wall_ny", (cx, cy - hy + t / 2, h / 2), (hx - t, t / 2, h / 2)),
    ]


def furniture_geoms(piece: Furniture) -> list[tuple[str, str, tuple[float, float, float], tuple[float, ...],
                                                    tuple[float, float, float, float]]]:
    """A piece of furniture's geoms, `(name, kind, pos, size, quat)` in the room's frame: a footstool's
    top on its four legs."""
    (cx, cy), h = piece.centre, piece.height
    turned = tuple(_quat_z(piece.facing - math.pi / 2))  # its x across the duck, its y away from it
    face = np.array([math.cos(piece.facing), math.sin(piece.facing)])
    across = np.array([face[1], -face[0]])
    hx, hy = piece.half
    geoms = [("top", "box", (cx, cy, h - STOOL_TOP_M / 2), (hx, hy, STOOL_TOP_M / 2), turned)]
    leg = (h - STOOL_TOP_M) / 2
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        at = np.array([cx, cy]) + across * sx * (hx - 0.025) + face * sy * (hy - 0.025)
        geoms.append((f"leg_{i}", "cylinder", (float(at[0]), float(at[1]), leg), (STOOL_LEG_R_M, leg), (1.0, 0.0, 0.0, 0.0)))
    return geoms


def lane_marks() -> list[tuple[str, tuple[float, float, float], tuple[float, float, float],
                               tuple[float, float, float, float]]]:
    """The sneaker's lane, paint on the floor (no physics): its outline, and chevrons pointing along
    it toward the shoe bench, `(name, pos, half_extents, quat)`."""
    (x0, x1), (y0, y1) = LANE
    w, z = LANE_LINE_M / 2, 0.0008
    upright = (1.0, 0.0, 0.0, 0.0)
    marks = [("lane_nx", (x0 + w, (y0 + y1) / 2, z), (w, (y1 - y0) / 2, z), upright),
             ("lane_px", (x1 - w, (y0 + y1) / 2, z), (w, (y1 - y0) / 2, z), upright),
             ("lane_py", ((x0 + x1) / 2, y1 - w, z), ((x1 - x0) / 2 - 2 * w, w, z), upright)]
    arm, spread = 0.055, math.radians(40.0)
    for i, y in enumerate(ARROWS_Y):
        cx = (x0 + x1) / 2
        for side in (-1, 1):
            # Each arm runs back from the chevron's point (toward -y, the bench) at `spread` off the lane.
            dx, dy = side * math.sin(spread), math.cos(spread)
            marks.append((f"arrow_{i}_{'nl'[side > 0]}", (cx + dx * arm / 2, y + dy * arm / 2, z),
                          (w, arm / 2, z), tuple(_quat_z(-side * spread))))
    return marks


def _on_furniture(thing: Thing, rng) -> list[float]:
    """Where `thing` waits on its furniture, a pose (position, quaternion), drawn from `rng`: the phone
    lying on the footstool along the way a duck reaching for it faces, its near end OVERHANG_M out
    over the edge, anywhere along the edge's middle 8 cm and turned up to 8 degrees."""
    piece = FURNITURE_OF[thing.on]
    face = np.array([math.cos(piece.facing), math.sin(piece.facing)])
    across = np.array([face[1], -face[0]])
    yaw = piece.facing + math.radians(rng.uniform(-8.0, 8.0))
    along = np.array([math.cos(yaw), math.sin(yaw)])
    near = piece.edge() + across * rng.uniform(-0.04, 0.04) - face * OVERHANG_M
    centre = near + along * PHONE_HALF[0]
    return [float(centre[0]), float(centre[1]), piece.height + thing.rest_z, *_quat_z(yaw)]


def mess(manifest: Manifest, seed: int) -> np.ndarray:
    """Where one seed lays the things out, (THINGS, POSE_WIDTH) in THINGS order: each thing's
    position and quaternion. The phone is set on its footstool (`_on_furniture`); the floor things
    lie in their regions at random headings, at least `spacing_m` from one another and clear of every
    piece of furniture. The same for every entrant, drawn from the seed's own stream."""
    rng = np.random.default_rng([zlib.crc32(manifest.id.encode()), seed, TIDY_STREAM])
    poses: dict[int, list[float]] = {}
    for k, thing in enumerate(THINGS):
        if thing.on:
            poses[k] = _on_furniture(thing, rng)
    for k in DRAW_ORDER:
        thing = THINGS[k]
        for _ in range(1000):
            (x0, x1), (y0, y1) = thing.region
            x, y, yaw = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(-math.pi, math.pi)
            clear = all(math.hypot(x - p[0], y - p[1]) >= manifest.tidy.spacing_m
                        for j, p in poses.items() if not THINGS[j].on)
            clear = clear and all(math.hypot(x - f.centre[0], y - f.centre[1]) >= f.radius + manifest.tidy.spacing_m / 2
                                  for f in FURNITURE_LIST)
            if clear:
                break
        else:
            raise RuntimeError(f"{manifest.id} seed {seed}: no room for {thing.name} {manifest.tidy.spacing_m} m from the rest")
        poses[k] = [x, y, thing.rest_z, *_quat_z(yaw)]
    return np.array([poses[k] for k in range(N_THINGS)])


def _geom_kind(kind: str) -> mujoco.mjtGeom:
    return {"box": mujoco.mjtGeom.mjGEOM_BOX, "sphere": mujoco.mjtGeom.mjGEOM_SPHERE,
            "capsule": mujoco.mjtGeom.mjGEOM_CAPSULE, "cylinder": mujoco.mjtGeom.mjGEOM_CYLINDER,
            "ellipsoid": mujoco.mjtGeom.mjGEOM_ELLIPSOID}[kind]


def _shape_size(shape: Shape) -> list[float]:
    return list(shape.size) + [0.0] * (3 - len(shape.size))


def compile_room(manifest: Manifest) -> mujoco.MjModel:
    """A room's model: the duck with its real mouth (`arena.mouth`: Pollen's jaw on its hinge, its
    pads, its servo), the floor and walls (`arena.course`), the furniture and the places fixed to the
    world, and each thing on a free joint, a phone's strap and the phone hung on ball joints under its
    bead. Nothing welds or excludes: a thing touches the head as it touches anything, and the mouth
    holds it only by its pads' contacts. The keyframe holds the things where they were built; a run
    lays out its seed's mess (`lay_out`)."""
    spec = _motorized(*build_course_xml(manifest))
    mouth.articulate(spec)
    mouth.add_grip_site(spec)
    world = spec.worldbody
    for piece in FURNITURE_LIST:
        body = world.add_body(name=f"{FURNITURE}{piece.name}")
        for part, kind, pos, size, quat in furniture_geoms(piece):
            body.add_geom(name=f"{FURNITURE}{piece.name}/{part}", type=_geom_kind(kind), pos=list(pos),
                          size=list(size) + [0.0] * (3 - len(size)), quat=list(quat), rgba=list(piece.rgba))
    for place in PLACES:
        body = world.add_body(name=f"{PLACE}{place.name}")
        for part, pos, half in place_boxes(place):
            body.add_geom(name=f"{PLACE}{place.name}/{part}", type=mujoco.mjtGeom.mjGEOM_BOX,
                          pos=list(pos), size=list(half), rgba=list(place.rgba))
    for k, thing in enumerate(THINGS):
        name = f"{THING}{thing.name}"
        body = world.add_body(name=name, pos=[0.6 + 0.3 * k, 0.0, thing.rest_z + 0.2])
        body.add_freejoint(name=name)
        for i, shape in enumerate(thing.shapes):
            # A thing's own friction holds wherever it touches but the mouth's pads (MuJoCo otherwise
            # takes the greater of two); the pads' priority is the higher, so rubber grips.
            body.add_geom(name=f"{name}/{i}", type=_geom_kind(shape.kind), size=_shape_size(shape),
                          pos=list(shape.pos), quat=shape_quat(shape), mass=shape.mass, rgba=list(shape.rgba),
                          friction=list(thing.friction), condim=thing.condim, priority=1)
    model = _compiled(spec)
    key = model.key(manifest.start.keyframe).id
    mouth.fix_keyframe(model, key, JOINT_NAMES, DEFAULT_POSE)
    for thing in THINGS:
        adr = _qpos(model, thing)
        model.key_qpos[key, adr:adr + POSE_WIDTH] = model.qpos0[adr:adr + POSE_WIDTH]
    return model


def _qpos(model, thing: Thing) -> int:
    return int(model.jnt_qposadr[model.joint(f"{THING}{thing.name}").id])


def lay_out(model, manifest: Manifest, seed: int) -> np.ndarray:
    """Write seed `seed`'s mess into the model's keyframe and return it as `mess` does."""
    poses = mess(manifest, seed)
    key = model.key(manifest.start.keyframe).id
    for thing, pose in zip(THINGS, poses):
        adr = _qpos(model, thing)
        model.key_qpos[key, adr:adr + POSE_WIDTH] = pose
    return poses


def _to_outline(point, place: Place) -> float:
    """How far `point` (x, y) is from `place`'s outline on the way to its middle (negative inside it)."""
    p = np.asarray(point[:2], dtype=float)
    d = np.asarray(place.centre, dtype=float) - p
    span = float(np.linalg.norm(d))
    if span < 1e-9:
        return -1.0
    d /= span
    enter = -math.inf
    for axis in (0, 1):
        lo, hi = place.centre[axis] - place.half[axis], place.centre[axis] + place.half[axis]
        if abs(d[axis]) < 1e-12:
            if not lo <= p[axis] <= hi:
                return math.inf
            continue
        t1, t2 = (lo - p[axis]) / d[axis], (hi - p[axis]) / d[axis]
        enter = max(enter, min(t1, t2))
    return enter


def _yaw(quat) -> float:
    w, x, y, z = (float(v) for v in quat)
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def _wrap(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


class _Room:
    """The room between control steps: what the mouth holds, what is put away, and since when.

    Nothing here moves a thing but the floor's rolling resistance on a ball (`roll`): the mouth holds what its
    pads squeeze, and `update` only reads the contacts. A thing is in the mouth while it touches the upper pad and a jaw pad; it is
    held once it has been in the mouth HOLD_S off everything but the duck, HOLD_UP_M over where it
    waited; it is put away once it lies still REST_S inside its place, out of the mouth, and is no
    longer once it leaves its place (`_in_place`). `away` keeps every stretch of frames a thing lay
    put away, `[thing, from, to]`, `to` None for one it still lies put away at."""

    def __init__(self, model, data, manifest: Manifest):
        self.model, self.data, self.rules = model, data, manifest.tidy
        self.bodies = [model.body(f"{THING}{t.name}").id for t in THINGS]
        self.qpos = [_qpos(model, t) for t in THINGS]
        self.dofs = [int(model.jnt_dofadr[model.joint(f"{THING}{t.name}").id]) for t in THINGS]
        self.geoms = [[g for g in range(model.ngeom) if model.geom_bodyid[g] == b] for b in self.bodies]
        self.light = [t.grip != "push" for t in THINGS]  # the mouth takes it
        self.top, self.jaw = mouth.pads(model)
        self.duck = model.body("trunk_base").id
        self.grip = model.site(mouth.GRIP).id
        self.head = model.body(HEAD).id
        self.jaw_body = model.body(mouth.JAW).id
        self.mouth_qpos = int(model.jnt_qposadr[model.joint(mouth.MOUTH_JOINT).id])
        self.mouth_act = int(model.actuator(mouth.MOUTH_ACTUATOR).id)
        self.floor = model.geom("floor").id
        self.rolling = [(k, ROLLING[t.name], float(model.body_subtreemass[self.bodies[k]]))
                        for k, t in enumerate(THINGS) if t.name in ROLLING]
        self.bound = [max(float(np.linalg.norm(model.geom_pos[g])) + model.geom_rbound[g] for g in geoms)
                      for geoms in self.geoms]
        self.rest_z: list[float | None] = [None] * N_THINGS  # where each waited, its first body's height
        self.held: int | None = None
        self.in_mouth: list[bool] = [False] * N_THINGS
        self.lifted = [0] * N_THINGS  # steps in the mouth, off everything else, up from where it waited
        self.tidied_at: list[int | None] = [None] * N_THINGS
        self.away: list[list] = []
        self.resting = [0] * N_THINGS
        self.rest_steps = round(REST_S / CTRL_DT)
        self.hold_steps = round(HOLD_S / CTRL_DT)

    @property
    def left(self) -> int:
        return sum(1 for at in self.tidied_at if at is None)

    def position(self, k: int) -> np.ndarray:
        return self.data.xpos[self.bodies[k]]

    def speed(self, k: int) -> float:
        return float(np.linalg.norm(self.data.cvel[self.bodies[k]][3:]))

    def touch(self, k: int) -> tuple[bool, bool, bool]:
        """Thing k's contacts: (its first body on the upper pad, on a jaw pad, any of its bodies on
        anything but the duck)."""
        model, top, jaw, mine = self.model, self.top, self.jaw, {self.bodies[k]}
        on_top = on_jaw = elsewhere = False
        first = self.bodies[k]
        for c in self.data.contact[:self.data.ncon]:
            b1, b2 = model.geom_bodyid[c.geom1], model.geom_bodyid[c.geom2]
            if b1 in mine:
                body, other = b1, c.geom2
            elif b2 in mine:
                body, other = b2, c.geom1
            else:
                continue
            if other in top:
                on_top = on_top or body == first
            elif other in jaw:
                on_jaw = on_jaw or body == first
            elif model.body_rootid[model.geom_bodyid[other]] != self.duck and model.geom_bodyid[other] not in mine:
                elsewhere = True
        return on_top, on_jaw, elsewhere

    def head_touches(self, k: int) -> bool:
        """Does the head or the jaw touch thing k or a piece of furniture?"""
        model = self.model
        for c in self.data.contact[:self.data.ncon]:
            b1, b2 = model.geom_bodyid[c.geom1], model.geom_bodyid[c.geom2]
            ours = (b1 in (self.head, self.jaw_body)), (b2 in (self.head, self.jaw_body))
            if ours[0] == ours[1]:
                continue
            other = b2 if ours[0] else b1
            if other in {self.bodies[k]} or model.body(other).name.startswith(FURNITURE):
                return True
        return False

    def _in_place(self, k: int) -> bool:
        """Does thing k lie in its place: over its opening, and no higher than a little over its rim?"""
        place = PLACE_OF[THINGS[k].place]
        x, y, z = self.data.xpos[self.bodies[k]]
        return place.inside(x, y) and z < place.height + 0.05

    def _put_away(self, k: int) -> bool:
        still = self._in_place(k) and not self.in_mouth[k] and self.speed(k) < REST_SPEED
        self.resting[k] = self.resting[k] + 1 if still else 0
        return self.resting[k] >= self.rest_steps

    def update(self, frame: int) -> None:
        """Judge the step that recorded `frame`."""
        for k in range(N_THINGS):
            if self.rest_z[k] is None:
                self.rest_z[k] = float(self.position(k)[2])
            on_top, on_jaw, elsewhere = self.touch(k)
            self.in_mouth[k] = on_top and on_jaw
            up = float(self.position(k)[2]) >= self.rest_z[k] + HOLD_UP_M
            self.lifted[k] = self.lifted[k] + 1 if self.in_mouth[k] and up and not elsewhere else 0
            if self.lifted[k] >= self.hold_steps:
                self.held = k
            if self.held == k and not self.in_mouth[k]:
                self.held = None
            if self.tidied_at[k] is not None and not self._in_place(k):
                # Out of its place: it scores no more, and is to be put away again.
                self.tidied_at[k] = None
                for span in self.away:
                    if span[0] == k and span[2] is None:
                        span[2] = frame
            if self.tidied_at[k] is None and self._put_away(k):
                self.tidied_at[k] = frame
                self.away.append([k, frame, None])

    def roll(self) -> None:
        """Before a control step: the floor's rolling resistance (ROLLING) on a thing rolling on it, a force
        against its rolling of its coefficient times its weight, never more than stops it within the step (a
        solid ball rolls with 7/5 of its mass)."""
        d = self.data
        for k, coefficient, mass in self.rolling:
            body = self.bodies[k]
            d.xfrc_applied[body, :3] = 0.0
            if not any(self.floor in (c.geom1, c.geom2) and (c.geom1 in self.geoms[k] or c.geom2 in self.geoms[k])
                       for c in d.contact[:d.ncon]):
                continue
            velocity = d.qvel[self.dofs[k]:self.dofs[k] + 2]
            speed = float(np.hypot(*velocity))
            if speed > 1e-4:
                force = min(coefficient * mass * 9.81, 1.4 * mass * speed / CTRL_DT)
                d.xfrc_applied[body, :2] = -force * velocity / speed

    def record(self, out: np.ndarray) -> None:
        """Every thing's pose this step, its position and quaternion, into `out` (THINGS, POSE_WIDTH)."""
        d = self.data
        for i, b in enumerate(self.bodies):
            out[i, :3] = d.xpos[b]
            out[i, 3:] = d.xquat[b]

    def mouth_angle(self) -> float:
        return float(self.data.qpos[self.mouth_qpos])


@dataclass(frozen=True)
class Pick:
    """The ground pick the guide runs, as the robot's daemon runs it: its phase (robotd's `route`: the twist
    [cos 2 pi phi, sin 2 pi phi, 0], the head and body zeroed but for the flag, phi from 0 at 1/`period_s` a
    second, handed back at `end_phase`); the mouth opened at phi 0 and shut from `close_phase` (robotd leaves
    the mouth to its client during a pick); and where the open mouth comes down, measured on a free pick: the
    middle of its gap `pocket_ahead` ahead of the trunk and `pocket_side` to its left."""

    period_s: float = 4.0
    end_phase: float = 0.7
    close_phase: float = 0.30
    pocket_ahead: float = 0.064
    pocket_side: float = 0.0


# The reference duck's floor pick (arena/assets/policies/tidy_floor_pick.onnx): Pollen's `alpha_ground_pick`
# (microduck-policies@236d1835, Apache-2.0) fine-tuned to reach the floor, its contract the official one (61
# observations, 14 actions, the phase in the twist): period 4 s, the mouth shut from 0.45, handed back at 0.95.
# Where its open mouth comes down, measured at the bottom of a free pick in the Arena: the middle of its gap
# 8.06 cm ahead of the trunk and 4.97 cm to its left, 0.89 cm over the floor, the beak 66 degrees down.
# (Pollen's own pick, handed back at 0.7 and shut at 0.30, stops its beak 2.8 cm over the floor by design.)
GROUND_PICK = Pick(period_s=4.0, end_phase=0.95, close_phase=0.45, pocket_ahead=0.0806, pocket_side=0.0497)
FLAG_INDEX = 12  # the command's body yaw, body[5]: the flag `arena.selector` routes on

# Walking. velstand stands still under a command of about 0.35 (measured: 0.2 m/s and 0.5 rad/s in place
# leave it standing; 0.3 steps), so the guide never asks for less when it means to move.
MIN_WALK_MS = 0.45
SLOW_M = 0.25  # it slows the duck down over the last this-many metres to where it stops
ARRIVE_M = 0.03  # close enough to where the guide stops the trunk
TURN_ONLY_RAD = 0.7  # further off than this, the guide turns the duck on the spot
NEAR_TURN_RAD = 0.3  # and, near furniture, further off than this: a duck walking off its line clips a leg
TURN_SPOT = 2.2  # rad/s asked to turn on the spot: velstand turns about 0.9 rad/s for it
TURNING = 1.5  # asked for less, a standing duck does not turn
MAX_YAW_RATE = 1.5  # walking
STALL_S = 1.5  # a duck asked to move that has got no further than these two in this long is asked harder
STALL_M = 0.03
STALL_RAD = 0.2
LOOK_RAD = 0.5  # the most the head is turned toward where the duck is going
BEHIND_RAD = 2.6  # a heading error past this is behind the duck: it keeps turning the way it was
CLEAR_M = 0.12  # the guide walks the trunk this far clear of a loose thing, furniture or a place in its way
WALL_CLEAR_M = 0.10  # and stands it no nearer a wall than this
HEAD_RATE = 0.03  # rad a control step: the head moved to a pose

# Lining up. velstand's measured nudges from standing, each followed by NUDGE_REST_S standing still: forward
# 0.5 m/s for 0.1 s moves the trunk 12 to 16 mm on (and turns it 5 to 10 degrees right), 0.2 s 62 mm; back
# -0.45 for 0.3 s moves it 3 to 5 mm back, 0.5 s 57 mm; sideways 0.4 for 0.1 s 4 to 7 mm, 0.2 s 25 to 35 mm;
# turning 2.5 rad/s for 0.1 s 8 to 12 degrees.
NUDGES = {
    "on": ((0.5, 0.0, 0.0), 0.1), "on_far": ((0.5, 0.0, 0.0), 0.2),
    "back": ((-0.45, 0.0, 0.0), 0.3), "back_far": ((-0.45, 0.0, 0.0), 0.5),
    "left": ((0.0, 0.4, 0.0), 0.1), "left_far": ((0.0, 0.4, 0.0), 0.2),
    "right": ((0.0, -0.4, 0.0), 0.1), "right_far": ((0.0, -0.4, 0.0), 0.2),
    "turn_left": ((0.0, 0.0, 2.5), 0.1), "turn_right": ((0.0, 0.0, -2.5), 0.1),
}
NUDGE_REST_S = 0.6
NUDGE_FAR_M = 0.03  # further off than this, the longer nudge
NUDGES_MAX = 40  # nudges before it picks wherever it stands
STAGE_M = 0.20  # it walks to a stand this far back along the way it will face, then on to it
WALK_ON_M = 0.10  # and walks on until this far short of it, then nudges: velstand stops a few cm on
# How closely it lines up: along the way it faces, across it, and its heading (m, m, rad), per thing kind.
LINE_UP = {"ball": (0.004, 0.004, None), "sock": (0.004, 0.010, 0.17), "pen": (0.004, 0.025, 0.26),
           "phone": (0.005, 0.006, 0.10)}
# How the pen is taken: "across" the beak, or in line with it, from its "tip" end or its "cap" end (the pen,
# 14.9 cm, is longer than the pads are wide, 8.3 cm: across, their flat faces pinch it along it). In line, the
# mouth comes down PEN_INLINE_M behind the pen's middle, 2.5 cm in from its near end, the rest of it out ahead
# of the beak and clear of the feet; lined up to PEN_INLINE_LINE_UP.
PEN_GRIP = "across"
# Across, the mouth comes down over the joint of the cap and the barrel, PEN_CAP_JOINT_M from the pen's middle
# toward its cap: the cap, 10 mm across, and its clip stand the barrel up off the floor beside it, so the jaw's
# lip slides in under it there, and the thicker cap squeezes harder (measured: lined up 3 cm toward the cap, the
# pick lifts the pen in every physics tried; 3 cm toward the tip, over the barrel alone, in none).
PEN_CAP_JOINT_M = 0.03
PEN_INLINE_M = 0.05
PEN_INLINE_LINE_UP = (0.008, 0.004, 0.12)  # its heading within 0.12 rad: velstand's turning nudge is 8 to 12 degrees
SETTLE_S = 0.6  # standing still this long before a pick
CHECK_S = 0.8  # after a pick, standing, mouth shut: the room has had HOLD_S to say it is held
GRASP_TRIES = 2  # picks of a thing before the guide tries another
RETRY_M = 0.10  # a ball a pick missed still this near where the mouth comes down is nudged back to from there
# What a missed pick is nudged back to from where the duck stands; anything else it backs straight off first:
# a missed pick drags a sock toward the feet, and nudged back to from there, a foot treads on its crest
# (measured on 16 seeds, the sock alone: one fall nudging back to it, none backing off first, as many put away).
RETRY_IN_PLACE = ("ball",)

# Carrying a thing off the floor: the beak raised (neck level, head pitched -1 rad: on velstand the beak 25 degrees
# up standing, 35 to 38 walking), so its weight presses it into the mouth (measured: carried beak down, a crumpled
# sock slips out).
CARRY_HEAD = (0.0, -1.0)
LET_GO_S = 0.8  # the mouth open this long over a place
# Carried with the beak raised, a thing is only some 5 cm ahead of the trunk: walked on until it is over a bin's
# opening, the duck's feet climb the bin's wall and it tips over. It stops PLACE_STOP_M short of the wall (its feet
# 2.5 cm clear), then its head reaches the thing out over the opening (REACH_HEAD), stepping on a nudge or two if
# that is not far enough, and lets go.
PLACE_STOP_M = 0.07
# A bin against the far wall is walked up to square to it: to a stand CARRY_STAGE_M further out, in front of its
# middle, the duck turned there to face it, then straight on (measured: walked up to a bin's middle from aside, a
# duck turning on the spot at its wall to face it treads on the wall, the sock alone 2 falls in 16).
CARRY_STAGE_M = 0.15
BIN_CLEAR_M = 0.03  # a thing off the floor this near a bin's wall, or in it, the guide leaves be
CARRY_FACING = {"wastebasket": 0.0, "toybox": 0.0, "laundry": 0.0}  # the way it faces each, toward the far wall
REACH_HEAD = (-1.2, -0.5)  # neck forward: the grip site 9.9 cm ahead of the trunk, 20 cm up (6.7 cm carrying), measured
REACH_NUDGES = 2
DROP_HEAD_PITCH = 0.6  # letting go, the beak tipped down: carried beak up, an open jaw keeps a ball on it
LET_GO_INSET_M = 0.01  # how far inside a place's opening the held thing's middle must be to be let go
BACK_OFF_S = 1.0  # let go, it backs off this long at BACK_OFF_MS before it turns away
BACK_OFF_MS = -0.45

# The phone, bitten off the footstool with the walk's head, the beak level (velstand's head command, the
# grip site aimed in a closed loop as C's take did): the trunk stands REACH_M short of where the mouth
# takes it, BITE_IN_M in from its end; the grip site is first held OUT_M out along the beak, the upper pad
# PAD_CLEAR_M over the phone; the mouth opens, slides in, shuts, lifts LIFT_M and pulls back PULL_M; the duck
# backs off, then carries it sideways to its basket (measured: velstand walking forward shakes a phone out of
# the pads within 2 to 4 s; sidestepping at 0.4 it holds a 62.5 g phone 6 to 26 s).
REACH_M = 0.095  # the phone's end 8 cm ahead of the trunk: the open jaw's lip swings down clear of it
BITE_IN_M = 0.015
OUT_M = 0.03
ABOVE_M = 0.015  # the grip site first aimed this far over the phone's top and further back, clear of it
HIGH_HEAD = (0.0, -0.3)  # neck pitch, head pitch walking up to the phone
PAD_CLEAR_M = 0.003
GRIP_UNDER_M = 0.0023  # the grip site sits this far under the upper pad (arena/mouth.py GRIP_POS)
LIFT_M = 0.02
# The beak tipped up LIFT_UP lifting, so a phone held by its end clears the footstool's top, and PHONE_CARRY_TIP
# further carried: tipped up, the phone's weight draws it into the mouth rather than out of it (measured on 16 seeds,
# the phone alone: 0.25 and 0, 9 put away; 0.5 and 0.4, 14, no fall).
LIFT_UP = 0.5
PHONE_CARRY_TIP = 0.4
PULL_M = 0.03
PULL_S, LIFT_S = 1.2, 1.5  # how long it draws the phone in, then lifts it
AIM_GAIN, AIM_STEP, AIM_DAMP_M, AIM_PITCH_M = 0.3, 0.03, 0.03, 0.03
IN_GAIN, IN_STEP = 0.15, 0.01
LIFT_GAIN, LIFT_STEP = 0.15, 0.008
AIM_BOX = ((-1.8, 0.4), (-1.0, 1.0), (-0.5, 0.5))  # neck pitch, head pitch, head yaw (rad, from default)
AIM_OK_M = 0.004
OPEN_S = 0.5
SHUT_S = 0.6
BACK_S = 1.0  # backing off the footstool with the phone, at BACK_OFF_MS
SIDE_MS = 0.4  # sidestepping to the basket
SIDE_TURN_GAIN, SIDE_TURN = 2.0, 0.8  # its heading held sidestepping (rad/s per rad, at most)
SIDE_ON_GAIN, SIDE_ON = 3.0, 0.3  # and the phone kept on the basket's line (m/s per m, at most)
SIDE_S = 30.0  # the longest sidestep before it lets go wherever it is

# Pushing the sneaker under the shoe bench, at the walk's least pace (velstand pushes it at its least walking
# speed), straight in: measured on 16 seeds, the sneaker alone, 16 put away in 7 to 18 s and no fall. Aimed at
# the bench's middle instead, a sneaker that slid aside is pushed in at a slant and the duck, lining up again,
# walks round a side panel's front edge and trips on it.
PUSH_GAP_M = 0.11  # from the sneaker's back to the trunk lining up behind it: the feet's reach and a margin
PUSH_OFF_M = 0.12  # the sneaker this far off the duck's line ahead: line up again
PUSH_LOST_M = 0.35  # or this far ahead of the duck's front: lost, line up again
PUSH_S = 50.0  # the longest the guide spends on one push before trying another thing
PUSH_TURN = 0.6  # rad/s: the most the guide turns a duck pushing
PUSH_REACH_M = 0.12  # pushed straight in where it is, but never aimed nearer a side panel than this
PUSH_IN_M = 0.03  # pushed until its middle is this far inside the bench's opening, then let be
PUSH_PANEL_M = 0.06  # a sneaker in front of the bench this near a side panel would hit it: let be
PUSH_BACK_S = 1.5  # backing straight off it this long, squared to the bench
PUSH_UNDER_S = 1.0  # and out from under the bench, before lining up again
PUSH_SIDE_GAIN = 4.0  # rad of turn per metre the sneaker slid aside of the duck's line
PUSH_STAGE_M = 0.15  # it lines the duck up this much further back first, and walks it on from there
FACE_RAD = 0.2
APPROACH_S = 40.0  # walking to and lining up for a thing, before it tries another


class _Guide:
    """The course's guide: the command each control step, and the mouth's servo, from where the duck
    and the things are, as Pollen's daemon drives a microduck (robotd's intents and autod's brain: walk,
    stop, pick, carry).

    It never reads the policy, only the physics, as the lane's heading hold does, so every entrant is
    guided by the same rules. It takes the phone off its footstool first, then pushes the sneaker, then
    picks the things off the floor; a thing it failed at it tries again after the others. It walks the duck at its cruising speed (never under MIN_WALK_MS),
    slowing over the last SLOW_M, and turns it on the spot when it faces more than TURN_ONLY_RAD away.

    A thing on the floor it walks up to from STAGE_M back along the way the pick wants it faced (a sock's
    ridge across the beak from its free side, a pen across the beak, a ball any way), lines the duck up
    with velstand's nudges until the thing lies where the open mouth comes down (`Pick`), stands it still
    SETTLE_S, and runs the ground pick: the flag up, the phase written into the twist, the mouth opened at
    phi 0 and shut at `close_phase`, handed back to the walk at `end_phase`. Standing CHECK_S, mouth shut,
    it asks the room whether the thing is held; if so, it raises the beak to CARRY_HEAD and walks it to its
    place, lets go over it and backs off. If not, it lines up and picks again, GRASP_TRIES times in all.

    The phone it walks up to at the footstool's edge, lines up, aims the beak level at the phone's end in
    a closed loop (the walk's head command, nothing slaved), opens, slides in, shuts, lifts and pulls back,
    backs off, sidesteps to the basket and lets go over it. The sneaker it lines up behind and pushes along
    its lane, straight under the shoe bench."""

    def __init__(self, manifest: Manifest, room: _Room, adr, command: np.ndarray, pick: Pick = GROUND_PICK):
        self.rules, self.room, self.adr, self.pick = manifest.tidy, room, adr, pick
        course = manifest.course
        self.room_x = (-course.back_m, course.size_m[0] - course.back_m)  # the room's floor, inside its walls
        self.room_half_y = course.size_m[1] / 2
        self.base = np.asarray(command, dtype=np.float64)
        self.cruise = max(float(self.base[0]), MIN_WALK_MS)
        self.target: int | None = None
        self.since = 0
        self.phase: str | None = None
        self.phase_at = 0
        self.carrying: int | None = None
        self.letting_go: int | None = None
        self.leaving: str | None = None
        self.mouth_cmd = mouth.CLOSED
        self.staged = False
        self.at_stage = False
        self.lined = False
        self.nudge: tuple[str, int] | None = None  # the nudge under way and the step it ends
        self.nudges = 0
        self.picks = 0
        self.picking = 0  # control steps into the ground pick
        self.tries = [0] * N_THINGS
        self.lost = [False] * N_THINGS
        self.still: tuple[int, float, float, float] | None = None
        self.turning = 0.0
        self.lift_from: np.ndarray | None = None
        self.side_since = 0
        self.head_up = False  # the head held high (HIGH_HEAD), walking up to the phone
        self.lifting = False  # after a pick, the beak going up toward CARRY_HEAD: the thing is in the mouth or up
        self.retreat = -1  # backing off a thing it failed to pick until this step
        self.walk_heading: float | None = None  # the way it walks up to a thing taken any way round, chosen once
        self.reaching = False  # at a place's wall, the head reaching what it carries out over the opening
        self.carry_staged = False  # at the stand in front of a bin, turned to face it
        self.phone_tip: np.ndarray | None = None  # the head the phone is carried with, its beak tipped further up
        self.push_back = -1  # backing straight off the sneaker until this step
        model = room.model
        joints = [model.joint(name).id for name in HEAD_JOINTS]
        self.head_dofs = np.array([model.jnt_dofadr[j] for j in joints])
        self.asked_head = np.zeros(3)

    # --- where things are -------------------------------------------------------------------------

    def _pose(self) -> tuple[np.ndarray, float]:
        q = self.room.data.qpos
        return q[self.adr.free:self.adr.free + 3], _yaw(q[self.adr.free + 3:self.adr.free + 7])

    def _takeable(self, k: int) -> bool:
        """Whether the guide goes for thing k: not one it lost, nor a thing off the floor lying in a bin's opening or
        against its wall (in its own, it is being put away as it settles; in another, the mouth cannot reach in, and
        walked up to, the duck treads on the bin's wall)."""
        if self.lost[k]:
            return False
        if THINGS[k].grip != "floor":
            return True
        where = self.room.position(k)[:2]
        return not any(place.kind == "bin" and _to_outline(where, place) < BIN_CLEAR_M for place in PLACES)

    def _choose(self) -> int | None:
        """The next thing to tidy: of those tried least often, the phone, then the sneaker (each quick, near where the
        duck starts), then the floor's, the more points first, in THINGS' order at equal points."""
        loose = [k for k in range(N_THINGS) if self.room.tidied_at[k] is None and k != self.carrying
                 and self._takeable(k)]
        if not loose:
            return None
        order = {"edge": 0, "push": 1, "floor": 2}
        worth = dict(self.rules.points)
        return min(loose, key=lambda k: (self.tries[k], order[THINGS[k].grip], -worth[THINGS[k].name], k))

    def _give_up(self, step: int) -> None:
        self.head_up = False
        if self.target is not None:
            self.tries[self.target] += 1
            if THINGS[self.target].grip == "floor":
                self.retreat = step + round(BACK_OFF_S / CTRL_DT)  # straight off it before turning to the next
        self.target, self.phase, self.since = None, None, step
        self.staged = self.at_stage = self.lined = False
        self.nudge, self.nudges, self.picks = None, 0, 0
        self.mouth_cmd = mouth.CLOSED

    def _go(self, phase: str, step: int) -> None:
        self.phase, self.phase_at = phase, step

    def _facing(self, k: int, trunk) -> float:
        """The heading the duck takes thing k at: a sock's ridge across the beak from its free side, a pen
        across the beak from the side nearer the duck, a ball from where the duck is."""
        name, pos = THINGS[k].name, self.room.position(k)
        if THINGS[k].on:
            return FURNITURE_OF[THINGS[k].on].facing
        yaw = _yaw(self.room.data.xquat[self.room.bodies[k]])
        if name == "sock":
            return yaw
        if name == "pen":
            if PEN_GRIP != "across":  # in line, from its tip end (its +x ahead) or its cap end
                return yaw if PEN_GRIP == "tip" else _wrap(yaw + math.pi)
            # from the side nearer the duck, unless the stand it walks to first on that side lies where the walk
            # keeps clear of (by the shoe bench, a bin, the footstool, a wall: the duck circles it and never gets there)
            options = (yaw + math.pi / 2, yaw - math.pi / 2)
            here = math.atan2(pos[1] - trunk[1], pos[0] - trunk[0])
            return min(options, key=lambda h: (not self._clear(self._spot(k, h) - STAGE_M * np.array(
                [math.cos(h), math.sin(h)])), abs(_wrap(h - here))))
        return math.atan2(pos[1] - trunk[1], pos[0] - trunk[0])

    def _mouth_point(self, k: int) -> np.ndarray:
        """Where on thing k the mouth comes down (x, y): its middle, but a pen taken across, over its cap's
        joint with its barrel (PEN_CAP_JOINT_M toward the cap, the pen's +x)."""
        where = self.room.position(k)[:2]
        if THINGS[k].name == "pen" and PEN_GRIP == "across":
            along = self.room.data.xmat[self.room.bodies[k]].reshape(3, 3)[:2, 0]
            where = where + along / max(float(np.linalg.norm(along)), 1e-9) * PEN_CAP_JOINT_M
        return where

    def _spot(self, k: int, heading: float) -> np.ndarray:
        """Where the trunk stands to take thing k facing `heading` (x, y)."""
        face = np.array([math.cos(heading), math.sin(heading)])
        left = np.array([-face[1], face[0]])
        if THINGS[k].grip == "edge":
            return self._edge_point(k)[:2] + face * BITE_IN_M - face * REACH_M
        ahead = self.pick.pocket_ahead + (PEN_INLINE_M if THINGS[k].name == "pen" and PEN_GRIP != "across" else 0.0)
        return self._mouth_point(k) - face * ahead - left * self.pick.pocket_side

    def _near_pick(self, k: int, trunk, yaw) -> bool:
        """Whether thing k lies within RETRY_M of where the open mouth comes down, the duck as it stands."""
        face = np.array([math.cos(yaw), math.sin(yaw)])
        left = np.array([-face[1], face[0]])
        ahead = self.pick.pocket_ahead + (PEN_INLINE_M if THINGS[k].name == "pen" and PEN_GRIP != "across" else 0.0)
        where = trunk[:2] + face * ahead + left * self.pick.pocket_side
        return float(np.linalg.norm(self._mouth_point(k) - where)) <= RETRY_M

    def _edge_point(self, k: int) -> np.ndarray:
        """The middle of the phone's end that sticks out over the footstool's edge, on its top face."""
        body = self.room.bodies[k]
        frame = self.room.data.xmat[body].reshape(3, 3)
        piece = FURNITURE_OF[THINGS[k].on]
        face = np.array([math.cos(piece.facing), math.sin(piece.facing), 0.0])
        along = frame[:, 0] * math.copysign(1.0, float(frame[:, 0] @ face))
        return self.room.data.xpos[body] - along * PHONE_HALF[0] + frame[:, 2] * PHONE_HALF[2]

    # --- walking ----------------------------------------------------------------------------------

    def _turn(self, error: float) -> float:
        if abs(error) > BEHIND_RAD and self.turning:
            error = math.copysign(abs(error), self.turning)
        self.turning = math.copysign(1.0, error) if error else self.turning
        return float(np.clip(self.rules.gain * error, -MAX_YAW_RATE, MAX_YAW_RATE))

    def _turn_on_spot(self, error: float) -> float:
        return math.copysign(TURN_SPOT, error)

    def _detour(self, trunk, goal, skip: int | None, beside: str | None = None):
        """Where to head for `goal` from `trunk`: straight there, or, when a loose thing other than
        `skip` or a piece of furniture other than `beside` lies in the way, past the nearest such on
        the side the path already leans to, CLEAR_M beyond its reach."""
        start, end = np.asarray(trunk[:2], dtype=float), np.asarray(goal[:2], dtype=float)
        span = float(np.linalg.norm(end - start))
        if span < 1e-6:
            return goal
        along = (end - start) / span
        left = np.array([-along[1], along[0]])
        obstacles = [(self.room.position(k)[:2], self.room.bound[k]) for k in range(N_THINGS)
                     if k != skip and k != self.carrying and self.room.tidied_at[k] is None and not THINGS[k].on]
        obstacles += [(np.array(centre), radius) for name, centre, radius in _FIXTURES if name != beside]
        nearest = None
        for centre, reach in obstacles:
            offset = centre - start
            ahead, aside = float(offset @ along), float(offset @ left)
            clear = CLEAR_M + reach
            if 0.0 < ahead < span and abs(aside) < clear and (nearest is None or ahead < nearest[0]):
                nearest = (ahead, centre, aside, clear)
        if nearest is None:
            return goal
        _, centre, aside, clear = nearest
        return centre - left * math.copysign(clear, aside if aside else 1.0)

    def _clear(self, point) -> bool:
        """Whether the walk can stand the trunk at `point` (x, y): inside the room, and clear of every piece of
        furniture and place as far as it keeps clear of them."""
        x, y = float(point[0]), float(point[1])
        if not (self.room_x[0] + WALL_CLEAR_M < x < self.room_x[1] - WALL_CLEAR_M and abs(y) < self.room_half_y - WALL_CLEAR_M):
            return False
        return all(math.hypot(x - centre[0], y - centre[1]) >= radius + CLEAR_M for _, centre, radius in _FIXTURES)

    def _near(self, trunk, beside: str | None = None) -> tuple[str, tuple[float, float], float] | None:
        for fixture in _FIXTURES:
            name, centre, radius = fixture
            if name not in (beside, self.leaving) and math.hypot(trunk[0] - centre[0], trunk[1] - centre[1]) < radius + CLEAR_M:
                return fixture
        return None

    def _walk(self, trunk, yaw, goal, stop_m: float, pace: float, skip=-1, beside: str | None = None
              ) -> tuple[float, float, float, float]:
        """Toward `goal`, stopping the trunk `stop_m` short of it, around anything in the way: (vx, wz,
        distance left, heading error)."""
        dx, dy = goal[0] - trunk[0], goal[1] - trunk[1]
        left = math.hypot(dx, dy) - stop_m
        near = self._near(trunk, beside)
        if skip != -1:
            if near is not None:
                _, centre, radius = near
                away = np.array(trunk[:2]) - np.array(centre)
                aim = np.array(centre) + away / max(float(np.linalg.norm(away)), 1e-9) * (radius + CLEAR_M + ARRIVE_M)
            else:
                aim = self._detour(trunk, goal, skip, beside)
            dx, dy = aim[0] - trunk[0], aim[1] - trunk[1]
        error = _wrap(math.atan2(dy, dx) - yaw)
        if left <= ARRIVE_M or abs(error) > (TURN_ONLY_RAD if near is None else NEAR_TURN_RAD):
            vx = 0.0
        else:
            vx = max(MIN_WALK_MS, min(pace, pace * left / SLOW_M) * math.cos(error) ** 2)
        return vx, self._turn(error), left, error

    def _asked(self, step: int, vx: float, wz: float, head: tuple[float, float, float], vy: float = 0.0,
               flag: float = 0.0) -> np.ndarray:
        """The event's command with the guide's twist, its neck pitch, head pitch and head yaw, and the
        ground pick's flag; the mouth's servo takes the guide's mouth command alongside. A duck asked to
        walk or turn that has not moved for STALL_S is asked a fifth harder."""
        moving = abs(vx) > 0.0 or abs(vy) > 0.0 or abs(wz) > 0.0
        if moving and self._stalled(step):
            vx, vy, wz = vx * 1.2, vy * 1.2, wz * 1.2
        if not moving:
            self.still = None
        if vx == 0.0 and vy == 0.0 and 0.0 < abs(wz) < TURNING:
            wz = math.copysign(TURN_SPOT, wz)
        command = self.base.copy()
        command[0:3] = (vx, vy, wz)
        command[3:6] = head
        command[FLAG_INDEX] = flag
        self.asked_head = np.array(head, dtype=float)
        self.room.data.ctrl[self.room.mouth_act] = self.mouth_cmd
        return command

    def _stalled(self, step: int) -> bool:
        trunk, yaw = self._pose()
        here = (step, float(trunk[0]), float(trunk[1]), yaw)
        if self.still is None or math.hypot(here[1] - self.still[1], here[2] - self.still[2]) > STALL_M \
                or abs(_wrap(yaw - self.still[3])) > STALL_RAD:
            self.still = here
            return False
        return (step - self.still[0]) * CTRL_DT >= STALL_S

    def _look(self, error: float) -> tuple[float, float, float]:
        if self.head_up:
            return (*HIGH_HEAD, 0.0)
        return (*self.rules.walk_head, float(np.clip(error, -LOOK_RAD, LOOK_RAD)))

    def _toward(self, goal, rate: float = HEAD_RATE) -> tuple[float, float, float]:
        return tuple(float(v) for v in self.asked_head + np.clip(np.asarray(goal, dtype=float) - self.asked_head, -rate, rate))

    def _aim(self, target: np.ndarray, down: float, gain: float = AIM_GAIN, step_max: float = AIM_STEP
             ) -> tuple[tuple[float, float, float], float]:
        """The neck pitch, head pitch and head yaw that bring the grip site toward `target` and the beak
        `down` (rad below level): a damped least-squares step on MuJoCo's Jacobians, from the head the guide
        last asked for, kept in AIM_BOX; and the grip site's error (m). Stepped from what it asked, not from
        where the joints are, so a head that sags short of its command is asked on until it gets there."""
        model, data, room = self.room.model, self.room.data, self.room
        jac = np.zeros((3, model.nv))
        mujoco.mj_jacSite(model, data, jac, None, room.grip)
        rows = [jac[:, self.head_dofs]]
        error = np.asarray(target, dtype=float) - data.site_xpos[room.grip]
        zh = data.xmat[room.head].reshape(3, 3)[:, 2]
        now = math.asin(max(-1.0, min(1.0, float(zh[2]))))
        jr = np.zeros((3, model.nv))
        mujoco.mj_jacBody(model, data, None, jr, room.head)
        rows.append((AIM_PITCH_M * np.cross(zh, (0.0, 0.0, 1.0)) @ jr[:, self.head_dofs] / max(math.cos(now), 0.2))[None, :])
        e = np.append(error, AIM_PITCH_M * (down - now))
        j = np.vstack(rows)
        step = gain * (j.T @ np.linalg.solve(j @ j.T + AIM_DAMP_M ** 2 * np.eye(len(e)), e))
        step *= min(1.0, step_max / max(float(np.max(np.abs(step))), 1e-12))
        want = self.asked_head + step
        return tuple(float(np.clip(w, lo, hi)) for w, (lo, hi) in zip(want, AIM_BOX)), float(np.linalg.norm(error))

    # --- each step ----------------------------------------------------------------------------------

    def command(self, step: int) -> np.ndarray:
        trunk, yaw = self._pose()
        if self.carrying is not None:
            return self._carry(step, trunk, yaw)
        if self.target is None or self.room.tidied_at[self.target] is not None or not self._takeable(self.target):
            self.target, self.phase, self.since = self._choose(), None, step
            self.staged = self.at_stage = self.lined = False
            self.nudge, self.nudges, self.picks = None, 0, 0
        if step < self.retreat:  # backing straight off a thing it failed to pick, before it walks round or away
            return self._asked(step, BACK_OFF_MS, 0.0, self._look(0.0))
        if self.target is None:
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if THINGS[self.target].grip == "push":
            return self._push(step, trunk, yaw)
        return self._take(step, trunk, yaw)

    def _line_up(self, step: int, trunk, yaw, k: int, heading: float) -> np.ndarray | None:
        """A nudge toward where the trunk takes thing k facing `heading`, or None when lined up (or out of
        nudges)."""
        if self.nudge is not None:
            name, until = self.nudge
            if step < until:
                (vx, vy, wz), _ = NUDGES[name]
                return self._asked(step, vx, wz, self._look(0.0), vy=vy)
            if step < until + round(NUDGE_REST_S / CTRL_DT):
                return self._asked(step, 0.0, 0.0, self._look(0.0))
            self.nudge = None
        tol_on, tol_left, tol_yaw = LINE_UP.get(THINGS[k].name, LINE_UP["ball"])
        inline = THINGS[k].name == "pen" and PEN_GRIP != "across"
        if inline:
            tol_on, tol_left, tol_yaw = PEN_INLINE_LINE_UP
        if tol_yaw is None:
            heading = yaw  # a thing taken any way round (a ball): the way the duck faces now
        # Where the trunk takes it: reckoned along the way the duck faces as it stands, for a ball and a pen
        # taken in line, since the mouth comes down along the duck's heading (for a pen in line, its heading
        # error then moves the pocket off the pen's axis 5 cm out, not 9 cm out at the trunk).
        spot = self._spot(k, yaw if (tol_yaw is None or inline) else heading)
        face = np.array([math.cos(yaw), math.sin(yaw)])
        left = np.array([-face[1], face[0]])
        off = spot - trunk[:2]
        e_on, e_left, e_yaw = float(off @ face), float(off @ left), _wrap(heading - yaw)
        name = None
        if tol_yaw is not None and abs(e_yaw) > tol_yaw:
            name = "turn_left" if e_yaw > 0 else "turn_right"
        elif e_on > tol_on:
            name = "on_far" if e_on > NUDGE_FAR_M + 0.03 else "on"
        elif e_on < -tol_on:
            name = "back_far" if e_on < -NUDGE_FAR_M else "back"
        elif abs(e_left) > tol_left:
            name = ("left" if e_left > 0 else "right") + ("_far" if abs(e_left) > NUDGE_FAR_M else "")
        if name is None or self.nudges >= NUDGES_MAX:
            return None
        self.nudges += 1
        self.nudge = (name, step + round(NUDGES[name][1] / CTRL_DT))
        (vx, vy, wz), _ = NUDGES[name]
        return self._asked(step, vx, wz, self._look(0.0), vy=vy)

    def _approach(self, step: int, trunk, yaw, k: int) -> np.ndarray | None:
        """Walk to STAGE_M behind where the trunk takes thing k, then on to it, facing the way the take wants;
        None once there, lined up. Going for the phone the head is held high (HIGH_HEAD), the beak clear of
        the footstool and what lies on it."""
        if THINGS[k].grip == "edge":
            self.head_up = True
        heading = self._facing(k, trunk)
        if LINE_UP.get(THINGS[k].name, LINE_UP["ball"])[2] is None:
            # a ball: the way from the trunk to it when the walk began, kept (reckoned afresh every step, the
            # stand beside the way moves as the duck walks, and the duck circles the ball)
            if self.walk_heading is None:
                self.walk_heading = heading
            heading = self.walk_heading
        if not self.lined:
            spot = self._spot(k, heading)
            face = np.array([math.cos(heading), math.sin(heading)])
            if not self.staged:
                stage = spot - face * STAGE_M
                if not self.at_stage:
                    # round the thing itself too: a duck walking past it, or turning beside it, kicks it
                    vx, wz, left, error = self._walk(trunk, yaw, stage, 0.0, self.cruise, skip=None)
                    if left > ARRIVE_M:
                        return self._asked(step, vx, wz, self._look(error))
                    self.at_stage = True
                error = _wrap(heading - yaw)
                if abs(error) >= FACE_RAD:
                    return self._asked(step, 0.0, self._turn_on_spot(error), self._look(0.0))
                self.staged = True
            short = float((spot - trunk[:2]) @ face)
            if short > WALK_ON_M:
                error = _wrap(math.atan2(spot[1] - trunk[1], spot[0] - trunk[0]) - yaw)
                return self._asked(step, MIN_WALK_MS, float(np.clip(self._turn(error), -0.6, 0.6)), self._look(0.0))
            self.lined = True
        return self._line_up(step, trunk, yaw, k, heading)

    def _take(self, step: int, trunk, yaw) -> np.ndarray:
        k, room = self.target, self.room
        if THINGS[k].on and not room.in_mouth[k] and room.position(k)[2] < FURNITURE_OF[THINGS[k].on].height - 0.02:
            self.lost[k] = True  # fallen off its furniture: out of the beak's reach standing
            self._give_up(step)
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if self.phase is None:
            self._go("walk", step)
            self.walk_heading = None
        held_for = (step - self.phase_at) * CTRL_DT
        if self.phase == "walk":
            if (step - self.since) * CTRL_DT > APPROACH_S:
                self._give_up(step)
                return self._asked(step, 0.0, 0.0, self._look(0.0))
            asked = self._approach(step, trunk, yaw, k)
            if asked is not None:
                return asked
            self._go("settle", step)
            held_for = 0.0
        if THINGS[k].grip == "edge":
            return self._bite(step, k, held_for)
        if self.phase == "settle":
            if held_for >= SETTLE_S:
                self._go("pick", step)
                self.picking = 0
            return self._asked(step, 0.0, 0.0, (0.0, 0.0, 0.0))
        if self.phase == "pick":
            phi = self.picking * CTRL_DT / self.pick.period_s
            if phi >= self.pick.end_phase:
                self._go("check", step)
                self.asked_head = np.zeros(3)
                self.lifting = False
                return self._asked(step, 0.0, 0.0, (0.0, 0.0, 0.0))
            self.picking += 1
            self.mouth_cmd = mouth.OPEN if phi < self.pick.close_phase else mouth.CLOSED
            asked = self._asked(step, 0.0, 0.0, (0.0, 0.0, 0.0), flag=1.0)
            asked[0:3] = (math.cos(2 * math.pi * phi), math.sin(2 * math.pi * phi), 0.0)
            asked[3:FLAG_INDEX] = 0.0
            return asked
        if self.phase == "check":
            # standing, mouth shut; a thing the pick took (in the mouth, or up off the floor) has the beak raised
            # toward CARRY_HEAD from then on (the walk's head at zero tips the beak 9 degrees down: what the
            # pick lifted slides off the jaw); an empty mouth keeps the head at zero
            rest = room.rest_z[k]
            if room.in_mouth[k] or (rest is not None and float(room.position(k)[2]) >= rest + HOLD_UP_M):
                self.lifting = True
            head = self._toward(np.array([*CARRY_HEAD, 0.0])) if self.lifting else (0.0, 0.0, 0.0)
            if held_for >= CHECK_S:
                if room.held == k:
                    self._go("raise", step)
                else:
                    self.picks += 1
                    self.mouth_cmd = mouth.CLOSED
                    if self.picks >= GRASP_TRIES:
                        self._give_up(step)
                    else:
                        # picked again: a ball nudged back into place from where it stands while it still lies
                        # about where the mouth comes down; else backed straight off it first (turning on the spot
                        # beside a ball, a foot kicks it away; nudging back to a dragged sock, a foot treads on it),
                        # then walked round to its stand again
                        self.phase, self.nudges = None, 0
                        again = THINGS[k].name in RETRY_IN_PLACE and self._near_pick(k, trunk, yaw)
                        self.lined = self.staged = self.at_stage = again
                        if not again:
                            self.retreat = step + round(BACK_OFF_S / CTRL_DT)
            return self._asked(step, 0.0, 0.0, head)
        # raise: the beak up to CARRY_HEAD, the thing held
        goal = np.array([*CARRY_HEAD, 0.0])
        head = self._toward(goal)
        if not room.in_mouth[k]:
            self.phase = None
            self.lined = self.staged = self.at_stage = False
        elif float(np.max(np.abs(goal - np.array(head)))) < 1e-6:
            self.carrying, self.target, self.phase, self.leaving = k, None, None, None
            self.reaching, self.nudge, self.nudges = False, None, 0
        return self._asked(step, 0.0, 0.0, head)

    def _bite(self, step: int, k: int, held_for: float) -> np.ndarray:
        """The phone off the footstool, the beak level (the class's account)."""
        room = self.room
        piece = FURNITURE_OF[THINGS[k].on]
        face = np.array([math.cos(piece.facing), math.sin(piece.facing), 0.0])
        end = self._edge_point(k)
        grip = end + face * BITE_IN_M + np.array([0.0, 0.0, PAD_CLEAR_M - GRIP_UNDER_M])
        if self.phase == "settle":
            self._go("aim", step)
            self.head_up = False
            held_for = 0.0
        above = grip - face * OUT_M + np.array([0.0, 0.0, ABOVE_M])
        if self.phase == "aim":
            # To ABOVE_M over where it goes in, OUT_M back from the bite, where turning the head to line the
            # beak up touches nothing; the mouth open from the first step, its lip swinging down in front of
            # the phone's end (shut, the jaw is level with the phone and knocks it off).
            self.mouth_cmd = mouth.OPEN
            head, error = self._aim(above, 0.0)
            if (error < AIM_OK_M and held_for > OPEN_S) or held_for > 3.0:
                self._go("level", step)
            return self._asked(step, 0.0, 0.0, head)
        if self.phase == "level":
            head, error = self._aim(grip - face * OUT_M, 0.0, IN_GAIN, IN_STEP)
            if (error < AIM_OK_M and held_for > 0.3) or held_for > 4.0:
                self._go("in", step)
            return self._asked(step, 0.0, 0.0, head)
        if self.phase == "in":
            head, error = self._aim(grip, 0.0, IN_GAIN, IN_STEP)
            if (error < 0.003 and held_for > 0.5) or held_for > 4.0:
                self._go("shut", step)
            return self._asked(step, 0.0, 0.0, head)
        if self.phase == "shut":
            self.mouth_cmd = mouth.CLOSED
            head, _ = self._aim(grip, 0.0, IN_GAIN, IN_STEP)
            if held_for >= SHUT_S:
                self.lift_from = room.data.site_xpos[room.grip].copy()
                self._go("pull", step)
            return self._asked(step, 0.0, 0.0, head)
        if self.phase == "pull":
            # Drawn PULL_M toward the duck first, sliding on the footstool: velstand steps back as the head
            # reaches out, and the bite ends at the edge of what a level beak reaches; drawn in, it can lift.
            head, _ = self._aim(self.lift_from - face * PULL_M, 0.0, LIFT_GAIN, LIFT_STEP)
            if held_for > PULL_S:
                self._go("lift", step)
            return self._asked(step, 0.0, 0.0, head)
        if self.phase == "lift":
            # lifted with the beak tipped up LIFT_UP: the phone, held by its end, tips up off the footstool
            head, _ = self._aim(self.lift_from - face * PULL_M + np.array([0.0, 0.0, LIFT_M]), -LIFT_UP, LIFT_GAIN, LIFT_STEP)
            if held_for > LIFT_S:
                self._go("back", step)
            return self._asked(step, 0.0, 0.0, head)
        # back: off the footstool, the phone in the mouth or not
        if held_for < BACK_S:
            return self._asked(step, BACK_OFF_MS, 0.0, tuple(self.asked_head))
        if room.in_mouth[k]:
            self.carrying, self.target, self.phase, self.leaving = k, None, None, piece.name
            self.side_since = step
        else:
            self.picks += 1
            if self.picks >= GRASP_TRIES or not THINGS[k].on or room.position(k)[2] < piece.height - 0.02:
                self.lost[k] = room.position(k)[2] < piece.height - 0.02
                self._give_up(step)
            else:
                self.phase, self.lined, self.staged, self.at_stage, self.nudges = None, False, False, False, 0
        return self._asked(step, 0.0, 0.0, tuple(self.asked_head))

    def _carry(self, step: int, trunk, yaw) -> np.ndarray:
        """Take what the mouth holds to its place and let go over it: the phone sidestepping to its basket,
        a thing off the floor walked there, the beak raised."""
        k, room = self.carrying, self.room
        place = PLACE_OF[THINGS[k].place]
        if self.letting_go is not None:
            since = (step - self.letting_go) * CTRL_DT
            if since < LET_GO_S:
                self.mouth_cmd = mouth.OPEN
                if THINGS[k].grip == "edge":
                    return self._asked(step, 0.0, 0.0, tuple(self.asked_head))
                # a thing off the floor: the beak tipped down as the mouth opens, so it rolls out
                return self._asked(step, 0.0, 0.0, self._toward(np.array([self.asked_head[0], DROP_HEAD_PITCH, 0.0])))
            self.mouth_cmd = mouth.CLOSED
            if since < LET_GO_S + BACK_OFF_S:
                return self._asked(step, BACK_OFF_MS, 0.0, self._look(0.0))
            self.carrying, self.letting_go, self.leaving = None, None, place.name
            self.reaching, self.nudge, self.nudges, self.carry_staged = False, None, 0, False
            self.phone_tip = None
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if not room.in_mouth[k]:  # dropped: it is loose again, another thing to take
            self.carrying, self.leaving, self.mouth_cmd = None, None, mouth.CLOSED
            self.reaching, self.nudge, self.nudges, self.carry_staged = False, None, 0, False
            self.phone_tip = None
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        held = room.position(k)
        if place.inside(held[0], held[1], LET_GO_INSET_M):
            self.letting_go = step
            return self._asked(step, 0.0, 0.0, tuple(self.asked_head))
        if THINGS[k].grip == "edge":
            # Sidestepping, facing the way it took the phone: its heading held, and the phone kept on the
            # basket's line across the duck.
            heading = FURNITURE_OF[THINGS[k].on].facing
            face = np.array([math.cos(heading), math.sin(heading)])
            left = np.array([-face[1], face[0]])
            off = np.array(place.centre) - held[:2]
            aside, ahead = float(off @ left), float(off @ face)
            if (step - self.side_since) * CTRL_DT > SIDE_S:
                self.letting_go = step
            wz = float(np.clip(SIDE_TURN_GAIN * _wrap(heading - yaw), -SIDE_TURN, SIDE_TURN))
            vx = float(np.clip(SIDE_ON_GAIN * ahead, -SIDE_ON, SIDE_ON))
            if self.phone_tip is None:
                self.phone_tip = np.array(self.asked_head) + np.array([0.0, -PHONE_CARRY_TIP, 0.0])
            head = self._toward(self.phone_tip)
            return self._asked(step, vx, wz, head, vy=math.copysign(SIDE_MS, aside))
        if self.nudge is not None:  # a reaching nudge under way, then standing still
            name, until = self.nudge
            if step < until:
                (vx, vy, wz), _ = NUDGES[name]
                return self._asked(step, vx, wz, tuple(self.asked_head), vy=vy)
            if step < until + round(NUDGE_REST_S / CTRL_DT):
                return self._asked(step, 0.0, 0.0, tuple(self.asked_head))
            self.nudge = None
        facing = CARRY_FACING.get(place.name)
        if facing is not None and not self.reaching:
            # square to the bin: to its stand, turned there to face it, then straight on to its wall; the duck
            # aside from the bin's middle by as much as the thing's middle is from its own, so that the thing goes
            # in over the middle (a pen held by its cap's joint has its middle 3 cm aside from the beak's)
            face = np.array([math.cos(facing), math.sin(facing)])
            aside = float((held[:2] - np.asarray(trunk[:2])) @ np.array([-math.sin(yaw), math.cos(yaw)]))
            wall = np.array(place.centre) - face * (place.half[0] + PLACE_STOP_M) - np.array([-face[1], face[0]]) * aside
            if not self.carry_staged:
                stand = wall - face * CARRY_STAGE_M
                vx, wz, left, _ = self._walk(trunk, yaw, stand, 0.0, self.cruise, skip=None)
                if left > ARRIVE_M:
                    return self._asked(step, vx, wz, (*CARRY_HEAD, 0.0))
                error = _wrap(facing - yaw)
                if abs(error) >= FACE_RAD:
                    return self._asked(step, 0.0, self._turn_on_spot(error), (*CARRY_HEAD, 0.0))
                self.carry_staged = True
            if _to_outline(trunk, place) > PLACE_STOP_M:
                error = _wrap(math.atan2(wall[1] - trunk[1], wall[0] - trunk[0]) - yaw)
                return self._asked(step, MIN_WALK_MS, float(np.clip(self._turn(error), -0.6, 0.6)), (*CARRY_HEAD, 0.0))
        elif _to_outline(trunk, place) > PLACE_STOP_M and not self.reaching:
            vx, wz, _, _ = self._walk(trunk, yaw, place.centre, 0.0, self.cruise, skip=None, beside=place.name)
            return self._asked(step, vx, wz, (*CARRY_HEAD, 0.0))
        # at the wall: facing the place, the head reaches the thing out over the opening
        self.reaching = True
        error = _wrap((facing if facing is not None else math.atan2(place.centre[1] - trunk[1],
                                                                     place.centre[0] - trunk[0])) - yaw)
        if abs(error) > FACE_RAD:
            return self._asked(step, 0.0, self._turn_on_spot(error), tuple(self.asked_head))
        goal = np.array([*REACH_HEAD, 0.0])
        head = self._toward(goal)
        if float(np.max(np.abs(goal - np.array(head)))) < 1e-6:
            if self.nudges < REACH_NUDGES:
                self.nudges += 1
                self.nudge = ("on", step + round(NUDGES["on"][1] / CTRL_DT))
                (vx, vy, wz), _ = NUDGES["on"]
                return self._asked(step, vx, wz, head, vy=vy)
            self.letting_go = step  # as far as it reaches: let go
        return self._asked(step, 0.0, 0.0, head)

    def _push(self, step: int, trunk, yaw) -> np.ndarray:
        """Line up behind the sneaker (from PUSH_STAGE_M further back), then walk it straight in under the shoe
        bench where it is (-y, aimed no nearer a side panel than PUSH_REACH_M), the sneaker kept on the duck's
        line, until its middle is PUSH_IN_M inside the bench's opening; then back straight off it. Never
        lined up again from under the bench: out first. A sneaker that slid by a side panel is let be."""
        if (step - self.since) * CTRL_DT > PUSH_S:
            self._give_up(step)
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if step < self.push_back:  # backing straight off, squared to the bench
            back = _wrap(-math.pi / 2 - yaw)
            return self._asked(step, BACK_OFF_MS, float(np.clip(self.rules.gain * back, -PUSH_TURN, PUSH_TURN)),
                               self._look(0.0))
        k = self.target
        shoe = self.room.position(k)
        bench = PLACE_OF[THINGS[k].place]
        front = bench.centre[1] + bench.half[1]
        inner = bench.half[0] - bench.wall
        if abs(shoe[0] - bench.centre[0]) > inner - PUSH_PANEL_M and shoe[1] > front - 0.05:
            # by a side panel's front edge: the duck does not follow it there; it backs straight off it
            # first, not to tread on it turning away
            if not self.lost[k]:
                self.lost[k] = True
                self.push_back = step + round(PUSH_BACK_S / CTRL_DT)
                return self._asked(step, BACK_OFF_MS, 0.0, self._look(0.0))
            self._give_up(step)
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if bench.inside(shoe[0], shoe[1], PUSH_IN_M):  # under the seat: let it lie, back off
            self.push_back = step + round(PUSH_BACK_S / CTRL_DT)
            self.lined = self.staged = self.at_stage = False
            return self._asked(step, BACK_OFF_MS, 0.0, self._look(0.0))
        if not self.lined and trunk[1] < front - 0.02:  # under the bench, not pushing: out first
            self.push_back = step + round(PUSH_UNDER_S / CTRL_DT)
            return self._asked(step, BACK_OFF_MS, 0.0, self._look(0.0))
        reach = inner - PUSH_REACH_M
        goal = np.array([float(np.clip(shoe[0], bench.centre[0] - reach, bench.centre[0] + reach)), bench.centre[1]])
        towards = goal - shoe[:2]
        towards /= max(float(np.linalg.norm(towards)), 1e-9)
        heading = math.atan2(towards[1], towards[0])
        across = _yaw(self.room.data.xquat[self.room.bodies[k]]) - heading
        half = THINGS[k].shapes[0].size
        extent = abs(half[0] * math.cos(across)) + abs(half[1] * math.sin(across))
        if self.lined:
            ahead = shoe[:2] - trunk[:2]
            forward = np.array([math.cos(yaw), math.sin(yaw)])
            side = float(forward[0] * ahead[1] - forward[1] * ahead[0])  # the sneaker's offset to the left
            reach_ahead = float(forward @ ahead)
            if abs(side) > PUSH_OFF_M or reach_ahead > extent + PUSH_GAP_M + PUSH_LOST_M or reach_ahead < 0.0:
                self.lined = self.staged = self.at_stage = False
            else:
                # held on the push's heading, turned a little toward a sneaker that slid aside
                error = _wrap(heading - yaw) + PUSH_SIDE_GAIN * side
                return self._asked(step, MIN_WALK_MS, float(np.clip(self.rules.gain * error, -PUSH_TURN, PUSH_TURN)),
                                   self._look(0.0))
        behind = shoe[:2] - towards * (extent + PUSH_GAP_M)
        stage = behind - towards * PUSH_STAGE_M
        if not self.staged:
            if not self.at_stage:
                vx, wz, left, error = self._walk(trunk, yaw, stage, 0.0, self.cruise, skip=k, beside=bench.name)
                if left > ARRIVE_M:
                    return self._asked(step, vx, wz, self._look(error))
                self.at_stage = True
            error = _wrap(heading - yaw)
            if abs(error) >= FACE_RAD:
                return self._asked(step, 0.0, self._turn_on_spot(error), self._look(0.0))
            self.staged = True
        vx, wz, left, error = self._walk(trunk, yaw, behind, 0.0, MIN_WALK_MS, skip=None, beside=bench.name)
        if left <= ARRIVE_M or float(np.linalg.norm(shoe[:2] - trunk[:2])) <= extent + PUSH_GAP_M:
            self.lined = True
            return self._asked(step, 0.0, 0.0, self._look(0.0))
        if abs(_wrap(heading - yaw)) > TURN_ONLY_RAD:
            self.staged = self.at_stage = False
        return self._asked(step, max(vx, MIN_WALK_MS) if vx > 0 else 0.0, wz, self._look(error))


@dataclass(frozen=True)
class TidyOutcome:
    seed: int
    status: str  # "finish" (every thing put away), "fall", "timeout"
    time_s: float | None  # a finish's: when the last thing was put away
    tidied: int  # the things it ended with put away
    # Per thing, in THINGS order: the frame of `trace` it was put away on, None for one it did not end
    # with put away.
    tidied_at: tuple[int | None, ...]
    points: int  # what those things score (`seed_points`)
    points_at_s: float  # when the last of them was put away: the time limit for a seed that scored none
    # Every stretch of frames a thing lay put away, (thing, from, to), `to` None at the end (`_Room`).
    away: tuple[tuple[int, int, int | None], ...]
    trace: np.ndarray  # (frames, TRACE_WIDTH)
    settle: np.ndarray  # (settle + 1, TRACE_WIDTH)
    things: np.ndarray  # (frames, THINGS, POSE_WIDTH)
    things_settle: np.ndarray  # (settle + 1, THINGS, POSE_WIDTH)
    mouth: np.ndarray  # (frames,): the mouth's opening, rad
    mouth_settle: np.ndarray  # (settle + 1,)


def run_tidy(manifest: Manifest, policy, seed: int, model=None, command=None) -> TidyOutcome:
    """One seed of a room: its mess laid out, the duck settled standing on its line, then guided
    until every thing is put away, the duck falls, or the time limit."""
    model = model if model is not None else compile_room(manifest)
    command = np.asarray(manifest.command if command is None else command, dtype=np.float64)
    lay_out(model, manifest, seed)
    stand = command.copy()
    stand[0:3] = 0.0
    settle_steps = round(manifest.start.settle_s / CTRL_DT)
    things_settle = np.empty((settle_steps + 1, N_THINGS, POSE_WIDTH), dtype=np.float32)
    mouth_settle = np.empty((settle_steps + 1,), dtype=np.float32)
    rooms: list[_Room] = []

    def observe(data, frame: int) -> None:
        """The things' poses and the mouth beside each settle frame of the duck's."""
        if not rooms:
            rooms.append(_Room(model, data, manifest))
        rooms[0].record(things_settle[frame])
        mouth_settle[frame] = rooms[0].mouth_angle()

    sim, settle, _ = _start(manifest, model, [policy], [0.0], seed, [stand], observe=observe)
    data, adr = sim.data, sim.ducks[0].adr
    room = rooms[0]
    guide = _Guide(manifest, room, adr, command)

    max_steps = round(manifest.time_limit_s / CTRL_DT)
    fall_steps = round(manifest.termination.fall_hold_s / CTRL_DT)
    frames = np.empty((1, max_steps, TRACE_WIDTH), dtype=np.float32)
    things = np.empty((max_steps, N_THINGS, POSE_WIDTH), dtype=np.float32)
    opening = np.empty((max_steps,), dtype=np.float32)
    status, time_s, written, tipped_for = "timeout", None, 0, 0
    for step in range(max_steps):
        asked = guide.command(step)
        room.roll()
        sim.step([asked])
        if _reset_by_mujoco(data) or not np.all(np.isfinite(data.qpos)):
            status = "fall"  # a solver explosion is a fall, and its frame is not a result
            break
        sim.record(frames[:, written])
        rotation = data.xmat[adr.trunk].reshape(3, 3)
        tipped = float((rotation.T @ _WORLD_DOWN)[2]) > manifest.termination.fall_gravity_z
        room.update(written)
        room.record(things[written])
        opening[written] = room.mouth_angle()
        written += 1
        tipped_for = tipped_for + 1 if tipped else 0
        if tipped_for >= fall_steps:
            status = "fall"
            break
        if room.left == 0:
            status, time_s = "finish", written * CTRL_DT
            break
    points, points_at_s = seed_points(manifest, room.tidied_at)
    return TidyOutcome(
        seed=seed,
        status=status,
        time_s=time_s,
        tidied=N_THINGS - room.left,
        tidied_at=tuple(room.tidied_at),
        points=points,
        points_at_s=points_at_s,
        away=tuple(tuple(span) for span in room.away),
        trace=frames[0, :written].copy(),
        settle=settle[0],
        things=things[:written].copy(),
        things_settle=things_settle,
        mouth=opening[:written].copy(),
        mouth_settle=mouth_settle,
    )


def seed_points(manifest: Manifest, tidied_at) -> tuple[int, float]:
    """A seed's points and when it scored them, from `tidied_at` (the frame each thing, in THINGS order,
    was put away on, None for one the seed did not end with put away): the manifest's points of every
    thing it ended with put away, and the time the last of those was put away, the time limit for a
    seed that scored none."""
    worth = dict(manifest.tidy.points)
    scored = [(THINGS[k].name, at) for k, at in enumerate(tidied_at) if at is not None]
    if not scored:
        return 0, manifest.time_limit_s
    return sum(worth[name] for name, _ in scored), (max(at for _, at in scored) + 1) * CTRL_DT


def served(manifest: Manifest) -> dict:
    """The event summary's `room`: what the page draws, the physics' own numbers. Each place's boxes,
    each piece of furniture's geoms and each thing's shapes, in the room's frame
    and a thing's own; the sneaker's lane, painted on the floor; the model each is drawn as; and the
    points each thing scores, the manifest's."""

    def box(pos, half, quat=(1.0, 0.0, 0.0, 0.0)) -> dict:
        return {"pos": [round(v, 5) for v in pos], "half": [round(v, 5) for v in half], "quat": list(quat)}

    def shapes(group) -> list[dict]:
        return [{"kind": s.kind, "size": list(s.size), "pos": list(s.pos), "quat": shape_quat(s), "rgba": list(s.rgba)}
                for s in group]

    places = []
    for place in PLACES:
        boxes = [{"name": part, **box(pos, half)} for part, pos, half in place_boxes(place)]
        places.append({"name": place.name, "title": place.title, "kind": place.kind, "model": place.model,
                       "centre": list(place.centre), "half": list(place.half), "height": place.height,
                       "wall": place.wall, "rgba": list(place.rgba), "boxes": boxes})
    furniture = [{"name": piece.name, "title": piece.title, "kind": piece.kind, "rgba": list(piece.rgba),
                  "centre": list(piece.centre), "height": round(piece.height, 5), "facing": round(piece.facing, 5),
                  "half": list(piece.half),
                  "geoms": [{"name": part, "kind": kind, "pos": [round(v, 5) for v in pos], "size": list(size),
                             "quat": list(quat)} for part, kind, pos, size, quat in furniture_geoms(piece)]}
                 for piece in FURNITURE_LIST]
    marks = [{"name": part, **box(pos, half, quat), "rgba": list(GREEN)} for part, pos, half, quat in lane_marks()]
    worth = dict(manifest.tidy.points)
    return {
        "places": places,
        "furniture": furniture,
        "marks": marks,
        "things": [
            {"name": thing.name, "title": thing.title, "place": thing.place, "model": thing.model,
             "mass_kg": round(thing.mass, 4), "grip": thing.grip, "points": worth[thing.name],
             "shapes": shapes(thing.shapes)}
            for thing in THINGS
        ],
        "mouth": {"closed": mouth.CLOSED, "open": mouth.OPEN, "hinge": list(mouth.HINGE)},
    }
