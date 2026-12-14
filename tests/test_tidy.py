"""Tidy Up (arena/tidy.py): the room, its mess, the real mouth, the places, the reference duck (arena/selector.py),
the guide and the score."""

import dataclasses
import math

import mujoco
import numpy as np
import pytest
from fastapi.testclient import TestClient

from arena import mouth
from arena.assets import ASSET_ROOT
from arena.constants import CTRL_DT, TRACE_WIDTH
from arena.evaluate import SeedResult, evaluate, mean_tidy_points, trace_file
from arena.index import leaderboard
from arena.manifest import EVENTS_DIR, ROOM_THINGS, ManifestError, Sweep, load_event, load_manifest
from arena.policy import load_policy
from arena.runner import _Addresses, _start
from arena.selector import FLAG, FLAG_ON, build
from arena.tidy import (
    BIN_FLOOR_M,
    CARRY_HEAD,
    FLAG_INDEX,
    FURNITURE_LIST,
    FURNITURE_OF,
    GROUND_PICK,
    HEAD_RATE,
    N_THINGS,
    OVERHANG_M,
    PHONE_HALF,
    PLACE_OF,
    POSE_WIDTH,
    REST_S,
    REST_SPEED,
    SOCK_FOLD_M,
    THINGS,
    _Guide,
    _Room,
    _to_outline,
    compile_room,
    lay_out,
    mess,
    run_tidy,
    seed_points,
)
from arena.trace import decode_mouth, decode_things, encode
from arena.web.app import create_app
from arena.web.config import ArenaConfig
from tests.test_store import make_record

TIDY = load_event("tidy-up")
INDEX = {thing.name: k for k, thing in enumerate(THINGS)}
POLICIES = ASSET_ROOT / "policies"
DUCK = POLICIES / "tidy-duck.onnx"  # velstand + tidy_floor_pick (Pollen's ground pick fine-tuned), in one ONNX
# Pollen's pads' faces, sampled off their meshes' surfaces (soft_mouth_top.stl, jaw_soft.stl and jaw.stl at
# microduck_rl@5cb94acc, 40 points a square millimetre) and read column by column, in the Arena head's frame
# with the mouth at 0 (arena/mouth.py): which face, of which parts, at (y, z) in mm, and its level x in mm.
FACES = (
    ("under", mouth.TOP_PARTS, (0.0, -70.0), -7.1), ("under", mouth.TOP_PARTS, (30.0, -60.0), -7.1),
    ("under", mouth.TOP_PARTS, (38.0, -46.0), -6.9), ("under", mouth.TOP_PARTS, (0.0, -75.5), -9.2),
    ("under", mouth.TOP_PARTS, (-43.0, -65.0), -9.1),
    ("top", mouth.PAD_PARTS, (0.0, -70.0), -7.4), ("top", mouth.PAD_PARTS, (30.0, -60.0), -7.4),
    ("top", mouth.PAD_PARTS, (-40.0, -65.0), -7.4), ("top", mouth.PAD_PARTS, (35.0, -47.0), -7.2),
    ("top", mouth.PAD_PARTS, (0.0, -75.0), -9.5), ("top", mouth.PAD_PARTS, (43.0, -60.0), -9.3),
    ("bottom", mouth.PAD_PARTS, (0.0, -65.0), -15.5),
    ("top", mouth.JAW_LIP, (0.0, -76.5), -8.1), ("top", mouth.JAW_LIP, (-44.0, -76.5), -8.1),
)
FACE_TOLERANCE_MM = 0.3


class Still:
    """A policy that holds the default pose: the duck stands where it was put, more or less."""

    def act(self, obs):
        return np.zeros(14, dtype=np.float32)


@pytest.fixture(scope="module")
def model():
    return compile_room(TIDY)


def _room(model, seed=1):
    """A room on `model` at its keyframe, seed `seed`'s mess laid out, and its judge."""
    lay_out(model, TIDY, seed)
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key(TIDY.start.keyframe).id)
    mujoco.mj_forward(model, data)
    return data, _Room(model, data, TIDY)


def _put(model, data, name, pos, quat=(1.0, 0.0, 0.0, 0.0)):
    """Thing `name` set at `pos`, still."""
    joint = model.joint(f"thing/{name}")
    adr, dof = int(joint.qposadr[0]), int(joint.dofadr[0])
    data.qpos[adr:adr + 7] = [*pos, *quat]
    data.qvel[dof:dof + 6] = 0.0
    mujoco.mj_forward(model, data)


def _standing(model, command, policy=None, seed=1):
    """The duck settled standing on its line, asked `command`, and its room."""
    rooms = []
    sim, _, _ = _start(TIDY, model, [policy or Still()], [0.0], seed, [command],
                       observe=lambda data, frame: rooms or rooms.append(_Room(model, data, TIDY)))
    return sim, rooms[0]


def _manifest_with(tmp_path, old, new):
    text = (EVENTS_DIR / "tidy-up.toml").read_text()
    assert old in text
    path = tmp_path / "tidy-up.toml"
    path.write_text(text.replace(old, new))
    return path


def test_the_event_is_a_room_with_its_rules(model):
    assert TIDY.course.kind == "room"
    assert TIDY.metric == "mean_tidy_points"
    # The manifest's copy of the room's things is the physics' own, in its order, and each scores.
    assert tuple(t.name for t in THINGS) == ROOM_THINGS == tuple(name for name, _ in TIDY.tidy.points)
    # Everything but the phone lies on the floor; the phone sticks out over the footstool; the sneaker is
    # pushed; everything the mouth takes fits the jaw's opening across where it is bitten.
    assert [t.name for t in THINGS if t.grip == "floor"] == ["ball", "sock", "pen"]
    assert all(t.region and not t.on for t in THINGS if t.grip in ("floor", "push"))
    assert [(t.name, t.on) for t in THINGS if t.grip == "edge"] == [("phone", "stool")]
    assert [t.name for t in THINGS if t.grip == "push"] == ["sneaker"]
    across = {"ball": 2 * THINGS[INDEX["ball"]].shapes[0].size[0], "sock": SOCK_FOLD_M,
              "pen": 2 * THINGS[INDEX["pen"]].shapes[2].size[0], "phone": 2 * PHONE_HALF[2]}
    assert all(width < _mouth_open(model) for width in across.values())


def _mouth_boxes(model, opening: float = 0.0) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Every part of the mouth's, its lowest and highest corner in the head's frame (mm), the mouth at `opening`."""
    data = mujoco.MjData(model)
    data.qpos[model.joint(mouth.MOUTH_JOINT).qposadr[0]] = opening
    mujoco.mj_kinematics(model, data)
    head = model.body(mouth.HEAD).id
    rot, origin = data.xmat[head].reshape(3, 3), data.xpos[head]
    boxes = {}
    for name in mouth.TOP_PARTS + mouth.PAD_PARTS + mouth.JAW_LIP:
        g = model.geom(name).id
        centre = rot.T @ (data.geom_xpos[g] - origin)
        half = np.abs(rot.T @ data.geom_xmat[g].reshape(3, 3)) @ model.geom_size[g]
        boxes[name] = (1000 * (centre - half), 1000 * (centre + half))
    return boxes


def _mouth_open(model) -> float:
    """How far apart the pads' faces are at the front of the jaw's pad, the mouth wide open (m)."""
    data = mujoco.MjData(model)
    data.qpos[model.joint(mouth.MOUTH_JOINT).qposadr[0]] = mouth.OPEN
    mujoco.mj_kinematics(model, data)
    head = model.body(mouth.HEAD).id
    rot, origin = data.xmat[head].reshape(3, 3), data.xpos[head]
    pad, face = model.geom(mouth.PAD_JAW).id, model.geom(mouth.PAD_TOP).id
    axes, size = data.geom_xmat[pad].reshape(3, 3), model.geom_size[pad]
    corners = [rot.T @ (data.geom_xpos[pad] + axes @ (size * (1.0, 0.0, sign)) - origin) for sign in (-1.0, 1.0)]
    front = min(corners, key=lambda corner: corner[2])  # -z is ahead along the beak
    under = rot.T @ (data.geom_xpos[face] - data.geom_xmat[face].reshape(3, 3)[:, 0] * model.geom_size[face][0] - origin)
    return float(under[0] - front[0])


# What the servo squeezes a bitten phone with: its gain, 0.55 N m/rad, times how far short of shut (-5 degrees)
# the jaw stops on the phone's 7.4 mm (about 0.24 rad), over the grip site's 5 cm from the hinge.
PHONE_SQUEEZE_N = 2.6


def _slid(model, share: float, cone: str, impratio: float = 1.0, secs: float = 5.0) -> float:
    """How far (mm) a phone's end squeezed between two of the mouth's rubber pads (`arena.mouth`), with the room's
    solver and the friction cone `cone`, slides in `secs` pulled sideways at `share` of the load their friction
    holds (Coulomb's: both faces, 2 mu N). The lower pad is fixed; the upper one only moves to squeeze, and is
    heavy, so that its contact's softness takes the squeeze with a tenth of a millimetre."""
    opt = model.opt
    pad = (f'friction="{" ".join(map(str, mouth.PAD_FRICTION))}" condim="{mouth.PAD_CONDIM}" '
           f'priority="{mouth.PAD_PRIORITY}"')
    half = (0.01, 0.01, PHONE_HALF[2])
    squeezed = mujoco.MjModel.from_xml_string(f"""<mujoco>
      <option timestep="{opt.timestep}" gravity="0 0 0" cone="{cone}" impratio="{impratio}"
        iterations="{opt.iterations}" ls_iterations="{opt.ls_iterations}" integrator="implicitfast"/>
      <worldbody>
        <geom type="box" size="0.02 0.02 0.004" {pad}/>
        <body name="phone" pos="0 0 {0.004 + half[2]}"><freejoint/>
          <geom type="box" size="{half[0]} {half[1]} {half[2]}" mass="0.0625" friction="0.5 0.005 0.0001"/></body>
        <body name="pad" pos="0 0 {0.004 + 2 * half[2] + 0.0006}"><joint type="slide" axis="0 0 1"/>
          <geom type="box" size="0.02 0.02 0.0006" mass="1" {pad}/></body>
      </worldbody></mujoco>""")
    data = mujoco.MjData(squeezed)
    phone, upper = squeezed.body("phone").id, squeezed.body("pad").id
    data.xfrc_applied[upper, 2] = -PHONE_SQUEEZE_N
    for _ in range(round(0.5 / opt.timestep)):
        mujoco.mj_step(squeezed, data)
    start = float(data.xpos[phone, 0])
    data.xfrc_applied[phone, 0] = share * 2 * mouth.PAD_FRICTION[0] * PHONE_SQUEEZE_N
    for _ in range(round(secs / opt.timestep)):
        mujoco.mj_step(squeezed, data)
    return 1000 * (float(data.xpos[phone, 0]) - start)


def test_the_rooms_soft_friction_lets_a_squeezed_phone_creep_as_the_spec_measures(model):
    """Informative: what the room's friction does to a thing held in the mouth. The room keeps MuJoCo's pyramidal
    cone, the one velstand and Pollen's ground pick were trained on: its soft contacts let a phone squeezed at the
    servo's force slide out under half the load its friction holds. An elliptic cone, its friction 10 times
    stiffer than the normal force (mjlab's grip), holds it to millimetres, and lets it go past Coulomb's limit; the
    room does not take it, since under it velstand's measured steps no longer line the duck up (the spec)."""
    assert model.opt.cone == mujoco.mjtCone.mjCONE_PYRAMIDAL and model.opt.impratio == 1.0
    assert _slid(model, 0.5, "pyramidal") > 100.0
    assert 0.5 < _slid(model, 0.5, "elliptic", 10.0) < 5.0
    assert _slid(model, 1.2, "elliptic", 10.0) > 100.0


def test_the_pads_are_fitted_to_the_surfaces_of_pollens_meshes(model):
    """Each box of the mouth lies on the face it stands for, as sampled off Pollen's meshes, to 0.3 mm: the two
    pads' faces flat across the mouth and 0.3 mm apart shut, the lips and edges where they are."""
    boxes = _mouth_boxes(model)
    for face, parts, (y, z), level in FACES:
        over = [boxes[name] for name in parts if boxes[name][0][1] < y < boxes[name][1][1]
                and boxes[name][0][2] < z < boxes[name][1][2]]
        assert over, (face, y, z)
        found = max(hi[0] for _, hi in over) if face == "top" else min(lo[0] for lo, _ in over)
        assert found == pytest.approx(level, abs=FACE_TOLERANCE_MM), (face, parts[0], y, z)
    # Shut at 0, the jaw's pad's top lies 0.3 mm under the upper pad's face: no pocket between them.
    assert boxes[mouth.PAD_TOP][0][0] - boxes[mouth.PAD_JAW][1][0] == pytest.approx(0.3, abs=0.05)
    # Open, 27 mm apart at the front of the jaw's pad.
    assert _mouth_open(model) == pytest.approx(0.027, abs=0.001)


# The manifest's points line as it stands, whatever its values.
POINTS = next(line for line in (EVENTS_DIR / "tidy-up.toml").read_text().splitlines() if line.startswith("points"))


@pytest.mark.parametrize("old,new,complaint", [
    ("[tidy]\n", "[tidy_rules]\n", "unknown keys|kind 'room' goes with"),
    ('metric       = "mean_tidy_points"', 'metric       = "mean_finish_time"', "kind 'room' goes with"),
    (POINTS, "", "missing 'points'"),
    (POINTS, "points = [10, 20, 30, 40, 50]", "points must be a table of the room's things"),
    (POINTS, "points = { ball = 10, sock = 20, phone = 30, pen = 40 }", r"missing \['sneaker'\], unknown \[\]"),
    (POINTS, "points = { ball = 10, sock = 20, phone = 30, pen = 40, sneaker = 50, pencil = 5 }",
     r"missing \[\], unknown \['pencil'\]"),
    (POINTS, "points = { ball = 0, sock = 20, phone = 30, pen = 40, sneaker = 50 }", "ball must be a whole number above 0"),
    (POINTS, "points = { ball = 10, sock = -20, phone = 30, pen = 40, sneaker = 50 }", "sock must be a whole number"),
    (POINTS, "points = { ball = 10, sock = 20, phone = 30.5, pen = 40, sneaker = 50 }", "phone must be a whole number"),
    (POINTS, "points = { ball = 10, sock = 20, phone = 30, pen = true, sneaker = 50 }", "pen must be a whole number"),
    ("walk_head    = [0.0, -0.3]", "walk_head    = [0.0]", "walk_head must be two numbers"),
    ("spacing_m    = 0.22", "spacing_m    = 0.0", "spacing_m must be a positive number"),
    ("back_m        = 0.3", "back_m        = 3.0", "back_m must be shorter"),
    ('category     = "race"', 'category     = "showcase"', "its category is 'race'"),
])
def test_a_malformed_room_is_refused(tmp_path, old, new, complaint):
    with pytest.raises(ManifestError, match=complaint):
        load_manifest(_manifest_with(tmp_path, old, new))


def test_a_lane_takes_no_tidy_section(tmp_path):
    text = (EVENTS_DIR / "sprint-2m.toml").read_text() + "\n[tidy]\nspacing_m = 0.22\n"
    path = tmp_path / "sprint-2m.toml"
    path.write_text(text)
    with pytest.raises(ManifestError, match="kind 'room' goes with"):
        load_manifest(path)


def test_every_seed_lays_its_own_mess_out_the_same_for_every_entrant():
    first, again, other = mess(TIDY, 1), mess(TIDY, 1), mess(TIDY, 2)
    assert first.shape == (N_THINGS, POSE_WIDTH) and np.array_equal(first, again)
    assert not np.allclose(first[:, :2], other[:, :2])
    for seed in TIDY.seeds:
        poses = mess(TIDY, seed)
        for k, thing in enumerate(THINGS):
            x, y, z = poses[k, :3]
            if thing.on:  # the phone on its footstool, its end OVERHANG_M out over the near edge
                piece = FURNITURE_OF[thing.on]
                face = np.array([math.cos(piece.facing), math.sin(piece.facing)])
                out = float((piece.edge() - np.array([x, y])) @ face) + PHONE_HALF[0] * abs(math.cos(_yaw_of(poses[k]) - piece.facing))
                assert z == pytest.approx(piece.height + thing.rest_z) and out == pytest.approx(OVERHANG_M, abs=0.004)
            else:  # on the floor, in its region, at its own height
                (x0, x1), (y0, y1) = thing.region
                assert x0 <= x <= x1 and y0 <= y <= y1 and z == thing.rest_z
                assert all(math.hypot(x - f.centre[0], y - f.centre[1]) >= f.radius + TIDY.tidy.spacing_m / 2
                           for f in FURNITURE_LIST)


def _yaw_of(pose) -> float:
    w, _, _, qz = pose[3:7]
    return 2.0 * math.atan2(qz, w)


def test_the_mess_lies_still_where_it_is_laid_out(model):
    for seed in TIDY.seeds:
        data, room = _room(model, seed)
        before = np.array([room.position(k).copy() for k in range(N_THINGS)])
        for _ in range(250):
            mujoco.mj_step(model, data)
        after = np.array([room.position(k) for k in range(N_THINGS)])
        assert np.abs(after - before).max() < 0.005  # each lies still where it was dropped


def test_the_duck_has_pollens_jaw_and_nothing_but_contacts_holds_a_thing(model):
    hinge = model.joint(mouth.MOUTH_JOINT)
    assert hinge.type[0] == mujoco.mjtJoint.mjJNT_HINGE
    assert tuple(hinge.range) == pytest.approx((mouth.CLOSED, mouth.OPEN))
    servo = model.actuator(mouth.MOUTH_ACTUATOR)
    assert servo.trntype[0] == mujoco.mjtTrn.mjTRN_JOINT and servo.trnid[0] == hinge.id
    assert servo.gainprm[0] == pytest.approx(mouth.KP) and servo.biasprm[1] == pytest.approx(-mouth.KP)
    assert tuple(servo.forcerange) == pytest.approx(mouth.FORCE_RANGE)
    assert model.body_mass[model.body(mouth.JAW).id] == pytest.approx(mouth.JAW_MASS)
    # No weld, no equality, no mocap: every thing is a free body of the world's, all along.
    assert model.neq == 0 and model.nmocap == 0
    for thing in THINGS:
        body = model.body(f"thing/{thing.name}").id
        assert model.body_parentid[body] == 0
        joint = model.joint(f"thing/{thing.name}")
        assert joint.type[0] == mujoco.mjtJoint.mjJNT_FREE and model.body_jntnum[body] == 1


def test_the_reference_duck_is_its_two_networks_and_its_flag_chooses_between_them(tmp_path):
    """tidy-duck.onnx is velstand as published and the floor pick (Pollen's ground pick fine-tuned), one or the
    other by body yaw's flag, the flag zeroed for both: rebuilt from them, it is the same network."""
    walk, pick, duck = load_policy(POLICIES / "velstand.onnx"), load_policy(POLICIES / "tidy_floor_pick.onnx"), load_policy(DUCK)
    build(POLICIES / "velstand.onnx", POLICIES / "tidy_floor_pick.onnx", tmp_path / "again.onnx")
    again = load_policy(tmp_path / "again.onnx")
    assert FLAG == 48 + FLAG_INDEX  # the observation carries the command from obs[48]
    rng = np.random.default_rng(0)
    for _ in range(50):
        obs = rng.normal(0.0, 0.5, 61).astype(np.float32)
        seen = obs.copy()
        seen[FLAG] = 0.0
        for flag, network in ((0.0, walk), (FLAG_ON - 0.2, walk), (1.0, pick), (FLAG_ON + 0.7, pick)):
            obs[FLAG] = flag
            assert np.array_equal(duck.act(obs), network.act(seen))
            assert np.array_equal(again.act(obs), duck.act(obs))


def test_the_guide_runs_the_ground_pick_as_the_robots_daemon_does(model):
    """Over a thing on the floor, lined up: the flag up, the phase written into the twist as robotd writes it,
    the head and body zeroed, the mouth opened at phi 0 and shut at close_phase, the walk back at end_phase."""
    lay_out(model, TIDY, 1)
    command = np.asarray(TIDY.command, dtype=float)
    sim, room = _standing(model, command * 0.0)
    guide = _Guide(TIDY, room, sim.ducks[0].adr, command)
    guide.target, guide.phase, guide.phase_at = INDEX["sock"], "settle", 0
    asked, mouths = [], []
    for step in range(round(6.0 / CTRL_DT)):
        out = guide.command(step)
        asked.append(out.copy())
        mouths.append(sim.data.ctrl[room.mouth_act])
        sim.step([out])
        room.update(step)
    asked = np.array(asked)
    picking = np.flatnonzero(asked[:, FLAG_INDEX] == 1.0)
    pick = GROUND_PICK
    assert len(picking) == round(pick.end_phase * pick.period_s / CTRL_DT)
    assert np.all(np.diff(picking) == 1) and asked[picking[-1] + 1, FLAG_INDEX] == 0.0
    phi = np.arange(len(picking)) * CTRL_DT / pick.period_s
    assert np.allclose(asked[picking, 0], np.cos(2 * np.pi * phi)) and np.allclose(asked[picking, 1], np.sin(2 * np.pi * phi))
    assert np.all(asked[picking, 2:FLAG_INDEX] == 0.0)
    shut = np.array(mouths)[picking]
    assert np.all(shut[phi < pick.close_phase] == mouth.OPEN) and np.all(shut[phi >= pick.close_phase] == mouth.CLOSED)


@pytest.mark.parametrize("taken", [True, False])
def test_handed_back_to_the_walk_the_beak_goes_up_only_with_a_thing_taken(model, taken):
    """The pick over, standing CHECK_S: a thing the pick took (up off the floor) has the head pitched toward
    CARRY_HEAD at HEAD_RATE from the walk's second step, before velstand's head at zero tips the beak down
    under it; an empty mouth keeps the head at zero."""
    lay_out(model, TIDY, 1)
    command = np.asarray(TIDY.command, dtype=float)
    sim, room = _standing(model, command * 0.0)
    room.update(0)
    k = INDEX["sock"]
    guide = _Guide(TIDY, room, sim.ducks[0].adr, command)
    guide.target, guide.phase, guide.phase_at = k, "pick", 0
    guide.picking = round(GROUND_PICK.end_phase * GROUND_PICK.period_s / CTRL_DT)
    where = room.position(k).copy()
    pitch = []
    for step in range(round(0.6 / CTRL_DT)):
        if taken:
            _put(model, sim.data, "sock", (where[0], where[1], where[2] + 0.03))
        out = guide.command(step)
        pitch.append(out[4])
        sim.step([out])
        room.update(step)
    pitch = np.array(pitch)
    if taken:
        expected = np.maximum(CARRY_HEAD[1], -HEAD_RATE * np.arange(len(pitch)))
        assert np.allclose(pitch, expected)
    else:
        assert np.all(pitch == 0.0)


def test_the_phone_is_bitten_off_its_footstool_and_only_the_pads_hold_it():
    """The reference duck guided from its start line: it walks up to the footstool, lines up, aims its beak
    level at the phone's end, opens, slides in, shuts, draws it in and lifts it off. Between the pads it
    touches nothing but the duck; with the pads' friction taken away it is pushed out."""
    model = compile_room(TIDY)
    lay_out(model, TIDY, 1)
    command = np.asarray(TIDY.command, dtype=float)
    stand = command.copy()
    stand[0:3] = 0.0
    sim, room = _standing(model, stand, load_policy(DUCK))
    data, phone = sim.data, INDEX["phone"]
    guide = _Guide(TIDY, room, sim.ducks[0].adr, command)
    opened, off, step = False, 0, 0
    while off < round(0.5 / CTRL_DT) and step < round(40.0 / CTRL_DT):
        sim.step([guide.command(step)])
        room.update(step)
        opened = opened or data.ctrl[room.mouth_act] == mouth.OPEN
        on_top, on_jaw, elsewhere = room.touch(phone)
        off = off + 1 if on_top and on_jaw and not elsewhere else 0  # between the pads, off the footstool
        step += 1
    assert opened and off == round(0.5 / CTRL_DT)
    assert room.position(phone)[2] > FURNITURE_OF["stool"].height + PHONE_HALF[2]
    still = command.copy()
    still[0:3] = 0.0
    still[3:6] = guide.asked_head
    top, jaw = mouth.pads(model)
    model.geom_friction[[*top, *jaw], 0] = 0.0
    for _ in range(round(1.0 / CTRL_DT)):
        data.ctrl[room.mouth_act] = mouth.CLOSED
        sim.step([still])
        room.update(step)
    # Squeezed between frictionless pads, the phone is pushed out of the mouth.
    assert not room.in_mouth[phone]
    assert np.linalg.norm(room.position(phone) - data.site_xpos[room.grip]) > 0.03


def test_a_thing_is_put_away_once_it_lies_still_in_its_place(model):
    data, room = _room(model)
    toybox, ball = PLACE_OF["toybox"], INDEX["ball"]
    _put(model, data, "ball", (*toybox.centre, THINGS[ball].rest_z + 0.01))
    for step in range(round((REST_S + 0.5) / CTRL_DT)):
        mujoco.mj_step(model, data)
        room.update(step)
    assert room.tidied_at[ball] is not None and room.left == N_THINGS - 1


@pytest.mark.parametrize("resisted,stops_within_m", [(True, 0.20), (False, None)])
def test_a_ball_rolling_on_the_floor_is_held_back_by_its_rolling_resistance(model, resisted, stops_within_m):
    """Launched at 10 cm/s along the floor, the ball stops within a hand's width when the room applies the
    floor's rolling resistance (ROLLING: 0.5 % of its weight, 14 cm by the book); MuJoCo's own rolling
    friction alone lets it roll on past half a metre."""
    data, room = _room(model)
    ball = INDEX["ball"]
    radius = THINGS[ball].shapes[0].size[0]
    _put(model, data, "ball", (0.3, 1.0, radius))
    dof = room.dofs[ball]
    data.qvel[dof:dof + 6] = [0.1, 0.0, 0.0, 0.0, 0.1 / radius, 0.0]
    start = float(data.qpos[room.qpos[ball]])
    for _ in range(round(4.0 / CTRL_DT)):
        if resisted:
            room.roll()
        mujoco.mj_step(model, data, nstep=round(CTRL_DT / model.opt.timestep))
    rolled = float(data.qpos[room.qpos[ball]]) - start
    if resisted:
        assert 0.10 < rolled < stops_within_m and abs(data.qvel[dof]) < 0.005
    else:
        assert rolled > 0.30


def test_a_ball_dropped_into_a_bin_from_the_beak_rests_on_its_bottom(model):
    """Let go from 20 cm as the beak tips down, a ball leaves it already falling and lands a centimetre a physics
    step: it rests on the toy box's bottom, sunk into the floor, instead of passing through a thin board."""
    data, room = _room(model)
    toybox, ball = PLACE_OF["toybox"], INDEX["ball"]
    _put(model, data, "ball", (*toybox.centre, 0.20))
    dof = room.dofs[ball]
    data.qvel[dof + 2] = -2.0
    for step in range(round((REST_S + 1.0) / CTRL_DT)):
        room.roll()
        mujoco.mj_step(model, data, nstep=round(CTRL_DT / model.opt.timestep))
        room.update(step)
    radius = THINGS[ball].shapes[0].size[0]
    assert room.position(ball)[2] == pytest.approx(BIN_FLOOR_M + radius, abs=0.002)
    assert room.tidied_at[ball] is not None


def test_a_place_s_outline_is_reckoned_on_the_way_to_its_middle():
    toybox = PLACE_OF["toybox"]
    west = (toybox.centre[0] - toybox.half[0] - 0.07, toybox.centre[1])
    assert _to_outline(west, toybox) == pytest.approx(0.07)
    assert _to_outline(toybox.centre, toybox) < 0.0


@pytest.mark.parametrize("ahead,put_away", [(-0.10, True), (0.06, False)])
def test_the_sneaker_is_put_away_on_the_floor_under_the_shoe_bench(model, ahead, put_away):
    """The shoe bench's place is the floor under its seat, open at the front: a sneaker lying still there is
    put away; one lying on the floor just in front of the bench is not."""
    data, room = _room(model)
    bench, sneaker = PLACE_OF["bench"], INDEX["sneaker"]
    front = bench.centre[1] + bench.half[1]
    _put(model, data, "sneaker", (bench.centre[0], front + ahead, THINGS[sneaker].rest_z + 0.005))
    for step in range(round((REST_S + 0.5) / CTRL_DT)):
        mujoco.mj_step(model, data)
        room.update(step)
    assert (room.tidied_at[sneaker] is not None) is put_away


def test_a_thing_that_leaves_its_place_scores_no_more_until_it_is_put_away_again(model):
    """The ball put away jiggles in its toy box and stays put away; taken out of it, it scores nothing;
    put back, it is put away again from its new frame on, and the room keeps both stretches."""
    data, room = _room(model)
    toybox, ball = PLACE_OF["toybox"], INDEX["ball"]
    rest = round((REST_S + 0.5) / CTRL_DT)
    frame, fastest = 0, 0.0

    def steps(count):
        nonlocal frame, fastest
        for _ in range(count):
            mujoco.mj_step(model, data)
            room.update(frame)
            fastest = max(fastest, room.speed(ball))
            frame += 1

    _put(model, data, "ball", (*toybox.centre, THINGS[ball].rest_z + 0.01))
    steps(rest)
    first = room.tidied_at[ball]
    assert first is not None
    fastest = 0.0
    dof = int(model.joint("thing/ball").dofadr[0])
    data.qvel[dof:dof + 3] = (0.2, 0.1, 0.3)
    steps(10)
    assert fastest > REST_SPEED and room.tidied_at[ball] == first
    _put(model, data, "ball", (toybox.centre[0] - 0.4, toybox.centre[1], THINGS[ball].rest_z))
    out = frame
    steps(1)
    assert room.tidied_at[ball] is None and seed_points(TIDY, room.tidied_at) == (0, TIDY.time_limit_s)
    _put(model, data, "ball", (*toybox.centre, THINGS[ball].rest_z + 0.01))
    steps(rest)
    again = room.tidied_at[ball]
    assert again is not None and again > out
    assert room.away == [[ball, first, out], [ball, again, None]]
    assert seed_points(TIDY, room.tidied_at) == (dict(TIDY.tidy.points)["ball"], pytest.approx((again + 1) * CTRL_DT))


def test_the_guide_takes_the_phone_first_then_pushes_the_sneaker_then_picks_up_the_floor_worth_most_first(model):
    data, room = _room(model)
    guide = _Guide(TIDY, room, _Addresses.of(model, TIDY.start.keyframe, ""), np.asarray(TIDY.command))
    command = guide.command(0)
    assert THINGS[guide.target].name == "phone"
    assert command.shape == (13,) and command[FLAG_INDEX] == 0.0
    assert data.ctrl[room.mouth_act] == mouth.CLOSED  # the mouth shut on the way

    def order(points):
        manifest = dataclasses.replace(TIDY, tidy=dataclasses.replace(TIDY.tidy, points=points))
        guide = _Guide(manifest, room, _Addresses.of(model, TIDY.start.keyframe, ""), np.asarray(TIDY.command))
        taken = []
        for _ in range(N_THINGS):
            k = guide._choose()
            taken.append(THINGS[k].name)
            room.tidied_at[k] = 0
        for k in range(N_THINGS):
            room.tidied_at[k] = None
        return taken

    # The things on the floor, the more points first; at equal points, in THINGS' order.
    assert order((("ball", 10), ("sock", 20), ("pen", 40), ("phone", 30), ("sneaker", 50))) == [
        "phone", "sneaker", "pen", "sock", "ball"]
    assert order((("ball", 10), ("sock", 10), ("pen", 10), ("phone", 10), ("sneaker", 10))) == [
        "phone", "sneaker", "ball", "sock", "pen"]


def test_a_seed_scores_the_things_it_ends_with_put_away_at_the_time_the_last_was_put_away():
    worth, limit = dict(TIDY.tidy.points), TIDY.time_limit_s
    assert seed_points(TIDY, (None,) * N_THINGS) == (0, limit)
    # The ball put away on frame 99, 2 s in, and the phone on frame 1999: the phone was the last, at 40 s.
    tidied_at = [None] * N_THINGS
    tidied_at[INDEX["ball"]], tidied_at[INDEX["phone"]] = 99, 1999
    assert seed_points(TIDY, tidied_at) == (worth["ball"] + worth["phone"], pytest.approx(40.0))
    # All five: every point, at the finish.
    assert seed_points(TIDY, range(N_THINGS)) == (sum(worth.values()), pytest.approx(N_THINGS * CTRL_DT))


# A points table of the shape the manifest's has, and one whose greatest common divisor is 3.
TENS = (("ball", 10), ("sock", 20), ("pen", 40), ("phone", 30), ("sneaker", 50))
THREES = (("ball", 3), ("sock", 6), ("pen", 9), ("phone", 12), ("sneaker", 15))


def _seeds(*scored):
    """A room's seeds, each its (points, when the last of them was scored)."""
    return tuple(SeedResult(s, "timeout", None, tidied=int(points > 0), points=points, points_at_s=at)
                 for s, (points, at) in enumerate(scored, 1))


def test_the_score_is_the_seeds_mean_points_the_sooner_first_at_equal_points():
    # The tens over five seeds: EPS is 10 / (2 * 5), a whole point.
    phones = _seeds((30, 25.3), (30, 45.6), (30, 34.6), (0, 180.0), (0, 180.0))
    assert mean_tidy_points(phones, 180.0, TENS) == pytest.approx(18 + 1.0 * (1 - 93.1 / 180))
    sooner = _seeds((30, 20.0), (30, 40.0), (30, 30.0), (0, 180.0), (0, 180.0))
    assert 18 < mean_tidy_points(phones, 180.0, TENS) < mean_tidy_points(sooner, 180.0, TENS) < 19
    assert mean_tidy_points(_seeds(*[(0, 180.0)] * 5), 180.0, TENS) == 0.0


@pytest.mark.parametrize("table,low,high", [
    (TENS, (10, 10, 10, 10, 10), (20, 10, 10, 10, 10)),
    (THREES, (3, 3, 3, 3), (6, 3, 3, 3)),
])
def test_no_time_outweighs_a_point_on_the_board(table, low, high):
    """One mean point step apart, the fewer points scored as early as can be still rank under the more
    scored at the limit."""
    early = mean_tidy_points(_seeds(*[(p, CTRL_DT) for p in low]), 180.0, table)
    late = mean_tidy_points(_seeds(*[(p, 180.0) for p in high]), 180.0, table)
    assert late > early
    rows = leaderboard([make_record(event_id="tidy-up", user="early", score=early, seeds_finished=0),
                        make_record(event_id="tidy-up", user="late", score=late, seeds_finished=0)])
    assert [row.record.user for row in rows] == ["late", "early"]


def test_a_rooms_file_keeps_every_stretch_a_thing_lay_put_away():
    trace, things = np.zeros((4, TRACE_WIDTH), np.float32), np.zeros((4, N_THINGS, POSE_WIDTH), np.float32)
    tidied = (3, None, None, 2, None)
    blob = encode(trace, things=things, things_settle=things[:1], tidied_at=tidied,
                  away=((0, 1, 2), (0, 3, None), (3, 2, None)))
    assert decode_things(blob)[2:] == (list(tidied), [(0, 1, 2), (0, 3, None), (3, 2, None)])
    # A file stored before the stretches were: a thing put away lay so from its frame on.
    stored = encode(trace, things=things, things_settle=things[:1], tidied_at=tidied)
    assert decode_things(stored)[3] == [(0, 3, None), (3, 2, None)]


def test_a_run_is_reproducible_and_records_its_things_and_its_mouth_beside_its_duck(model):
    short = dataclasses.replace(TIDY, time_limit_s=1.0)
    first = run_tidy(short, Still(), 2, model=model)
    again = run_tidy(short, Still(), 2, model=model)
    assert np.array_equal(first.trace, again.trace) and np.array_equal(first.things, again.things)
    assert np.array_equal(first.mouth, again.mouth)
    assert first.things.shape == (len(first.trace), N_THINGS, POSE_WIDTH)
    assert first.things_settle.shape == (len(first.settle), N_THINGS, POSE_WIDTH)
    assert first.mouth.shape == (len(first.trace),) and first.mouth_settle.shape == (len(first.settle),)
    assert np.all((first.mouth > mouth.CLOSED - 0.05) & (first.mouth < mouth.OPEN + 0.05))
    spots = mess(short, 2)
    assert np.allclose(first.things_settle[0, :, :2], spots[:, :2], atol=1e-6)
    assert first.status in ("timeout", "fall") and first.tidied == 0
    assert (first.points, first.points_at_s, first.away) == (0, short.time_limit_s, ())


def test_a_room_is_evaluated_its_things_and_mouth_stored_and_served(tmp_path):
    short = dataclasses.replace(TIDY, time_limit_s=1.0, sweep=Sweep(lo=0.3, hi=0.35, step=0.05, finalists=1),
                                seeds=(1, 2, 3))
    result = evaluate(short, Still())
    assert [(r.tidied, r.points, r.points_at_s) for r in result.per_seed] == [(0, 0, 1.0)] * 3
    assert result.score == pytest.approx(mean_tidy_points(result.per_seed, 1.0, TIDY.tidy.points)) == 0.0
    assert result.things.shape[1:] == (N_THINGS, POSE_WIDTH)
    settle, things, tidied, away = decode_things(trace_file(result))
    assert things.shape == result.things.shape and settle.shape == result.things_settle.shape
    assert tidied == [None] * N_THINGS and away == []
    opening_settle, opening = decode_mouth(trace_file(result))
    assert opening.shape == (len(things),) and opening_settle.shape == (len(settle),)

    app = create_app(ArenaConfig.from_env(store_dir=tmp_path, dev_user="coralie"))
    record = make_record(event_id="tidy-up", score=result.score, seeds_finished=0,
                         per_seed=result.per_seed, trace_seed=result.trace_seed)
    app.state.store.append(record, trace_file(result))
    api = TestClient(app)
    served = api.get(f"/api/runs/{record.run_id}/things")
    assert served.status_code == 200
    assert served.headers["X-Thing-Count"] == str(N_THINGS)
    assert served.headers["X-Tidied"] == ",".join(["-1"] * N_THINGS)
    assert served.headers["X-Away"] == ""
    frames = int(served.headers["X-Frame-Count"]) + int(served.headers["X-Settle-Frame-Count"])
    assert len(served.content) == frames * N_THINGS * POSE_WIDTH * 4
    jaw = api.get(f"/api/runs/{record.run_id}/mouth")
    assert jaw.status_code == 200
    assert len(jaw.content) == (int(jaw.headers["X-Frame-Count"]) + int(jaw.headers["X-Settle-Frame-Count"])) * 4
    assert api.get(f"/api/runs/{record.run_id}").json()["per_seed"][0] == {
        "seed": 1, "status": result.per_seed[0].status, "time_s": None, "tidied": 0, "points": 0, "points_at_s": 1.0}


def test_the_page_is_served_the_room_the_physics_compiles(tmp_path):
    api = TestClient(create_app(ArenaConfig.from_env(store_dir=tmp_path, dev_user="coralie")))
    event = next(e for e in api.get("/api/events").json()["events"] if e["id"] == "tidy-up")
    assert event["course"] == "room" and event["size_m"] == [2.4, 2.4]
    room = event["room"]
    assert [t["name"] for t in room["things"]] == [t.name for t in THINGS]
    assert [t["model"] for t in room["things"]] == [t.model for t in THINGS]
    assert {p["name"] for p in room["places"]} == set(PLACE_OF)
    assert len(event["walls"]) == 4
    bench = next(p for p in room["places"] if p["name"] == "bench")
    assert [b["name"] for b in bench["boxes"]] == ["side_nx", "side_px", "back", "seat"]
    assert next(t for t in room["things"] if t["name"] == "sneaker")["grip"] == "push"
    # What each thing scores, the manifest's.
    assert [t["points"] for t in room["things"]] == [dict(TIDY.tidy.points)[t.name] for t in THINGS]
    assert [f["name"] for f in room["furniture"]] == [f.name for f in FURNITURE_LIST] == ["stool"]
    assert all(f["geoms"] for f in room["furniture"])
    assert room["mouth"] == {"closed": mouth.CLOSED, "open": mouth.OPEN, "hinge": list(mouth.HINGE)}
    assert any(m["name"].startswith("arrow") for m in room["marks"])
    # Each thing wears its place's colour, and no two places share one.
    places = {p["name"]: p["rgba"] for p in room["places"]}
    for thing in room["things"]:
        assert thing["shapes"][-1]["rgba"] == places[thing["place"]]
    assert len({tuple(rgba) for rgba in places.values()}) == len(places)
