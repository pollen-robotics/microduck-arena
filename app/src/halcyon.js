// Halcyon Peak, the made-up resort a downhill course races on.
//
// A downhill course has a slope to it, a finish worth the name and a mountain behind it; a flat white plain is not a race.
//
// Drawn only: the course, its slope and its gates are the event's, untouched. Around them stands the mountain
// the same skyline, low Long Meadow on the
// left and the twin summit on the right, in the resort's kingfisher teal and orange. Trees stand upright on the
// tilted snow, so the fall line reads; the finish is an arch over the line with a timing hut beside it, as a World Cup finish
// is drawn. `flight` is the helicopter that opens a clip: from across
// the valley toward the peak, then down onto the start, ending on the chase.
//
// Frame: three.js world, x down the course, y up, z across (= -MJCF y). The course group is rotated about z
// by the slope, so the snow under course x stands at height x * sin(slope), and world X = x * cos(slope).
import {
  BoxGeometry,
  CanvasTexture,
  Color,
  ConeGeometry,
  CylinderGeometry,
  Float32BufferAttribute,
  Fog,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
  Vector3,
} from "three";

export const TEAL = 0x0b6e79; // the resort's kingfisher teal (halcyon-peak, --o-accent)
export const ORANGE = 0xe8743b; // and its kingfisher orange (--o-mark)
const SNOW = new Color(0xf4f7fb);
const SHADE = new Color(0xdfe7ee);
const ROCK = new Color(0x5d6670);
const PINE = 0x24503f;
const HUT = 0x2b2f36; // the timing hut
const SKY = 0xb8dce7;
const NET_OUT = 0.3; // the race netting stands this far outside the course's edge

// The skyline of the Halcyon Peak pages, as drawn there (viewBox 400 x 132, y down): base 112, summit 20.
const SKYLINE = [
  [0, 112], [30, 108], [52, 100], [74, 92], [98, 86], [116, 74], [134, 68], [148, 56], [160, 60], [176, 44],
  [190, 36], [204, 30], [214, 22], [222, 26], [232, 20], [244, 30], [256, 36], [266, 46], [278, 50], [290, 48],
  [304, 42], [318, 50], [336, 66], [356, 82], [378, 96], [400, 104],
];
// Where the course sits on that skyline: Long Meadow, low on the left (the pages' zone 3 is at x 40).
const MEADOW_X = 62;
const METRES_PER_UNIT = 1.0; // across the skyline
const RIDGE_BACK = 170; // the ridge stands this far uphill of the start
const RIDGE_LOW = 18; // metres over the start at the skyline's base
const RIDGE_RISE = 120; // more at the summit

/** 0 at the skyline's base, 1 at the summit, at skyline x `u` (0 to 400). */
function skyline(u) {
  const x = Math.min(400, Math.max(0, u));
  for (let i = 1; i < SKYLINE.length; i += 1) {
    const [x1, y1] = SKYLINE[i];
    if (x <= x1) {
      const [x0, y0] = SKYLINE[i - 1];
      const y = y0 + ((y1 - y0) * (x - x0)) / (x1 - x0 || 1);
      return (112 - y) / 92;
    }
  }
  return (112 - 104) / 92;
}

/** The skyline x seen at world z. Seen from the valley (looking up the course, toward -x), screen right
 * is -z, so the skyline runs from +z on the left to -z on the right. */
const skylineAt = (z) => MEADOW_X - z / METRES_PER_UNIT;

const smooth = (a, b, v) => {
  const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

/** The mountain's height at world (x, z), for a course `length` long falling at `slope` radians. */
export function terrainHeight(x, z, length, slope) {
  const t = Math.tan(slope);
  const plane = x * t - 0.012; // just under the course's own snow
  const across = Math.abs(z);
  // The run: flat across under the course, banking up toward the trees on both sides.
  const bank = smooth(1.2, 14, across) * (across - 1.2) * 0.22;
  // Uphill of the start the mountain climbs to its ridge, steeper as it goes.
  const up = Math.min(1, Math.max(0, (-x - 2) / (RIDGE_BACK - 2)));
  const ridge = RIDGE_BACK * -t + RIDGE_LOW + RIDGE_RISE * skyline(skylineAt(z));
  let h = plane + bank;
  if (x < -2) h += (ridge - (plane + bank)) * up ** 1.8;
  if (x < -RIDGE_BACK) h = ridge - (-x - RIDGE_BACK) * 0.9;
  // Below the finish the run eases out, then the valley falls away.
  const out = length + 2;
  if (x > out) h += smooth(out, out + 40, x) * (x - out) * -0.3;
  return h;
}

function terrain(length, slope) {
  const X0 = -280, X1 = 180, Z0 = -360, Z1 = 140;
  const nx = 230, nz = 250;
  const geometry = new PlaneGeometry(X1 - X0, Z1 - Z0, nx, nz);
  geometry.rotateX(-Math.PI / 2); // lay it in x-z; PlaneGeometry's y becomes -z
  geometry.translate((X0 + X1) / 2, 0, (Z0 + Z1) / 2);
  const position = geometry.attributes.position;
  for (let i = 0; i < position.count; i += 1) {
    position.setY(i, terrainHeight(position.getX(i), position.getZ(i), length, slope));
  }
  geometry.computeVertexNormals();
  const normal = geometry.attributes.normal;
  const colors = new Float32Array(position.count * 3);
  const c = new Color();
  for (let i = 0; i < position.count; i += 1) {
    const ny = normal.getY(i);
    // Snow holds to about 40 degrees; steeper faces show rock, as the pages' North Chutes do.
    c.copy(SNOW).lerp(SHADE, smooth(0.97, 0.86, ny)).lerp(ROCK, smooth(0.78, 0.66, ny));
    colors.set([c.r, c.g, c.b], i * 3);
  }
  geometry.setAttribute("color", new Float32BufferAttribute(colors, 3));
  const mesh = new Mesh(geometry, new MeshStandardMaterial({ vertexColors: true, roughness: 0.92, flatShading: true }));
  mesh.name = "halcyon-terrain";
  mesh.receiveShadow = true;
  return mesh;
}

/** The far side of the valley, behind the finish: pale ranges in the fog. */
function range() {
  const group = new Group();
  group.name = "halcyon-range";
  const material = new MeshStandardMaterial({ color: 0x7f93a8, roughness: 1, flatShading: true });
  const peaks = [[420, -40, 120, 160], [470, 90, 150, 210], [400, 210, 90, 140], [520, -200, 170, 230], [450, -330, 110, 170], [560, 300, 140, 220]];
  for (const [x, z, h, r] of peaks) {
    const cone = new Mesh(new ConeGeometry(r, h, 7), material);
    cone.position.set(x, h / 2 - 40, z);
    cone.rotation.y = (x + z) * 0.01;
    group.add(cone);
  }
  return group;
}

/** Pines on the mountain, below the tree line, never on the run. Seeded, so every render is the same. */
function forest(length, slope) {
  let state = 9001;
  const rand = () => { state = (state * 1664525 + 1013904223) % 4294967296; return state / 4294967296; };
  const spots = [];
  // Close to the run, where the race camera sees them, then thinning out over the mountain.
  for (let i = 0; i < 900; i += 1) {
    const near = i < 260;
    const x = near ? -6 + rand() * (length + 30) : -150 + rand() * 320;
    const side = rand() < 0.5 ? -1 : 1;
    const z = near ? side * (2.4 + rand() ** 1.6 * 22) : -330 + rand() * 460;
    if (Math.abs(z) < 2.4 + (x > -8 && x < length + 40 ? 0.6 : 0)) continue;
    // Below the finish the fall line stays open, so the race camera sees the run drop into the valley.
    if (x > length && Math.abs(z) < 3 + (x - length) * 0.5) continue;
    const y = terrainHeight(x, z, length, slope);
    if (y > 70) continue; // the tree line
    const tall = near ? 0.9 + rand() * 1.8 : 4 + rand() * 6;
    spots.push([x, y, z, tall]);
  }
  const cone = new ConeGeometry(0.32, 1, 7);
  cone.translate(0, 0.62, 0);
  const trees = new InstancedMesh(cone, new MeshStandardMaterial({ color: PINE, roughness: 0.9, flatShading: true }), spots.length);
  const m = new Matrix4();
  spots.forEach(([x, y, z, tall], i) => {
    m.makeScale(tall, tall, tall).setPosition(x, y, z);
    trees.setMatrixAt(i, m);
  });
  trees.name = "halcyon-pines";
  return trees;
}

/** A painted board: `lines` of [text, px, weight] in white on `ground`, `w` by `h` metres. */
function board(lines, ground, w, h) {
  const px = 256;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round((px * w) / h);
  canvas.height = px;
  const paper = canvas.getContext("2d");
  paper.fillStyle = `#${new Color(ground).getHexString()}`;
  paper.fillRect(0, 0, canvas.width, canvas.height);
  paper.fillStyle = "#ffffff";
  paper.textAlign = "center";
  paper.textBaseline = "middle";
  const total = lines.reduce((sum, [, size]) => sum + size * 1.15, 0);
  let y = (canvas.height - total) / 2;
  for (const [text, size, weight] of lines) {
    paper.font = `${weight} ${size}px Archivo, "Archivo Narrow", "Helvetica Neue", Arial, sans-serif`;
    if ("letterSpacing" in paper) paper.letterSpacing = `${Math.round(size * 0.12)}px`;
    paper.fillText(text, canvas.width / 2, y + (size * 1.15) / 2);
    y += size * 1.15;
  }
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = 8;
  const face = new Mesh(new PlaneGeometry(w, h), new MeshBasicMaterial({ map, toneMapped: false }));
  return face;
}

/** Course point (x along it, z across, lift over the snow) in the world. */
function onCourse(x, z, lift, slope) {
  return new Vector3(x * Math.cos(slope) - lift * Math.sin(slope), x * Math.sin(slope) + lift * Math.cos(slope), z);
}

/** The finish: an arch over the line, posts and a banner, in the resort's
 * colours, and a timing hut beside it. Posts plumb, as a real arch stands on a slope. */
function finishArch(length, span, slope) {
  const group = new Group();
  group.name = "halcyon-finish";
  const half = span / 2 + NET_OUT;
  const tall = 0.5;
  const foot = onCourse(length, 0, 0, slope);
  const post = new MeshStandardMaterial({ color: ORANGE, roughness: 0.6 });
  for (const side of [-1, 1]) {
    const pole = new Mesh(new BoxGeometry(0.045, tall, 0.045), post);
    pole.position.set(foot.x, foot.y + tall / 2 - 0.02, side * half);
    pole.castShadow = true;
    group.add(pole);
  }
  const banner = new Mesh(new BoxGeometry(0.02, 0.15, 2 * half + 0.05), new MeshStandardMaterial({ color: TEAL, roughness: 0.7 }));
  banner.position.set(foot.x, foot.y + tall - 0.06, 0);
  banner.castShadow = true;
  group.add(banner);
  // The words face up the course, where the racer and the camera come from.
  const words = board([["FINISH", 120, 800], ["HALCYON PEAK", 46, 600]], TEAL, 2 * half - 0.04, 0.14);
  words.rotation.y = -Math.PI / 2;
  words.position.set(foot.x - 0.0111, foot.y + tall - 0.06, 0);
  group.add(words);
  const back = words.clone();
  back.rotation.y = Math.PI / 2;
  back.position.x = foot.x + 0.0111;
  group.add(back);
  // The timing hut, past the line on the left as the racer sees it.
  const hutAt = onCourse(length + 0.35, 0, 0, slope);
  const hut = new Mesh(new BoxGeometry(0.34, 0.26, 0.26), new MeshStandardMaterial({ color: HUT, roughness: 0.8 }));
  hut.position.set(hutAt.x, hutAt.y + 0.13, -(half + 0.4));
  hut.castShadow = true;
  group.add(hut);
  const roof = new Mesh(new BoxGeometry(0.4, 0.03, 0.32), new MeshStandardMaterial({ color: ORANGE, roughness: 0.6 }));
  roof.position.set(hutAt.x, hutAt.y + 0.275, -(half + 0.4));
  group.add(roof);
  const clockFace = board([["00:08.45", 70, 700]], 0x111317, 0.2, 0.07);
  clockFace.rotation.y = -Math.PI / 2;
  clockFace.position.set(hutAt.x - 0.171, hutAt.y + 0.17, -(half + 0.4));
  group.add(clockFace);
  return { group, clockFace };
}

/** The start: a teal hut beside the line with the resort's name, and the race netting down both sides. */
function startAndNetting(length, span, slope) {
  const group = new Group();
  group.name = "halcyon-start";
  const at = onCourse(-0.2, 0, 0, slope);
  const z = span / 2 + 0.95;
  const hut = new Mesh(new BoxGeometry(0.5, 0.42, 0.46), new MeshStandardMaterial({ color: TEAL, roughness: 0.75 }));
  hut.position.set(at.x, at.y + 0.21, z);
  hut.castShadow = true;
  group.add(hut);
  const roof = new Mesh(new BoxGeometry(0.58, 0.04, 0.54), new MeshStandardMaterial({ color: ORANGE, roughness: 0.6 }));
  roof.position.set(at.x, at.y + 0.44, z);
  group.add(roof);
  const sign = board([["HALCYON PEAK", 64, 800], ["LONG MEADOW · START", 34, 600]], TEAL, 0.44, 0.13);
  sign.rotation.y = Math.PI; // faces -z, toward the run
  sign.position.set(at.x, at.y + 0.3, z - 0.231);
  group.add(sign);
  // Race netting: low orange fences just outside the course, start to finish, lying with the slope.
  const net = new MeshStandardMaterial({ color: ORANGE, roughness: 0.8, transparent: true, opacity: 0.7 });
  const run = length + 0.9;
  for (const side of [-1, 1]) {
    const fence = new Mesh(new BoxGeometry(run, 0.045, 0.004), net);
    const mid = onCourse(length / 2, 0, 0.0225, slope);
    fence.position.set(mid.x, mid.y, side * (span / 2 + NET_OUT));
    fence.rotation.z = slope;
    group.add(fence);
  }
  return group;
}

/** Where the helicopter is `u` of the way into its flight (0 to 1), ending on `chase` ({position, target}).
 * From across the valley, high, looking at the peak; closing in on the mountain; then down over the start
 * and round onto the chase. Pure, so it is testable. */
export function flightPose(chase, u, length, slope) {
  const ease = (v) => v * v * (3 - 2 * v);
  const s = ease(Math.min(1, Math.max(0, u)));
  const summitZ = MEADOW_X * METRES_PER_UNIT - 226 * METRES_PER_UNIT; // the twin summit, skyline x ~226
  const summit = [-RIDGE_BACK, terrainHeight(-RIDGE_BACK + 1, summitZ, length, slope), summitZ];
  const c = chase.position;
  // A cubic Bezier for the helicopter: far out over the valley, in toward the mountain, over the start, the chase.
  const P = [
    [260, 95, 150],
    [90, 55, 45],
    [-10, 5, 0],
    c,
  ];
  const k = [(1 - s) ** 3, 3 * (1 - s) ** 2 * s, 3 * (1 - s) * s ** 2, s ** 3];
  const position = [0, 1, 2].map((a) => P.reduce((sum, p, i) => sum + k[i] * p[a], 0));
  // It looks at the summit, then lets its eye fall onto the start, then onto the chase's target.
  const look = (a, b, v) => a.map((x, i) => x + (b[i] - x) * v);
  const run = [length / 2, (length / 2) * Math.tan(slope), 0];
  const toRun = smooth(0.25, 0.7, s);
  const toChase = smooth(0.8, 1, s);
  const target = look(look(summit, run, toRun), chase.target, toChase);
  return { position, target };
}

/**
 * Halcyon Peak around a downhill course: the stand-in for a hall (viewer.js `gym`), with its group, dispose
 * and the helicopter `flight`. `length` and `span` are the course's; `slopeDeg` its slope (negative is down).
 */
export function buildHalcyon(scene, camera, { length, span, slopeDeg }) {
  const slope = (slopeDeg * Math.PI) / 180;
  const group = new Group();
  group.name = "halcyon-peak";
  group.add(terrain(length, slope));
  group.add(range());
  group.add(forest(length, slope));
  const finish = finishArch(length, span, slope);
  group.add(finish.group);
  group.add(startAndNetting(length, span, slope));
  const before = { fog: scene.fog, near: camera.near, far: camera.far };
  scene.fog = new Fog(SKY, 60, 900);
  // The mountain stands hundreds of metres off; the hall's camera sees 100. In the air the near plane
  // steps out too, so the far snow does not flicker through the run's own (12 mm apart).
  const lens = (near) => {
    if (camera.near === near && camera.far === 1500) return;
    camera.near = near;
    camera.far = 1500;
    camera.updateProjectionMatrix();
  };
  lens(before.near);
  return {
    group,
    flight(chase, u) {
      lens(u < 1 ? 0.3 : before.near);
      return u >= 1 ? chase : flightPose(chase, u, length, slope);
    },
    dispose() {
      scene.fog = before.fog;
      camera.near = before.near;
      camera.far = before.far;
      camera.updateProjectionMatrix();
      group.removeFromParent();
      group.traverse((one) => {
        one.geometry?.dispose();
        one.material?.map?.dispose();
        one.material?.dispose();
      });
    },
  };
}
