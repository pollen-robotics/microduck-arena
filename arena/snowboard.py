"""The snowboard rig: the legs robot with both feet fixed to one board.

The board is a child body of `ankle_left`, so it adds no degree of freedom; `ankle_right` is
welded to `ankle_left` at the stand pose, so the two feet and the board are one rigid piece and
the legs close into a loop. The rider stands SIDEWAYS, as on a real snowboard: the board's long
axis is the duck's own y (left foot downhill, "regular" stance when the lane's heading is -90 deg),
so the board's edge is set by the duck pitching forward (toe edge) or back (heel edge), the axis
its hips, knees and ankles are strongest about.

Board frame: x along the board (the travel direction), y across it toward the duck's back (the
heel side), z up out of the base. Three ways the board can meet the snow (`Board.kind`):

- `flat`: one box, isotropic low friction. It slides and spins like a sled: no carving.
- `edges`: the same box, plus an edge model (`EdgeModel`) that grips across the board once it is
  tilted onto an edge and lets it slide along, with a sidecut: a carved turn. MuJoCo cannot do this
  with contact friction alone, because a plane contact's tangent frame is fixed in the world, not
  in the board (measured: probes/contact_frame.py), so the grip is a force applied before every
  physics step. CPU-only: it has no mujoco-warp twin for training.
- `wheels`: hidden skateboard trucks under the board. Each truck rolls against the board on a
  bushing (a hinge spring) and steers by an equality that ties its steer angle to that roll, front
  one way and back the other, so tilting the board onto an edge turns it, as HUSKY models a
  skateboard (arXiv 2602.03205). Plain MJCF: it runs in mujoco-warp as the roller rig does.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
import functools
from dataclasses import dataclass, fields

import mujoco
import numpy as np

KINDS = ("flat", "edges", "wheels")


@dataclass(frozen=True)
class Board:
    kind: str = "wheels"
    length_m: float = 0.28
    width_m: float = 0.07
    thickness_m: float = 0.006
    mass_kg: float = 0.05
    # The base on snow, along the board: the sliding friction of a waxed base (0.03 to 0.1).
    base_mu: float = 0.06
    # The snow under everything else (the duck's body when it falls).
    snow_mu: float = 0.3
    # edges: the grip across the board on a set edge, the tilt that sets it fully, the sidecut.
    edge_mu: float = 0.8
    edge_full_deg: float = 6.0
    sidecut_m: float = 0.9
    edge_slip_mps: float = 0.08  # the lateral speed at which the grip saturates (regularised Coulomb)
    # wheels: the trucks.
    wheelbase_m: float = 0.20
    track_m: float = 0.06
    # Small wheels recessed into the deck: they stand only wheel_protrusion_m proud of its base, so the
    # base rides 2 mm over the snow and looks like it is on it. The deck itself never touches the snow
    # on this kind (its geom collides with nothing): tilted, its edge sinks a few mm into the snow, as
    # a carving edge does.
    wheel_radius_m: float = 0.006
    wheel_protrusion_m: float = 0.002
    steer_per_roll: float = 2.0  # truck steer angle per radian of board-to-truck roll
    roll_limit_deg: float = 15.0
    bushing_nm_per_rad: float = 2.5
    bushing_damping: float = 0.02
    # The grip across a wheel, i.e. the set edge in the snow: finite, so past 0.45 g of turn the board
    # skids sideways and scrubs speed rather than carving on rails .
    wheel_mu: float = 0.45
    # Rolling drag standing in for the base's sliding friction, as a torque: base_mu * N * r with
    # N a quarter of the duck's weight (0.74 kg).
    wheel_drag_nm: float | None = None

    def drag_nm(self) -> float:
        if self.wheel_drag_nm is not None:
            return self.wheel_drag_nm
        return self.base_mu * 0.79 * 9.81 / 4 * self.wheel_radius_m


def load_board(raw: dict | None) -> Board | None:
    if raw is None:
        return None
    known = {f.name for f in fields(Board)}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ValueError(f"[board]: unknown keys {unknown}")
    board = Board(**raw)
    if board.kind not in KINDS:
        raise ValueError(f"[board] kind must be one of {KINDS}, got {board.kind!r}")
    return board


def _quat(m: np.ndarray) -> np.ndarray:
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, m.flatten())
    return q


def _mat(q) -> np.ndarray:
    m = np.zeros(9)
    mujoco.mju_quat2Mat(m, np.asarray(q, dtype=float))
    return m.reshape(3, 3)


def _stand_frames(legs_xml: str, assets: dict[str, bytes]) -> dict:
    """The stand pose's frames, the trunk at (0, 0, SPAWN) facing +x on flat ground: each
    ankle's pose and the soles' lowest point. Only `ankle_left`, `ankle_right` and the soles are
    read, all of them rigid in the legs' MJCF."""
    from .constants import DEFAULT_POSE, JOINT_NAMES
    from .course import SPAWN_HEIGHT_M

    model = mujoco.MjModel.from_xml_string(legs_xml, assets=assets)
    data = mujoco.MjData(model)
    data.qpos[0:7] = [0, 0, SPAWN_HEIGHT_M, 1, 0, 0, 0]
    for name, angle in zip(JOINT_NAMES, DEFAULT_POSE):
        data.qpos[model.joint(name).qposadr[0]] = angle
    mujoco.mj_kinematics(model, data)
    out = {}
    for body in ("ankle_left", "ankle_right"):
        b = model.body(body).id
        out[body] = (data.xpos[b].copy(), data.xquat[b].copy())
    zmin, xs = np.inf, []
    for geom in ("left_foot_collision", "right_foot_collision"):
        g = model.geom(geom).id
        mesh = model.geom_dataid[g]
        verts = model.mesh_vert[model.mesh_vertadr[mesh] : model.mesh_vertadr[mesh] + model.mesh_vertnum[mesh]]
        world = verts @ data.geom_xmat[g].reshape(3, 3).T + data.geom_xpos[g]
        zmin = min(zmin, float(world[:, 2].min()))
        xs += [float(world[:, 0].min()), float(world[:, 0].max())]
    out["sole_zmin"] = zmin
    out["feet_x"] = (min(xs) + max(xs)) / 2
    return out


# The board's frame in the stand frame: x along the duck's y, y toward its back (-x), z up.
_BOARD_IN_STAND = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])


def _board_in_ankle(frames: dict, board: Board) -> tuple[np.ndarray, np.ndarray]:
    """The board's pose in ankle_left's frame: its top face just under the soles' lowest point,
    centred under the feet, long axis along the duck's y."""
    p_l, q_l = frames["ankle_left"]
    r_l = _mat(q_l)
    centre = np.array([frames["feet_x"], 0.0, frames["sole_zmin"] - 0.0005 - board.thickness_m / 2])
    return r_l.T @ (centre - p_l), _quat(r_l.T @ _BOARD_IN_STAND)


@functools.cache
def drawn_board(board: Board | None = None) -> dict:
    """What a page needs to draw the board on the legs rig's kinematics: its body's parent, pose
    there (MJCF, w x y z) and half-sizes, and its hidden wheels (drawn as the trucks they are)."""
    from .course import _robot

    board = board or Board()
    root, assets = _robot("legs")
    pos, quat = _board_in_ankle(_stand_frames(ET.tostring(root, encoding="unicode"), assets), board)
    # The wheels are never drawn: a page shows a snowboard. Its bindings stand under the feet, which
    # sit at the duck's +-y (the board's x) on the stand pose.
    return {
        "parent": "ankle_left",
        "pos": [float(v) for v in pos],
        "quat": [float(v) for v in quat],
        "half": [board.length_m / 2, board.width_m / 2, board.thickness_m / 2],
        "kind": board.kind,
        "bindings": [[0.042, 0.0], [-0.042, 0.0]],
    }


def rise_m(board: Board) -> float:
    """How much higher than the legs rig the trunk spawns: the board, and under it the trucks."""
    stack = board.thickness_m
    if board.kind == "wheels":
        stack += board.wheel_protrusion_m
    return stack + 0.002


def attach(root: ET.Element, board: Board, assets: dict[str, bytes]) -> None:
    """Put `board` under the legs robot in `root` (the legs MJCF, visuals stripped), in place."""
    frames = _stand_frames(ET.tostring(root, encoding="unicode"), assets)
    p_l, q_l = frames["ankle_left"]
    p_r, q_r = frames["ankle_right"]
    r_l, r_r = _mat(q_l), _mat(q_r)
    t = board.thickness_m
    pos, quat = _board_in_ankle(frames, board)

    for geom in root.iter("geom"):
        if geom.get("name") in ("left_foot_collision", "right_foot_collision"):
            geom.set("contype", "0")
            geom.set("conaffinity", "0")

    ankle = next(b for b in root.iter("body") if b.get("name") == "ankle_left")
    body = ET.SubElement(ankle, "body", name="board", pos=_v(pos), quat=_v(quat))
    ET.SubElement(body, "inertial", pos="0 0 0", mass=str(board.mass_kg),
                  diaginertia=_v(_box_inertia(board.mass_kg, board.length_m, board.width_m, t)))
    deck = ET.SubElement(body, "geom", name="board", type="box", group="3",
                         size=_v((board.length_m / 2, board.width_m / 2, t / 2)),
                         friction=_v((board.base_mu, 0.005, 0.0001)), priority="2", condim="3")
    if board.kind == "wheels":
        # The hidden wheels are the only contact: the deck passes through the snow where it tilts.
        deck.set("contype", "0")
        deck.set("conaffinity", "0")
    ET.SubElement(body, "site", name="board_centre", pos="0 0 0")

    equality = root.find("equality")
    if equality is None:
        equality = ET.SubElement(root, "equality")
    # A weld's relpose is body1's pose in body2's frame (measured in tests/test_snowboard.py).
    rel_pos = r_l.T @ (p_r - p_l)
    rel_quat = _quat(r_l.T @ r_r)
    ET.SubElement(equality, "weld", name="board_weld", body1="ankle_right", body2="ankle_left",
                  relpose=_v((*rel_pos, *rel_quat)), solref="0.01 1")

    contact = root.find("contact")
    if contact is None:
        contact = ET.SubElement(root, "contact")
    ET.SubElement(contact, "exclude", body1="board", body2="ankle_right")

    if board.kind == "wheels":
        _trucks(body, board, equality, contact)


def _axle_z(board: Board) -> float:
    """The axles' height in the board's frame: a wheel's radius less its protrusion over the base."""
    return -board.thickness_m / 2 + board.wheel_radius_m - board.wheel_protrusion_m


def _trucks(board_body: ET.Element, board: Board, equality: ET.Element, contact: ET.Element) -> None:
    t, r = board.thickness_m, board.wheel_radius_m
    lim = math.radians(board.roll_limit_deg)
    for name, x, sign in (("front", board.wheelbase_m / 2, 1.0), ("back", -board.wheelbase_m / 2, -1.0)):
        truck = ET.SubElement(board_body, "body", name=f"truck_{name}",
                              pos=_v((x, 0.0, _axle_z(board))))  # the axle, inside the deck
        ET.SubElement(truck, "inertial", pos="0 0 0", mass="0.01", diaginertia="2e-6 2e-6 2e-6")
        ET.SubElement(truck, "joint", name=f"passive_truck_{name}_roll", type="hinge", axis="1 0 0",
                      range=f"{-lim} {lim}", stiffness=str(board.bushing_nm_per_rad),
                      damping=str(board.bushing_damping), armature="1e-5")
        ET.SubElement(truck, "joint", name=f"passive_truck_{name}_steer", type="hinge", axis="0 0 1",
                      range=f"{-lim * abs(board.steer_per_roll)} {lim * abs(board.steer_per_roll)}",
                      damping="0.001", armature="1e-5")
        # The deck tilted down toward one side, the truck (held flat by its wheels) rolls against
        # it the other way; the front truck then steers the nose toward the low side and the back
        # truck the other way, so the board turns toward its lean (measured: probes/truck_turn.py).
        k = sign * board.steer_per_roll
        ET.SubElement(equality, "joint", name=f"truck_{name}_couple", joint1=f"passive_truck_{name}_steer",
                      joint2=f"passive_truck_{name}_roll", polycoef=f"0 {k} 0 0 0", solref="0.01 1")
        ET.SubElement(contact, "exclude", body1="board", body2=f"truck_{name}")
        for side, y in (("l", board.track_m / 2), ("r", -board.track_m / 2)):
            wheel = ET.SubElement(truck, "body", name=f"wheel_{name}_{side}", pos=_v((0.0, y, 0.0)))
            ET.SubElement(wheel, "inertial", pos="0 0 0", mass="0.005", diaginertia="4e-7 4e-7 4e-7")
            ET.SubElement(wheel, "joint", name=f"passive_wheel_{name}_{side}", type="hinge", axis="0 1 0",
                          frictionloss=str(board.drag_nm()), damping="0", armature="1e-6")
            ET.SubElement(wheel, "geom", name=f"wheel_{name}_{side}", type="cylinder", group="3",
                          size=_v((r, 0.004)), zaxis="0 1 0",
                          friction=_v((board.wheel_mu, 0.005, 0.0001)), priority="2", condim="3")
            ET.SubElement(contact, "exclude", body1="board", body2=f"wheel_{name}_{side}")


def training_spec(xml_path, board: Board | None = None) -> mujoco.MjSpec:
    """The snowboard robot for training (mjlab's spec_fn): `xml_path`, a robot MJCF such as
    mjlab_microduck's robot_walk.xml, with `board` attached exactly as the Arena attaches it.
    Its new joints are all named passive_*, so mjlab's BAM actuators (target "^(?!passive_).*")
    and the 14-joint observations leave them out, as they do the roller rig's wheels."""
    from pathlib import Path

    path = Path(xml_path)
    root = ET.parse(path).getroot()
    compiler = root.find("compiler")
    compiler.set("meshdir", str((path.parent / compiler.get("meshdir", ".")).resolve()))
    attach(root, board or Board(), {})
    return mujoco.MjSpec.from_string(ET.tostring(root, encoding="unicode"))


def _box_inertia(m, lx, ly, lz):
    return (m * (ly**2 + lz**2) / 12, m * (lx**2 + lz**2) / 12, m * (lx**2 + ly**2) / 12)


def _v(values) -> str:
    return " ".join(f"{float(v):.9g}" for v in values)


def board_tilt(model, data) -> float:
    """The board's roll against the floor it rides on, radians: positive with its heel side (+y)
    raised, i.e. on its toe edge; negative on its heel edge."""
    r = data.xmat[model.body("board").id].reshape(3, 3)
    floor = model.geom("floor").id
    normal = data.geom_xmat[floor].reshape(3, 3)[:, 2]
    # Roll about the board's own x: the floor normal seen in the board's y-z plane.
    ny, nz = float(r[:, 1] @ normal), float(r[:, 2] @ normal)
    return math.atan2(ny, nz)


def board_heading(model, data) -> float:
    """The board's nose direction in the world's x-y plane, radians (0 straight down the lane)."""
    r = data.xmat[model.body("board").id].reshape(3, 3)
    return math.atan2(r[1, 0], r[0, 0])


class EdgeModel:
    """A set edge's grip across the board, applied as a force before every physics step.

    MuJoCo gives the board its sliding friction along (and, untouched, across) the board. On top
    of it, at each of the board's contacts with the floor, a force across the board resists the
    contact's sideways slip: up to (mu(tilt) - base_mu) times that contact's normal force, where
    mu rises from base_mu flat to edge_mu once the board is tilted edge_full_deg, saturating at
    edge_slip_mps of slip (a regularised Coulomb law; stiffer than that and the explicit force
    rings at the 5 ms step). The direction "across" follows the edge's sidecut: at a contact a
    distance s along the board from its centre, the edge runs at s / (sidecut cos tilt) radians to
    the board's axis, toward the tilted edge, so a board on its edge is pushed round an arc, a
    carved turn. Normal forces come from the last solved step (they are consistent with
    data.contact then): one step stale.
    """

    def __init__(self, model, board: Board):
        self.model, self.board = model, board
        self.board_geom = model.geom("board").id
        self.board_body = model.body("board").id
        self.floor = model.geom("floor").id
        self.force6 = np.zeros(6)

    def __call__(self, model, data) -> None:
        data.qfrc_applied[:] = 0.0
        b = self.board
        tilt = board_tilt(model, data)
        set_ = min(abs(tilt) / math.radians(b.edge_full_deg), 1.0)
        extra = (b.edge_mu - b.base_mu) * set_
        if extra <= 0.0 or data.ncon == 0:
            return
        r = data.xmat[self.board_body].reshape(3, 3)
        centre = data.xpos[self.board_body]
        normal = data.geom_xmat[self.floor].reshape(3, 3)[:, 2]
        edge_side = -1.0 if tilt > 0 else 1.0  # the low edge: toe (-y) when tilt > 0
        radius = b.sidecut_m * max(math.cos(tilt), 0.2)
        vel = np.zeros(6)
        for i in range(data.ncon):
            con = data.contact[i]
            if {con.geom1, con.geom2} != {self.board_geom, self.floor} or con.efc_address < 0:
                continue
            mujoco.mj_contactForce(model, data, i, self.force6)
            n_force = abs(float(self.force6[0]))
            if n_force <= 0.0:
                continue
            point = np.array(con.pos)
            s = float(r[:, 0] @ (point - centre))
            # The edge's direction at s, in the board's x-y plane: rotated toward the set edge.
            a = edge_side * s / radius
            along = math.cos(a) * r[:, 0] + math.sin(a) * r[:, 1]
            along -= (along @ normal) * normal
            along /= np.linalg.norm(along)
            across = np.cross(normal, along)
            mujoco.mj_objectVelocity(model, data, mujoco.mjtObj.mjOBJ_GEOM, self.board_geom, vel, 0)
            # Velocity of the contact point: the geom's linear velocity plus omega x (p - c).
            v_point = vel[3:6] + np.cross(vel[0:3], point - data.geom_xpos[self.board_geom])
            slip = float(across @ v_point)
            magnitude = -extra * n_force * max(-1.0, min(1.0, slip / b.edge_slip_mps))
            mujoco.mj_applyFT(model, data, magnitude * across, np.zeros(3), point,
                              self.board_body, data.qfrc_applied)
