// a snowboard rig's deck on the duck, and a slalom's gates on the course.
// Both are drawn from the engine's own numbers (arena.snowboard.drawn_board, arena.manifest.Gates),
// served with the event, never recomputed here.
import {
  BoxGeometry,
  BufferAttribute,
  BufferGeometry,
  CylinderGeometry,
  ExtrudeGeometry,
  Group,
  Mesh,
  MeshStandardMaterial,
  Points,
  PointsMaterial,
  Shape,
  Vector3,
} from "three";
import { setMjcfQuat } from "./rig.js";

const POLES = [0xd8262e, 0x1d4fd8]; // slalom gates alternate red and blue
const POLE_HEIGHT = 0.22;
const POLE_RADIUS = 0.006;

const BASE_BLACK = 0x15171c;
const TOPSHEET = 0x1d6fd8;
const STRIPE = 0xff7a2f;
const BINDING = 0x202329;

/** A snowboard's outline in its own x-y plane: straight edges and rounded nose and tail. */
function boardShape(hx, hy) {
  const r = hy * 0.95; // nose and tail: nearly a half-round, as a twin-tip's
  const s = new Shape();
  s.moveTo(-hx + r, -hy);
  s.lineTo(hx - r, -hy);
  s.quadraticCurveTo(hx, -hy, hx, 0);
  s.quadraticCurveTo(hx, hy, hx - r, hy);
  s.lineTo(-hx + r, hy);
  s.quadraticCurveTo(-hx, hy, -hx, 0);
  s.quadraticCurveTo(-hx, -hy, -hx + r, -hy);
  return s;
}

/** Bend a board layer's geometry up at nose and tail: a rocker of `lift` at the tips. */
function rocker(geometry, hx, lift) {
  const at = geometry.attributes.position;
  const flatTo = hx * 0.55;
  for (let i = 0; i < at.count; i += 1) {
    const over = Math.max(0, Math.abs(at.getX(i)) - flatTo) / (hx - flatTo);
    at.setZ(i, at.getZ(i) + lift * over * over);
  }
  at.needsUpdate = true;
  geometry.computeVertexNormals();
  return geometry;
}

function layer(hx, hy, z0, depth, color, lift) {
  const geometry = new ExtrudeGeometry(boardShape(hx, hy), { depth, bevelEnabled: false, curveSegments: 10 });
  geometry.translate(0, 0, z0);
  return new Mesh(rocker(geometry, hx, lift), new MeshStandardMaterial({ color, roughness: 0.4, metalness: 0.05 }));
}

/** Hang a snowboard off its parent body (ankle_left) in a rig built by buildRigTree: rounded nose and
 * tail, a little rocker, a black base under a topsheet, a binding under each foot. The hidden wheels
 * the physics rides on are never drawn. */
export function attachBoard(rig, board) {
  const parent = rig.bodies.get(board.parent);
  if (!parent) return null;
  const group = new Group();
  group.name = "board";
  group.position.set(...board.pos);
  setMjcfQuat(group.quaternion, board.quat);
  const [hx, hy, hz] = board.half;
  const lift = 0.008;
  group.add(layer(hx, hy, -hz, hz * 0.7, BASE_BLACK, lift));
  group.add(layer(hx, hy, -hz + hz * 0.7, hz * 1.3, TOPSHEET, lift));
  // A stripe down the topsheet, the length of the flat.
  const stripe = new Mesh(new BoxGeometry(hx * 1.1, hy * 0.18, 0.0008),
    new MeshStandardMaterial({ color: STRIPE, roughness: 0.5 }));
  stripe.position.z = hz + 0.0004;
  group.add(stripe);
  const black = new MeshStandardMaterial({ color: BINDING, roughness: 0.6 });
  for (const [x, y] of board.bindings ?? []) {
    // Base plate under the foot, a highback at the heel edge (+y), two straps over the foot.
    const plate = new Mesh(new BoxGeometry(0.03, hy * 1.5, 0.003), black);
    plate.position.set(x, y, hz + 0.0015);
    const highback = new Mesh(new BoxGeometry(0.026, 0.004, 0.03), black);
    highback.position.set(x, y + hy * 0.72, hz + 0.017);
    highback.rotation.x = -0.25;
    group.add(plate, highback);
    for (const dy of [-0.3, 0.25]) {
      const strap = new Mesh(new BoxGeometry(0.034, 0.008, 0.004), black);
      strap.position.set(x, y + dy * hy, hz + 0.016);
      group.add(strap);
    }
  }
  group.traverse((node) => { if (node.isMesh) Object.assign(node, { castShadow: true, receiveShadow: true }); });
  parent.add(group);
  return group;
}

const SPRAY_MAX = 400;
const SPRAY_LIFE_S = 0.45;
const _here = new Vector3();
const _nose = new Vector3();
const _side = new Vector3();

/** Snow spray off the board's edge when it slides sideways or turns hard: a cloud of white points
 * flicked up and out from the low edge, falling back. Drawn from the replay alone (the board's
 * motion from frame to frame); it changes nothing the physics did. */
export function createSpray(scene, board) {
  const positions = new Float32Array(SPRAY_MAX * 3).fill(-1000);
  const velocity = new Float32Array(SPRAY_MAX * 3);
  const age = new Float32Array(SPRAY_MAX).fill(SPRAY_LIFE_S);
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  const points = new Points(geometry, new PointsMaterial({ color: 0xffffff, size: 0.012, transparent: true, opacity: 0.85 }));
  points.frustumCulled = false;
  scene.add(points);
  let last = null;
  let lastT = null;
  let next = 0;
  return {
    update(seconds) {
      board.updateWorldMatrix(true, false);
      board.getWorldPosition(_here);
      const dt = lastT === null ? 0 : seconds - lastT;
      lastT = seconds;
      if (!(dt > 0 && dt < 0.2) || last === null) {
        last = _here.clone();
        if (dt < 0) { age.fill(SPRAY_LIFE_S); positions.fill(-1000); geometry.attributes.position.needsUpdate = true; }
        return;
      }
      const vel = _here.clone().sub(last).divideScalar(dt);
      last.copy(_here);
      _nose.set(1, 0, 0).transformDirection(board.matrixWorld);
      _side.set(0, 1, 0).transformDirection(board.matrixWorld);
      const across = vel.dot(_side);
      const along = vel.dot(_nose);
      // A skid: the board moving across itself. More spray the harder it scrubs.
      const scrub = Math.abs(across);
      const emit = Math.min(30, Math.floor(scrub * 40 + Math.max(0, Math.abs(along) - 1.5) * 2));
      for (let n = 0; n < emit; n += 1) {
        const i = next; next = (next + 1) % SPRAY_MAX;
        const s = (Math.random() - 0.5) * 0.24;
        const edge = across > 0 ? 1 : -1; // the leading edge in the scrub throws the snow
        positions[3 * i] = _here.x + _nose.x * s + _side.x * 0.035 * edge;
        positions[3 * i + 1] = _here.y - 0.004;
        positions[3 * i + 2] = _here.z + _nose.z * s + _side.z * 0.035 * edge;
        velocity[3 * i] = vel.x * 0.4 + _side.x * edge * (0.4 + Math.random() * 0.5);
        velocity[3 * i + 1] = 0.5 + Math.random() * 0.6;
        velocity[3 * i + 2] = vel.z * 0.4 + _side.z * edge * (0.4 + Math.random() * 0.5);
        age[i] = 0;
      }
      for (let i = 0; i < SPRAY_MAX; i += 1) {
        if (age[i] >= SPRAY_LIFE_S) continue;
        age[i] += dt;
        velocity[3 * i + 1] -= 9.81 * dt;
        positions[3 * i] += velocity[3 * i] * dt;
        positions[3 * i + 1] += velocity[3 * i + 1] * dt;
        positions[3 * i + 2] += velocity[3 * i + 2] * dt;
        if (age[i] >= SPRAY_LIFE_S) positions[3 * i + 1] = -1000;
      }
      geometry.attributes.position.needsUpdate = true;
    },
    dispose() {
      scene.remove(points);
      geometry.dispose();
      points.material.dispose();
    },
  };
}

// A slalom (SL) turning pole: thin beside the rider (far thinner than a forearm) and about its height.
const SL_POLE_HEIGHT = 0.25;
const SL_POLE_RADIUS = 0.0025;
// A giant slalom turning panel (style "gs"): its banner's width, standing inside the turn.
const GS_PANEL_WIDTH = 0.06;

/** A slalom's gates on a course built by buildCourse, red and blue in turn: per gate per lane, one
 * thin turning pole (style "pole", at the window's inner edge, as the engine serves it), or two
 * poles and a banner across the window (style "panel"). */
export function buildGates(gates, laneOffsets) {
  const group = new Group();
  group.name = "gates";
  if (gates.style === "gs") {
    // Giant slalom's turning panel : two poles and a banner INSIDE the turn, the outer pole at the
    // window's inner edge (pole_y), so the duck rides around the panel on the outside, never under its banner.
    gates.x_m.forEach((x, k) => {
      const material = new MeshStandardMaterial({ color: POLES[k % 2], roughness: 0.5 });
      const inward = gates.y_m[k] > 0 ? -1 : 1; // toward the centre line
      const outer = gates.pole_y[k];
      const inner = outer + inward * GS_PANEL_WIDTH;
      for (const lane of laneOffsets) {
        for (const y of [outer, inner]) {
          // three.js z is minus MJCF y (rig.js turns the duck's Z-up frame into Y-up).
          const pole = new Mesh(new CylinderGeometry(POLE_RADIUS, POLE_RADIUS, POLE_HEIGHT, 12), material);
          pole.position.set(x, POLE_HEIGHT / 2, lane - y);
          pole.name = `gate-${k}-pole`;
          group.add(pole);
        }
        const flag = new Mesh(new BoxGeometry(0.004, 0.06, GS_PANEL_WIDTH), material);
        flag.position.set(x, POLE_HEIGHT - 0.04, lane - (outer + inner) / 2);
        flag.name = `gate-${k}-flag`;
        group.add(flag);
      }
    });
    return group;
  }
  if (gates.style === "pole") {
    gates.x_m.forEach((x, k) => {
      const material = new MeshStandardMaterial({ color: POLES[k % 2], roughness: 0.45 });
      for (const lane of laneOffsets) {
        const pole = new Mesh(new CylinderGeometry(SL_POLE_RADIUS, SL_POLE_RADIUS, SL_POLE_HEIGHT, 10), material);
        // three.js z is minus MJCF y (rig.js turns the duck's Z-up frame into Y-up).
        pole.position.set(x, SL_POLE_HEIGHT / 2, lane - gates.pole_y[k]);
        pole.name = `gate-${k}-pole`;
        group.add(pole);
      }
    });
    return group;
  }
  gates.x_m.forEach((x, k) => {
    const material = new MeshStandardMaterial({ color: POLES[k % 2], roughness: 0.5 });
    for (const lane of laneOffsets) {
      for (const edge of [-1, 1]) {
        // three.js z is minus MJCF y (rig.js turns the duck's Z-up frame into Y-up).
        const z = lane - (gates.y_m[k] + edge * gates.width_m / 2);
        const pole = new Mesh(new CylinderGeometry(POLE_RADIUS, POLE_RADIUS, POLE_HEIGHT, 12), material);
        pole.position.set(x, POLE_HEIGHT / 2, z);
        pole.name = `gate-${k}-pole`;
        group.add(pole);
      }
      const flag = new Mesh(new BoxGeometry(0.004, 0.06, gates.width_m), material);
      flag.position.set(x, POLE_HEIGHT - 0.04, lane - gates.y_m[k]);
      flag.name = `gate-${k}-flag`;
      group.add(flag);
    }
  });
  return group;
}


const FLAKES = 1500;

/** Falling snow over a downhill course: purely drawn, no physics. Every flake's place is a pure
 * function of the replay's clock (seeded, falling and drifting, wrapping in its box), so a clip
 * renders the same snow frame by frame as a page shows it. */
export function createSnowfall(scene, { length = 7, width = 4, height = 2.5, slopeDeg = 0 } = {}) {
  const positions = new Float32Array(FLAKES * 3);
  const seed = new Float32Array(FLAKES * 5);
  let state = 12345;
  const rand = () => { state = (state * 1664525 + 1013904223) % 4294967296; return state / 4294967296; };
  for (let i = 0; i < FLAKES * 5; i += 1) seed[i] = rand();
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  const points = new Points(geometry, new PointsMaterial({
    color: 0xffffff, size: 0.011, transparent: true, opacity: 0.85, depthWrite: false,
  }));
  points.frustumCulled = false;
  points.name = "snowfall";
  scene.add(points);
  const tilt = Math.tan((slopeDeg * Math.PI) / 180); // the ground falls away along x; so does the box
  const x0 = -1.5;
  const span = length + 3;
  return {
    update(seconds) {
      for (let i = 0; i < FLAKES; i += 1) {
        const [a, b, c, speed, sway] = seed.subarray(i * 5, i * 5 + 5);
        const fall = 0.25 + 0.35 * speed; // m/s, light snow
        const x = x0 + a * span + 0.08 * Math.sin(seconds * (0.6 + sway) + c * 6.28);
        const yTop = height + x * tilt;
        const y = yTop - ((b * height + fall * seconds) % height);
        positions[3 * i] = x;
        positions[3 * i + 1] = y;
        positions[3 * i + 2] = (c - 0.5) * width + 0.06 * Math.cos(seconds * (0.5 + sway) + a * 6.28);
      }
      geometry.attributes.position.needsUpdate = true;
    },
    dispose() {
      scene.remove(points);
      geometry.dispose();
      points.material.dispose();
    },
  };
}

