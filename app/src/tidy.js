// Tidy Up's room (arena/tidy.py): the floor, the walls, the furniture the things wait on, the places
// they go and the sneaker's lane painted on the floor, drawn from the event's own numbers
// (`event.walls`, `event.room`), never from a second arithmetic; and the five things, posed frame by
// frame as the run's file recorded them (/runs/{id}/things), the way a tug's string is. Each thing,
// place and piece of furniture is drawn as what it is (tidy-models.js) at the physics' own sizes: the
// furniture as its very geoms, a turned post and its beads, a holder's walls, a dock's lip and back.
// Frames are MJCF (z up): the room is built in them, in a group turned onto the scene's y up, as a
// duck's rig is. Over the picture, its legend: what each thing scores, ticked while it lies put away.

import {
  BoxGeometry,
  Color,
  CylinderGeometry,
  Group,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SphereGeometry,
} from "three";
import { flat } from "./palette.js";
import { nameplate } from "./plate.js";
import { leadIn } from "./replay.js";
import {
  ballModel, benchModel, containerModel, crumpledSockModel, pencilModel, penModel, phoneModel, rolledSockModel, sneakerModel, tableModel,
} from "./tidy-models.js";

/** One thing's recorded pose: its position, then its quaternion w, x, y, z (arena/tidy.py POSE_WIDTH). */
export const POSE_WIDTH = 7;

// Where the start line is painted: just ahead of a duck standing at the origin, its toes behind it.
export const START_LINE_X = 0.1;
const LINE = [0.98, 0.973, 0.949];
const FLOOR = [0.42, 0.34, 0.27];  // light oak
const BEYOND = [0.33, 0.35, 0.33];
const WALL = [0.93, 0.92, 0.88];
// A place's plate floats this far over its rim, naming what goes in.
const PLATE_LIFT = 0.12;
const PLATE_HEIGHT = 0.05;

// Where a room's chase crosses from the side its clip names to the other, in three.js z (-y): the
// -y half's middle, and over how far either way it pans across.
const SIDE_SWITCH_Z = 0.3;
const SIDE_PAN_Z = 0.25;

/**
 * Which side of its duck a room's chase stands, as a factor of the `side` its clip names, from the
 * chase's `across` (three.js z, -y): that side (+1) while the duck is in the room's +y half and its
 * middle, where it lies toward the room; the other (-1) once the duck is well into the -y half, so
 * that the camera never stands beyond the near wall, looking over it at a duck that the shoe bench
 * against it, as tall as two ducks, would hide. Between the two it pans through straight ahead, and,
 * `across` being smoothed, never cuts. Pure, so it is testable.
 */
export const roomSide = (across) => Math.max(-1, Math.min(1, (SIDE_SWITCH_Z - across) / SIDE_PAN_Z));

/** The floats of one frame of the things: every thing's pose, in the room's THINGS order. */
export const thingsWidth = (count) => count * POSE_WIDTH;

/** Frame `f` of a things track: a view, no copy. */
export const thingsAt = (track, f, count) => track.subarray(f * thingsWidth(count), (f + 1) * thingsWidth(count));

/**
 * A lane's things from where its duck stands, `lead` frames before its trace, as a tug's string is led
 * in (tug.js tugString): the settle's last `lead` frames, its first held when shorter, then the timed ones.
 */
export function thingsTrack({ settle, trace }, lead, count) {
  const width = thingsWidth(count);
  const kept = settle ? settle.subarray(Math.max(0, settle.length - lead * width)) : new Float32Array(0);
  return leadIn(kept, trace, lead, width);
}

/** A room's duck's mouth from where it stands, `lead` frames before its trace, as its things are:
 * how far open (rad) a frame. */
export function openingTrack({ settle, trace }, lead) {
  const kept = settle ? settle.subarray(Math.max(0, settle.length - lead)) : new Float32Array(0);
  return leadIn(kept, trace, lead, 1);
}

/** Whether a stretch a thing lay put away, [thing, from, to] in timed frames (-1 for a `to` at the end),
 * holds frame `f` of a track led in by `lead` frames. */
const lying = ([, from, to], f, lead) => f >= from + lead && (to < 0 || f < to + lead);

/** Whether thing `k` lies put away at frame `f` of the track, by `away` (every stretch a thing lay put
 * away, api.js getThings) and `lead`: from the frame it was put away on until the frame it left its place. */
export const putAway = (away, k, f, lead) => away.some((span) => span[0] === k && lying(span, f, lead));

/** How many things lie put away at frame `f`: a thing lies in one stretch at a time. */
export const tidiedAt = (away, f, lead) => away.filter((span) => lying(span, f, lead)).length;

/** The room's score at frame `f`, as its legend shows it: each of its `things` (the summary's, in THINGS
 * order) with the points it scores and whether it lies put away, and the points of those that do. */
export function tally(things, away, f, lead) {
  const rows = things.map((thing, k) => ({ name: thing.name, points: thing.points, away: putAway(away, k, f, lead) }));
  return { rows, total: rows.reduce((sum, row) => sum + (row.away ? row.points : 0), 0) };
}

/**
 * The room's legend, to hang over its picture: a line a thing, in its own colour, with the points it
 * scores, ticked while it lies put away and unticked if it leaves its place, and under them the points
 * of those that do, the seed's score as it stands. `update(f)` shows frame `f` of a things track led in
 * by `lead` frames (`tally`).
 */
export function roomLegend(event, { away = [], lead = 0 } = {}) {
  const { things } = event.room;
  const root = document.createElement("aside");
  root.className = "room-legend";
  root.setAttribute("aria-label", "What each thing scores");
  const list = document.createElement("ol");
  const lines = things.map((thing) => {
    const line = document.createElement("li");
    const tick = Object.assign(document.createElement("span"), { className: "room-legend__tick", textContent: "✓" });
    tick.setAttribute("aria-hidden", "true");
    // A thing's colour is its last shape's, as the room paints it (thingModel).
    const swatch = document.createElement("i");
    swatch.style.background = `#${new Color().setRGB(...thing.shapes[thing.shapes.length - 1].rgba.slice(0, 3)).getHexString()}`;
    line.append(tick, swatch, Object.assign(document.createElement("span"), { textContent: thing.name }),
      Object.assign(document.createElement("b"), { textContent: String(thing.points) }));
    list.append(line);
    return line;
  });
  const total = document.createElement("b");
  const foot = Object.assign(document.createElement("p"), { className: "room-legend__total", textContent: "points" });
  foot.append(total);
  root.append(list, foot);

  let shown = null;
  function update(f) {
    const { rows, total: points } = tally(things, away, f, lead);
    const now = rows.map((row) => Number(row.away)).join("");
    if (now === shown) return;
    shown = now;
    rows.forEach((row, k) => lines[k].classList.toggle("away", row.away));
    total.textContent = String(points);
  }

  update(0);
  return { element: root, update };
}

/** A box of the room, painted `paint` (linear, as MJCF rgba is read; its alpha is the physics'):
 * every wall and place is boxes, as the physics has them. */
function box(half, paint) {
  return new Mesh(new BoxGeometry(2 * half[0], 2 * half[1], 2 * half[2]), flat(paint.slice(0, 3)));
}

// What each place is drawn as (tidy-models.js containerModel; the shoe bench, benchModel).
const CONTAINERS = { wastebasket: "bin", laundry: "basket", toybox: "toybox", tray: "lid", basket: "basket" };
// The furniture's finish: turned wood for a stand or a pencil holder, dark plastic for a dock.
const FINISH = { stand: { roughness: 0.6 }, cup: { roughness: 0.55 }, dock: { roughness: 0.35, color: [0.04, 0.045, 0.05] } };

/** A thing as what it is, in its body's frame: its model at the sizes of its physics shape. */
export function thingModel({ model, shapes }) {
  const [shape] = shapes;
  // A thing's colour is its last shape's: the sneaker's first is its white sole, its upper green.
  const rgb = shapes[shapes.length - 1].rgba.slice(0, 3);
  if (model === "ball") return ballModel(shape.size[0], rgb);
  if (model === "sock") return shapes.length > 1 ? crumpledSockModel(shapes, rgb) : rolledSockModel(shape.size[0], rgb);
  if (model === "pen") return penModel(shapes, rgb);
  if (model === "pencil") {
    // pencilModel lies along y, its eraser at +y: stood up along the box's z, the eraser on top.
    const pencil = pencilModel(2 * shape.size[2], shape.size[0], rgb);
    pencil.rotation.x = Math.PI / 2;
    const node = new Group();
    node.add(pencil);
    return node;
  }
  if (model === "phone") {
    const node = new Group();
    if (shape.size[2] < shape.size[0]) {
      // Lying flat, screen up: phoneModel's thickness (its x) onto the body's z, its height onto x.
      const [length, width, thick] = shape.size;
      const phone = phoneModel([thick, width, length], rgb);
      phone.rotation.y = -Math.PI / 2;
      node.add(phone);
      return node;
    }
    // Standing, its screen faces the duck, toward the body's -x (the body's x points the way the duck
    // reaches). A phone under 6 cm tall is a keypad phone (the Zanco tiny t1's kind), drawn with its keys.
    const phone = phoneModel(shape.size, rgb, { keypad: shape.size[2] < 0.03 });
    phone.rotation.z = Math.PI;
    node.add(phone);
    return node;
  }
  if (model === "sneaker") return sneakerModel({}, rgb);
  // Anything else as its shapes, MuJoCo's own primitives.
  const node = new Group();
  for (const { kind, size, pos, quat, rgba } of shapes) {
    const geometry = kind === "sphere" ? new SphereGeometry(size[0], 24, 16)
      : new BoxGeometry(2 * size[0], 2 * size[1], 2 * size[2]);
    const mesh = new Mesh(geometry, flat(rgba.slice(0, 3)));
    mesh.position.set(...pos);
    mesh.quaternion.set(quat[1], quat[2], quat[3], quat[0]);
    node.add(mesh);
  }
  return node;
}

/** A piece of furniture as its physics has it, geom for geom, in its finish; a footstool as a wooden one. */
function furnitureModel(piece) {
  if (piece.kind === "stool") {
    const top = piece.geoms.find((g) => g.name === "top");
    const legs = piece.geoms.filter((g) => g.name.startsWith("leg"));
    const stool = tableModel(piece.half, piece.height, 2 * top.size[2], piece.rgba.slice(0, 3), legs[0]?.size[0] ?? 0.012, 0.025);
    stool.position.set(piece.centre[0], piece.centre[1], 0);
    stool.quaternion.set(top.quat[1], top.quat[2], top.quat[3], top.quat[0]);
    stool.name = `furniture/${piece.name}`;
    return stool;
  }
  const finish = FINISH[piece.kind] ?? {};
  const material = new MeshStandardMaterial({ roughness: finish.roughness ?? 0.6 });
  material.color.setRGB(...(finish.color ?? piece.rgba.slice(0, 3)));
  const group = new Group();
  group.name = `furniture/${piece.name}`;
  for (const geom of piece.geoms) {
    let geometry;
    if (geom.kind === "sphere") geometry = new SphereGeometry(geom.size[0], 16, 12);
    else if (geom.kind === "cylinder") geometry = new CylinderGeometry(geom.size[0], geom.size[0], 2 * geom.size[1], 20).rotateX(Math.PI / 2);
    else geometry = new BoxGeometry(2 * geom.size[0], 2 * geom.size[1], 2 * geom.size[2]);
    const mesh = new Mesh(geometry, material);
    mesh.position.set(...geom.pos);
    mesh.quaternion.set(geom.quat[1], geom.quat[2], geom.quat[3], geom.quat[0]);
    group.add(mesh);
  }
  return group;
}

/**
 * The room for `event`, a room's summary: its group (to add to the scene), every thing's node in the
 * room's THINGS order, and `pose(track, f)`, which puts every thing where frame `f` of a things track
 * says and shows each place's plate ticked while its thing lies put away there (`away`, `putAway`).
 */
export function buildRoom(event, { away = null, lead = 0 } = {}) {
  const { places, things, furniture = [], marks = [] } = event.room;
  const group = new Group();
  group.name = "room";
  group.rotation.x = -Math.PI / 2;

  const [depth, width] = event.size_m;
  const floor = new Mesh(new PlaneGeometry(depth, width), flat(FLOOR));
  floor.name = "ground";
  floor.position.set(depth / 2 - event.back_m, 0, 0);
  const beyond = new Mesh(new PlaneGeometry(depth + 12, width + 12), flat(BEYOND));
  beyond.position.set(depth / 2 - event.back_m, 0, -0.01);
  const line = box([0.01, width / 2, 0.0006], LINE);
  line.position.set(START_LINE_X, 0, 0.0006);
  group.add(floor, beyond, line);
  for (const wall of event.walls) {
    const mesh = box(wall.half, WALL);
    mesh.position.set(...wall.pos);
    group.add(mesh);
  }

  /** One served box, painted its own colour or its owner's, where and as turned as the physics has it. */
  const placed = (part, paint) => {
    const mesh = box(part.half, part.rgba ?? paint);
    mesh.position.set(...part.pos);
    mesh.quaternion.set(part.quat[1], part.quat[2], part.quat[3], part.quat[0]);
    group.add(mesh);
    return mesh;
  };
  // The furniture the things wait on, and the paint on the floor: the sneaker's lane and its arrows.
  for (const piece of furniture) group.add(furnitureModel(piece));
  for (const mark of marks) placed(mark).name = `mark/${mark.name}`;

  const plates = [];
  for (const place of places) {
    // Its container: a bin, or the shoe bench the sneaker goes under.
    const container = place.model === "bench"
      ? benchModel(place.half, place.height, place.wall, place.rgba.slice(0, 3))
      : containerModel(CONTAINERS[place.model] ?? "bin", place.half, place.height, place.wall, place.rgba.slice(0, 3));
    container.position.set(place.centre[0], place.centre[1], 0);
    container.name = `place/${place.name}`;
    group.add(container);
    const what = things.find((thing) => thing.place === place.name);
    const hang = (text) => {
      const hung = nameplate(text, "#ffffff", "#08080c");
      hung.sprite.scale.set(PLATE_HEIGHT * hung.ratio, PLATE_HEIGHT, 1);
      // A sprite faces the camera whatever its parent's turn: it is placed in the room's frame.
      hung.sprite.position.set(place.centre[0], place.centre[1], place.height + PLATE_LIFT);
      group.add(hung.sprite);
      return hung;
    };
    const name = what ? what.name : place.name;
    plates.push({ open: hang(name), done: hang(`${name} ✓`), thing: things.indexOf(what) });
  }

  // The room takes the shadows of its duck and its things; the things cast their own below.
  group.traverse((node) => {
    if (node.isMesh) node.receiveShadow = true;
  });

  const nodes = things.map((thing) => {
    const node = thingModel(thing);
    node.name = `thing/${thing.name}`;
    node.traverse((child) => {
      if (child.isMesh) Object.assign(child, { castShadow: true, receiveShadow: true });
    });
    group.add(node);
    return node;
  });

  function pose(track, f) {
    if (track && track.length) {
      const frame = thingsAt(track, Math.max(0, Math.min(f, track.length / thingsWidth(nodes.length) - 1)), nodes.length);
      nodes.forEach((node, k) => {
        const at = k * POSE_WIDTH;
        node.position.set(frame[at], frame[at + 1], frame[at + 2]);
        node.quaternion.set(frame[at + 4], frame[at + 5], frame[at + 6], frame[at + 3]);
        node.visible = true;
      });
    } else {
      nodes.forEach((node) => { node.visible = false; });
    }
    for (const plate of plates) {
      const done = Boolean(away) && plate.thing >= 0 && putAway(away, plate.thing, f, lead);
      plate.open.sprite.visible = !done;
      plate.done.sprite.visible = done;
    }
  }

  function dispose() {
    group.traverse((node) => {
      node.geometry?.dispose();
      // A container's walls share one material six faces over, and a print paints its texture.
      for (const material of [node.material ?? []].flat()) {
        material.map?.dispose();
        material.dispose();
      }
    });
    for (const plate of plates) {
      plate.open.dispose();
      plate.done.dispose();
    }
  }

  pose(null, 0);
  return { group, nodes, pose, dispose };
}
