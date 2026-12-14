"""The microduck's mouth, for the room: its lower jaw on a hinge, as Pollen's current robot has it.

The Arena's robot (`assets/robot/legs/robot_allcollisions.xml`) is an export from before the mouth was
a joint: its jaw is fixed to the head. Pollen's model since 2026-12 (`pollen-robotics/microduck_rl`,
Apache-2.0, `src/mjlab_microduck/robot/microduck/robot_walk.xml` at 5cb94acc14fd) hangs the jaw on a
hinge, `mouth`, from -5 degrees (closed, squeezing what it holds) to +30 (open), driven by a servo of
the same class as the other 14. `articulate` gives the room's duck that jaw, with Pollen's hinge, range,
mass, inertia and servo gain, everything else unchanged. Both exports place the head's meshes the same
way: mapped through the bottom head shell's placement in each, Pollen's `mouth_tip` lands within
0.1 mm of the Arena's.

The duck holds a thing only by squeezing it between its two rubber pads, the soft one under the upper
bill (`soft_mouth_top`) and the one on the jaw (`jaw_soft`): no weld, no equality, nothing but contacts.
The pads collide as boxes fitted to the meshes' surfaces (sampled, not read off their vertices: a flat
face is two triangles, its middle has no vertex). Shut, the two pads' faces meet flat, 0.3 mm apart.
Two of the head's collision meshes are convex hulls that fill the space between the pads (the jaw's,
and the bottom head shell's), so in the room they are replaced by boxes the size of what they cover
behind and under the mouth; the top head shell's hull stays as it is.
"""

from __future__ import annotations

import mujoco
import numpy as np

HEAD = "jaw_soft"  # the head's body in the Arena's export (its head_roll link)
JAW = "jaw"  # the jaw's body, the mouth's joint and its servo
MOUTH_JOINT = "mouth"
MOUTH_ACTUATOR = "mouth"
PAD_TOP = "mouth/pad_top"  # the upper pad's flat face, on the head
TOP_PARTS = (PAD_TOP, "mouth/pad_top_lip", "mouth/pad_top_left", "mouth/pad_top_right",
             "mouth/pad_top_wing_left", "mouth/pad_top_wing_right")  # and its lip, rims and back corners
PAD_JAW = "mouth/pad_jaw"  # the jaw's pad, a slab whose top is flat across the mouth
PAD_PARTS = (PAD_JAW, "mouth/pad_front", "mouth/pad_left", "mouth/pad_right", "mouth/pad_wing_left",
             "mouth/pad_wing_right")  # and its rounded front, lowered side edges and back corners
JAW_LIP = ("mouth/jaw_lip", "mouth/jaw_lip_tip")  # the jaw's hard front edge, before the pad

CLOSED = -0.08726646259973068  # rad: Pollen's lower limit, the jaw shut and squeezing
OPEN = 0.5235987755982846  # rad: its upper limit, the mouth wide open

# In the Arena head's frame (x up, y to the duck's left, -z ahead along the beak): Pollen's jaw body
# sits at (0.0401, -0.0032, -0.016) in its head, turned (0, 0.707107, 0, 0.707107), its hinge about
# its own z; mapped here, the hinge runs along y through (0.0034, *, -0.018). Opening (+) swings the
# jaw down and back.
HINGE = (0.0034, 0.0, -0.018)
AXIS = (0.0, 1.0, 0.0)

# Pollen's jaw: 15.752 g, its centre of mass and inertia mapped into the Arena head's axes.
JAW_MASS = 0.015752
_POLLEN_JAW_COM = np.array([-0.0351299, -0.0140057, -0.0386668])
_POLLEN_JAW_INERTIA = (1.62373e-05, 2.13179e-05, 6.43306e-06, -1.32772e-06, -7.95684e-07, -3.11136e-07)

# Pollen's `chosen_actuator` class, the mouth's servo as every other joint's.
KP = 0.55
FORCE_RANGE = (-0.96, 0.96)
DAMPING = 0.053
FRICTIONLOSS = 0.0048
ARMATURE = 0.0018

# The pads: rubber on plastic. Their priority makes their friction the contact's, whatever they touch.
PAD_FRICTION = (1.0, 0.01, 0.0001)
PAD_CONDIM = 4
PAD_PRIORITY = 2
PAD_SOLREF: tuple[float, float] | None = None  # the pads' contact softness (None: MuJoCo's default)
PAD_SOLIMP: tuple[float, ...] | None = None
PAD_RGBA = (0.98, 0.71, 0.0, 1.0)


def _box(lo, hi) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """A box (centre, half sizes) from its two corners, in mm."""
    lo, hi = np.array(lo, dtype=float) / 1000, np.array(hi, dtype=float) / 1000
    return tuple(((lo + hi) / 2).tolist()), tuple(((hi - lo) / 2).tolist())


# Boxes, (centre, half sizes), in the head's frame (x up, y left, -z ahead), the mouth shut at 0, fitted
# to the meshes' surfaces sampled on a 0.15 mm grid (`tests/test_tidy.py` holds the measured levels).
# The upper pad is a rubber sheet whose face, 7.1 mm under the head's origin, runs 2 cm back from its
# lip, 8.3 cm across; its lip, the front 2.1 mm, and its rims, the outer 2.6 mm each side, hang 2.1 mm
# lower. The jaw's pad is a rubber slab 8 mm thick whose top is flat across it (7.4 mm under the head's
# origin shut, 0.3 mm under the upper pad's face): no pocket, no side walls; its front rounded and 2 mm
# lower, as are its side edges, so that shut the upper pad's lip and rims close over them. Before it,
# the jaw's hard front edge stands 0.7 mm under the pad's top. Back from the middle, both pads' corners
# reach a centimetre further than their middles. Under the pad, the jaw; behind and under the mouth, the
# head.
_TOP_PAD = _box((-7.1, -41.5, -74.3), (-5.9, 41.5, -54.7))
_TOP_LIP = _box((-9.2, -44.1, -76.4), (-5.9, 44.1, -74.3))
_TOP_RIM = _box((-9.0, 41.5, -74.3), (-5.9, 44.1, -43.7))  # the left; the right mirrors it
_TOP_WING = _box((-7.1, 33.0, -54.7), (-5.9, 41.5, -43.7))
_JAW_PAD = _box((-15.4, -41.5, -74.2), (-7.4, 41.5, -52.6))
_JAW_FRONT = _box((-14.7, -41.5, -75.6), (-9.5, 41.5, -74.2))
_JAW_SIDE = _box((-14.4, 41.5, -75.0), (-9.3, 44.0, -46.0))
_JAW_WING = _box((-15.4, 28.0, -52.6), (-7.4, 41.5, -45.4))
_JAW_LIP = _box((-15.6, -45.5, -77.0), (-8.1, 45.5, -75.8))
_JAW_LIP_TIP = _box((-12.0, -45.5, -77.7), (-8.1, 45.5, -77.0))
_JAW_BONE = ((-0.01655, 0.0, -0.04690), (0.00085, 0.0457, 0.03080))
_HEAD_BACK = ((-0.00685, 0.0, -0.00125), (0.01005, 0.0459, 0.03975))
_REPLACED = ("jaw", "bottom_head_shell")  # collision meshes whose hulls fill the mouth


def _mat(quat) -> np.ndarray:
    out = np.zeros(9)
    mujoco.mju_quat2Mat(out, np.asarray(quat, dtype=float))
    return out.reshape(3, 3)


def _pollen_to_arena() -> tuple[np.ndarray, np.ndarray]:
    """The rotation and offset taking a point of Pollen's head frame to the Arena's, through the bottom
    head shell's placement in each: Arena (-0.0043, 0, -0.018) turned (0.5, 0.5, 0.5, 0.5), Pollen
    (0, 0.0045, -0.016) turned (0.707107, 0.707107, 0, 0)."""
    ra, rp = _mat((0.5, 0.5, 0.5, 0.5)), _mat((0.707107, 0.707107, 0.0, 0.0))
    rot = ra @ rp.T
    return rot, np.array([-0.0043, 0.0, -0.018]) - rot @ np.array([0.0, 0.0045, -0.016])


def jaw_inertial() -> tuple[np.ndarray, np.ndarray]:
    """Pollen's jaw's centre of mass and full inertia tensor, in the Arena head's frame."""
    rot, offset = _pollen_to_arena()
    rj = _mat((0.0, 0.707107, 0.0, 0.707107))
    com = rot @ (np.array([0.0401, -0.0032, -0.016]) + rj @ _POLLEN_JAW_COM) + offset
    ixx, iyy, izz, ixy, ixz, iyz = _POLLEN_JAW_INERTIA
    tensor = np.array([[ixx, ixy, ixz], [ixy, iyy, iyz], [ixz, iyz, izz]])
    whole = rot @ rj
    return com, whole @ tensor @ whole.T


def _shifted(inertia: np.ndarray, mass: float, offset: np.ndarray) -> np.ndarray:
    """Parallel axes: `inertia` about a centre of mass, moved `offset` away."""
    return inertia + mass * (float(offset @ offset) * np.eye(3) - np.outer(offset, offset))


def _full(tensor: np.ndarray) -> list[float]:
    return [tensor[0, 0], tensor[1, 1], tensor[2, 2], tensor[0, 1], tensor[0, 2], tensor[1, 2]]


def articulate(spec: mujoco.MjSpec, prefix: str = "") -> None:
    """Hang the duck's jaw on Pollen's hinge, take its mass out of the head, and give the mouth its
    pads, its servo, and collisions that leave the space between the pads open."""
    head = spec.body(prefix + HEAD)
    collision = None
    for geom in list(head.geoms):
        if geom.type == mujoco.mjtGeom.mjGEOM_MESH and geom.meshname in _REPLACED \
                and (geom.contype or geom.conaffinity):
            collision = collision or (geom.contype, geom.conaffinity, geom.group)
            spec.delete(geom)
    contype, conaffinity, group = collision if collision is not None else (1, 1, 3)

    # The head without its jaw: the same total mass and centre of mass, jaw and head together.
    m_head = float(head.mass)
    c_head = np.array(head.ipos, dtype=float)
    i_head = np.zeros((3, 3))
    full = np.array(head.fullinertia, dtype=float)
    if np.all(np.isfinite(full)):
        i_head = np.array([[full[0], full[3], full[4]], [full[3], full[1], full[5]], [full[4], full[5], full[2]]])
    else:
        r = _mat(head.iquat)
        i_head = r @ np.diag(np.array(head.inertia, dtype=float)) @ r.T
    c_jaw, i_jaw = jaw_inertial()
    m_rest = m_head - JAW_MASS
    c_rest = (m_head * c_head - JAW_MASS * c_jaw) / m_rest
    i_rest = i_head - _shifted(i_jaw, JAW_MASS, c_jaw - c_head)
    i_rest = i_rest - m_rest * (float((c_rest - c_head) @ (c_rest - c_head)) * np.eye(3)
                                - np.outer(c_rest - c_head, c_rest - c_head))
    head.mass = m_rest
    head.ipos = c_rest.tolist()
    head.fullinertia = _full(i_rest)
    head.explicitinertial = True

    def box(body, name, centre, half, origin, rubber):
        geom = body.add_geom(name=prefix + name, type=mujoco.mjtGeom.mjGEOM_BOX,
                             pos=(np.array(centre) - np.array(origin)).tolist(), size=list(half),
                             contype=contype, conaffinity=conaffinity, group=group)
        if rubber:
            geom.friction = list(PAD_FRICTION)
            geom.condim = PAD_CONDIM
            geom.priority = PAD_PRIORITY
            geom.rgba = list(PAD_RGBA)
            if PAD_SOLREF is not None:
                geom.solref = list(PAD_SOLREF)
            if PAD_SOLIMP is not None:
                geom.solimp = list(PAD_SOLIMP)
        return geom

    def mirrored(body, name, centre, half, origin, rubber):
        (cx, cy, cz) = centre
        box(body, f"{name}_left", (cx, cy, cz), half, origin, rubber)
        box(body, f"{name}_right", (cx, -cy, cz), half, origin, rubber)

    origin = np.zeros(3)
    box(head, PAD_TOP, *_TOP_PAD, origin, rubber=True)
    box(head, "mouth/pad_top_lip", *_TOP_LIP, origin, rubber=True)
    mirrored(head, "mouth/pad_top", *_TOP_RIM, origin, rubber=True)
    mirrored(head, "mouth/pad_top_wing", *_TOP_WING, origin, rubber=True)
    box(head, "mouth/head_back", *_HEAD_BACK, origin, rubber=False)

    jaw = head.add_body(name=prefix + JAW, pos=list(HINGE))
    jaw.mass = JAW_MASS
    jaw.ipos = (c_jaw - np.array(HINGE)).tolist()
    jaw.fullinertia = _full(i_jaw)
    jaw.explicitinertial = True
    jaw.add_joint(name=prefix + MOUTH_JOINT, type=mujoco.mjtJoint.mjJNT_HINGE, axis=list(AXIS),
                  range=[CLOSED, OPEN], damping=DAMPING, frictionloss=FRICTIONLOSS, armature=ARMATURE)
    hinge = np.array(HINGE)
    box(jaw, PAD_JAW, *_JAW_PAD, hinge, rubber=True)
    box(jaw, "mouth/pad_front", *_JAW_FRONT, hinge, rubber=True)
    mirrored(jaw, "mouth/pad", *_JAW_SIDE, hinge, rubber=True)
    mirrored(jaw, "mouth/pad_wing", *_JAW_WING, hinge, rubber=True)
    box(jaw, "mouth/jaw_lip", *_JAW_LIP, hinge, rubber=False)
    box(jaw, "mouth/jaw_lip_tip", *_JAW_LIP_TIP, hinge, rubber=False)
    box(jaw, "mouth/jaw_bone", *_JAW_BONE, hinge, rubber=False)
    joint = spec.joint(prefix + MOUTH_JOINT)
    joint.limited = mujoco.mjtLimited.mjLIMITED_TRUE

    act = spec.add_actuator(name=prefix + MOUTH_ACTUATOR, target=prefix + MOUTH_JOINT,
                            trntype=mujoco.mjtTrn.mjTRN_JOINT)
    act.set_to_position(kp=KP, kv=0.0)
    act.forcelimited = True
    act.forcerange = list(FORCE_RANGE)
    act.ctrllimited = True
    act.ctrlrange = [CLOSED, OPEN]


GRIP = "mouth/grip"  # a site on the head between the pads: where the guide aims what the mouth is to take
GRIP_POS = (-0.0094, 0.0, -0.0644)  # 2.3 mm under the upper pad's face, 1.2 cm behind its lip's front


def add_grip_site(spec: mujoco.MjSpec, prefix: str = "") -> None:
    spec.body(prefix + HEAD).add_site(name=prefix + GRIP, pos=list(GRIP_POS), size=[0.003, 0, 0], group=3)


def fix_keyframe(model, key: int, joint_names, pose, prefix: str = "") -> None:
    """A keyframe written before the jaw was hung has its joints' values shifted past the mouth's:
    set the 14 servos' by name again, and the mouth shut, its servo holding it there."""
    for name, value in zip(joint_names, pose):
        model.key_qpos[key, model.joint(prefix + name).qposadr[0]] = value
    model.key_qpos[key, model.joint(prefix + MOUTH_JOINT).qposadr[0]] = CLOSED
    model.key_ctrl[key, model.actuator(prefix + MOUTH_ACTUATOR).id] = CLOSED


def pads(model, prefix: str = "") -> tuple[frozenset[int], frozenset[int]]:
    """The upper pad's geoms, and the jaw's: its pad's and its hard front edge's."""
    return (frozenset(model.geom(prefix + n).id for n in TOP_PARTS),
            frozenset(model.geom(prefix + n).id for n in PAD_PARTS + JAW_LIP))
