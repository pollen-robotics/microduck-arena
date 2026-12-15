// Tidy Up's things, places and furniture as the eye should read them: a superball, a crumpled sock, a
// ballpoint pen, a smartphone and a child's sneaker; a wastebasket, a laundry basket, a toy box, a
// phone basket, a hall's shoe bench and a footstool. Built from three.js primitives and canvas
// textures, in a body's own MJCF frame (z up, metres), on the same footprint as the physics' shapes
// (arena/tidy.py), so what is drawn is what collides. Where no canvas is to be had (the tests' node),
// the textures are left out and the shapes stay.

import {
  BoxGeometry,
  CanvasTexture,
  CatmullRomCurve3,
  Color,
  ConeGeometry,
  CylinderGeometry,
  ExtrudeGeometry,
  Group,
  LatheGeometry,
  Mesh,
  MeshStandardMaterial,
  RepeatWrapping,
  Shape,
  SphereGeometry,
  SRGBColorSpace,
  TorusGeometry,
  TubeGeometry,
  Vector2,
  Vector3,
} from "three";

/** A linear rgb triple (as MJCF rgba and the served room are) as a CSS sRGB colour. */
const hex = (rgb) => `#${new Color().setRGB(...rgb.map((v) => Math.min(1, Math.max(0, v)))).getHexString()}`;

/** A canvas texture drawn by `draw(ctx, w, h)`, repeated `repeat` times; null without a 2d canvas. */
export function canvasTexture(w, h, draw, repeat = [1, 1]) {
  if (typeof document === "undefined") return null;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext?.("2d");
  if (!ctx) return null;
  draw(ctx, w, h);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = texture.wrapT = RepeatWrapping;
  texture.repeat.set(...repeat);
  texture.anisotropy = 4;
  return texture;
}

function material(color, { roughness = 0.7, metalness = 0, map = null, ...rest } = {}) {
  return new MeshStandardMaterial({ color: typeof color === "string" ? color : hex(color), roughness, metalness, map, ...rest });
}

function mesh(geometry, mat, at = [0, 0, 0]) {
  const m = new Mesh(geometry, mat);
  m.position.set(...at);
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}

/** A rounded rectangle, w by h, corner radius r, centred. */
function roundedRect(w, h, r) {
  const s = new Shape();
  const x = -w / 2, y = -h / 2;
  s.moveTo(x + r, y);
  s.lineTo(x + w - r, y);
  s.absarc(x + w - r, y + r, r, -Math.PI / 2, 0, false);
  s.lineTo(x + w, y + h - r);
  s.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2, false);
  s.lineTo(x + r, y + h);
  s.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI, false);
  s.lineTo(x, y + r);
  s.absarc(x + r, y + r, r, Math.PI, 1.5 * Math.PI, false);
  return s;
}

/** A slab of a rounded rectangle, w by h, `depth` thick along z, its edges rounded by `bevel`, centred. */
function roundedSlab(w, h, depth, r, bevel) {
  const g = new ExtrudeGeometry(roundedRect(w - 2 * bevel, h - 2 * bevel, Math.max(0.0005, r - bevel)), {
    depth: depth - 2 * bevel, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 3,
    curveSegments: 10,
  });
  g.translate(0, 0, -(depth - 2 * bevel) / 2);
  return g;
}

// ---- the things ---------------------------------------------------------------------------------

/** A 22 mm superball: a glossy marbled swirl of its colour, white and a deeper shade. */
export function ballModel(radius, rgb) {
  const base = hex(rgb);
  const deep = hex(rgb.map((v) => v * 0.62));
  const map = canvasTexture(256, 128, (ctx, w, h) => {
    ctx.fillStyle = base;
    ctx.fillRect(0, 0, w, h);
    for (const [colour, phase, amp, width] of [["#ffffff", 0.3, 18, 9], [deep, 1.7, 26, 14], ["#ffffff", 3.1, 12, 6], [deep, 4.4, 20, 8]]) {
      ctx.strokeStyle = colour;
      ctx.lineWidth = width;
      ctx.beginPath();
      for (let x = 0; x <= w; x += 4) {
        const y = h / 2 + amp * Math.sin((x / w) * 4 * Math.PI + phase) + (phase - 2.2) * 14;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  });
  const group = new Group();
  group.add(mesh(new SphereGeometry(radius, 40, 28), material(base, { roughness: 0.18, map, metalness: 0.05 })));
  return group;
}

/** A child's sock's knit, `repeat`ed: stripes and rows of stocking stitch; and its ribbed cuff's. */
function sockKnit(rgb, repeat = [3, 2]) {
  const base = hex(rgb);
  const light = hex(rgb.map((v) => 0.55 + 0.45 * v));
  const knit = canvasTexture(128, 128, (ctx, w, h) => {
    ctx.fillStyle = base;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "rgba(255,255,255,0.55)";  // a child's sock's stripes
    for (let y = 0; y < h; y += 32) ctx.fillRect(0, y, w, 9);
    ctx.strokeStyle = "rgba(0,0,0,0.18)";
    ctx.lineWidth = 2;
    for (let y = 0; y < h; y += 8) {
      for (let x = 0; x < w; x += 8) {  // a stocking stitch: rows of little Vs
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(x + 4, y + 7);
        ctx.lineTo(x + 8, y);
        ctx.stroke();
      }
    }
  }, [3, 2]);
  const rib = canvasTexture(64, 16, (ctx, w, h) => {
    ctx.fillStyle = light;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "rgba(0,0,0,0.16)";
    for (let x = 0; x < w; x += 6) ctx.fillRect(x, 0, 2, h);
  }, [8, 1]);
  return { base, light, knit, rib };
}

/** A child's sock rolled into a ball: a knit bundle, its ribbed cuff folded over it and its heel showing. */
export function rolledSockModel(radius, rgb) {
  const { base, light, knit, rib } = sockKnit(rgb);
  const group = new Group();
  const body = mesh(new SphereGeometry(radius * 0.96, 32, 24), material(base, { roughness: 0.95, map: knit }));
  body.scale.set(1.08, 1.0, 0.92);
  group.add(body);
  // The cuff turned back over the bundle, as a pair is rolled: a ribbed band wrapped round half of
  // it, its folded edge a thicker roll.
  const band = new SphereGeometry(radius * 1.04, 36, 18, 0, 2 * Math.PI, 0, 0.56 * Math.PI);
  band.rotateZ(-Math.PI / 2);  // the cap's pole (its +y) onto +x
  const cuff = mesh(band, material(light, { roughness: 0.95, map: rib, side: 2 }));
  cuff.scale.set(1.0, 1.0, 0.92);
  group.add(cuff);
  const fold = mesh(new TorusGeometry(radius * 1.02, radius * 0.11, 10, 40), material(light, { roughness: 0.95 }));
  fold.rotation.y = Math.PI / 2;
  fold.position.x = -radius * 0.19;
  fold.scale.set(1.0, 1.0, 0.92);
  group.add(fold);
  // The heel, a darker reinforced patch bulging from the roll.
  const heel = mesh(new SphereGeometry(radius * 0.42, 18, 12), material(hex(rgb.map((v) => v * 0.55)), { roughness: 0.95 }));
  heel.scale.set(0.7, 1.0, 0.8);
  heel.position.set(-radius * 0.5, -radius * 0.55, radius * 0.3);
  group.add(heel);
  return group;
}

/** A child's sock dropped in a heap, as `shapes` (arena/tidy.py SOCK_SHAPES) lay it: its foot lying flat,
 * soft and knitted, the darker heel turned up on it, and its leg folded over into a ridge, the ribbed
 * cuff along its crest, standing across the sock's y. */
export function crumpledSockModel(shapes, rgb) {
  const { base, light, knit, rib } = sockKnit(rgb, [2, 2]);
  const [foot, heel, leg, fold] = shapes;
  const group = new Group();
  const soft = material(base, { roughness: 0.97, map: knit });
  // The foot: a soft cushion on the floor, its edges rolled.
  const [fx, fy, fz] = foot.size;
  const pad = mesh(roundedSlab(2 * fx, 2 * fy, 2 * fz, Math.min(fx, fy) * 0.8, fz * 0.9), soft, foot.pos);
  group.add(pad);
  const toe = mesh(new SphereGeometry(fy * 0.95, 20, 14), soft, [foot.pos[0] + fx * 0.75, 0, fz * 0.95]);
  toe.scale.set(0.75, 1.0, 0.45);
  group.add(toe);
  // The heel, a reinforced patch bulging up.
  const h = mesh(new SphereGeometry(1, 18, 12), material(hex(rgb.map((v) => v * 0.55)), { roughness: 0.97 }), heel.pos);
  h.scale.set(...heel.size);
  group.add(h);
  // The leg folded over: two layers of knit standing up from the foot, a little wavy, the cuff's ribbed
  // roll along the crest.
  const [lx, ly, lz] = leg.size;
  const wall = new BoxGeometry(2 * lx, 2 * ly, 2 * lz, 1, 12, 6);
  const at = wall.attributes.position;
  for (let i = 0; i < at.count; i += 1) {
    const y = at.getY(i), z = at.getZ(i);
    at.setX(i, at.getX(i) + 0.0018 * Math.sin(y * 140) * (0.5 + z / (2 * lz)));
  }
  wall.computeVertexNormals();
  group.add(mesh(wall, soft, leg.pos));
  const crest = mesh(new CylinderGeometry(fold.size[0] * 1.15, fold.size[0] * 1.15, 2 * fold.size[1] + 2 * fold.size[0], 24),
    material(light, { roughness: 0.95, map: rib }), fold.pos);
  group.add(crest);  // a cylinder lies along y already: the ridge's own axis
  return group;
}

/** A ballpoint pen the shape of a BIC Cristal lying along x, as `shapes` (arena/tidy.py PEN_SHAPES) have
 * it: a clear hexagonal barrel with its ink tube, a white tip with its ball, and a cap of the pen's colour
 * with its clip standing up (+z). */
export function penModel(shapes, rgb) {
  const [barrel, tip, cap, clip] = shapes;
  const group = new Group();
  const alongX = (g) => g.rotateZ(Math.PI / 2);  // a cylinder's y onto x
  const clear = material("#d9e4ee", { roughness: 0.08, metalness: 0.0, transparent: true, opacity: 0.55 });
  group.add(mesh(alongX(new CylinderGeometry(barrel.size[0], barrel.size[0], 2 * barrel.size[1], 6)), clear, barrel.pos));
  const ink = mesh(alongX(new CylinderGeometry(0.0013, 0.0013, 2 * barrel.size[1] * 0.96, 12)), material(hex(rgb), { roughness: 0.3 }), barrel.pos);
  group.add(ink);
  const nib = mesh(alongX(new ConeGeometry(barrel.size[0] * 0.85, 2 * (tip.size[1] + tip.size[0]), 16)), material("#f2f2ee", { roughness: 0.4 }), tip.pos);
  group.add(nib);  // a cone's point is its +y, turned onto -x: the writing end
  const ball = mesh(new SphereGeometry(0.0006, 8, 6), material("#b9bec6", { metalness: 0.9, roughness: 0.2 }), [tip.pos[0] - tip.size[1] - tip.size[0] - 0.0004, 0, 0]);
  group.add(ball);
  const colour = material(hex(rgb), { roughness: 0.35 });
  group.add(mesh(alongX(new CylinderGeometry(cap.size[0], cap.size[0], 2 * cap.size[1], 20)), colour, cap.pos));
  const end = mesh(alongX(new CylinderGeometry(cap.size[0] * 0.7, cap.size[0] * 0.7, 0.003, 16)), colour, [cap.pos[0] + cap.size[1] + 0.0015, 0, 0]);
  group.add(end);
  group.add(mesh(new BoxGeometry(2 * clip.size[0], 2 * clip.size[1], 2 * clip.size[2]), colour, clip.pos));
  return group;
}

/** A worn pencil, `length` long along y: a painted hexagon, its sharpened wood and lead at -y, its
 * metal ferrule and eraser at +y. */
export function pencilModel(length, radius, rgb) {
  const group = new Group();
  const tip = 0.009, ferrule = 0.005, eraser = 0.004;
  const shaft = length - tip - ferrule - eraser;
  const lettering = canvasTexture(128, 32, (ctx, w, h) => {
    ctx.fillStyle = hex(rgb);
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "rgba(255,215,80,0.9)";
    ctx.font = "bold 18px sans-serif";
    ctx.fillText("HB  2", 10, 23);
  });
  const body = mesh(new CylinderGeometry(radius, radius, shaft, 6), material(hex(rgb), { roughness: 0.45, map: lettering }));
  const y0 = -length / 2 + tip;
  body.position.y = y0 + shaft / 2;
  group.add(body);
  const wood = mesh(new ConeGeometry(radius, tip, 6), material("#e7c48f", { roughness: 0.9 }));
  wood.rotation.z = Math.PI;
  wood.position.y = y0 - tip / 2;
  group.add(wood);
  const lead = mesh(new ConeGeometry(radius * 0.3, tip * 0.3, 12), material("#2b2b30", { roughness: 0.4, metalness: 0.3 }));
  lead.rotation.z = Math.PI;
  lead.position.y = -length / 2 + tip * 0.15;
  group.add(lead);
  const band = mesh(new CylinderGeometry(radius * 1.04, radius * 1.04, ferrule, 20), material("#c9ccd2", { roughness: 0.3, metalness: 0.85 }));
  band.position.y = y0 + shaft + ferrule / 2;
  group.add(band);
  const rubber = mesh(new CylinderGeometry(radius * 0.97, radius * 0.97, eraser, 20), material("#ef8fa0", { roughness: 0.85 }));
  rubber.position.y = y0 + shaft + ferrule + eraser / 2;
  group.add(rubber);
  return group;
}

/** A small phone, its screen facing +x, `half` its box's half sizes (thick, wide, tall): a rounded
 * case of its colour, a glossy black screen in a bezel, a camera, side buttons. A `keypad` phone (the
 * Zanco tiny t1's kind) has its screen in the top half and a keypad of twelve keys and a navigation
 * ring below it. */
export function phoneModel(half, rgb, { keypad = false } = {}) {
  const [t, w, h] = half.map((v) => 2 * v);
  const group = new Group();
  // A slab lies in x (wide) and y (tall), z its thickness: turned so its thickness runs along x, its
  // width along y and its height along z.
  const upright = (g) => g.rotateX(Math.PI / 2).rotateZ(Math.PI / 2);
  const caseGeom = upright(roundedSlab(w, h, t, Math.min(0.0065, w / 4), Math.min(0.0012, t / 3)));
  group.add(mesh(caseGeom, material(hex(rgb), { roughness: 0.45 })));
  if (keypad) {
    keypadFace(group, t, w, h);
    return group;
  }
  const glass = upright(roundedSlab(w - 0.004, h - 0.006, 0.0006, 0.005, 0));
  const screen = mesh(glass, material("#07080d", { roughness: 0.08, metalness: 0.4 }));
  screen.position.x = t / 2 + 0.0002;
  group.add(screen);
  const wallpaper = canvasTexture(64, 128, (ctx, cw, ch) => {
    const gradient = ctx.createLinearGradient(0, 0, cw, ch);
    gradient.addColorStop(0, "#1d2a5a");
    gradient.addColorStop(1, "#5b2a6e");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, cw, ch);
    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.font = "bold 16px sans-serif";
    ctx.fillText("9:41", 14, 30);
    for (let i = 0; i < 3; i += 1) for (let j = 0; j < 4; j += 1) {
      ctx.fillStyle = ["#e9a23b", "#3bb3e9", "#7be93b", "#e93b6b"][(i + j) % 4];
      ctx.fillRect(8 + i * 18, 52 + j * 18, 12, 12);
    }
  });
  if (wallpaper) {
    wallpaper.center.set(0.5, 0.5);
    wallpaper.rotation = Math.PI / 2;
    const lit = new Mesh(new BoxGeometry(0.0002, w - 0.008, h - 0.014), material("#ffffff", { roughness: 0.2, map: wallpaper, emissive: "#202020" }));
    lit.position.x = t / 2 + 0.0006;
    group.add(lit);
  }
  const lens = mesh(new CylinderGeometry(0.0035, 0.0035, 0.0012, 20), material("#16171c", { roughness: 0.15, metalness: 0.6 }));
  lens.rotation.z = Math.PI / 2;
  lens.position.set(-t / 2 - 0.0005, w / 2 - 0.009, h / 2 - 0.009);
  group.add(lens);
  for (const [z, len] of [[0.012, 0.012], [-0.004, 0.008]]) {
    const button = mesh(new BoxGeometry(0.0016, 0.0012, len), material(hex(rgb.map((v) => v * 0.7)), { roughness: 0.4 }));
    button.position.set(0, w / 2 + 0.0005, z);
    group.add(button);
  }
  return group;
}

/** A keypad phone's face on +x: a lit screen in the top 45%, a navigation ring and twelve keys below. */
function keypadFace(group, t, w, h) {
  const face = t / 2 + 0.0003;
  const glass = mesh(new BoxGeometry(0.0004, w - 0.004, h * 0.4), material("#07080d", { roughness: 0.08, metalness: 0.4 }));
  glass.position.set(face, 0, h * 0.25);
  group.add(glass);
  const shown = canvasTexture(64, 64, (ctx, cw, ch) => {
    ctx.fillStyle = "#2a6fb0"; ctx.fillRect(0, 0, cw, ch);
    ctx.fillStyle = "rgba(255,255,255,0.9)"; ctx.font = "bold 18px sans-serif"; ctx.fillText("12:30", 6, 26);
    ctx.fillRect(6, 40, 30, 4); ctx.fillRect(6, 48, 22, 4);
  });
  if (shown) {
    shown.center.set(0.5, 0.5);
    shown.rotation = Math.PI / 2;
    const lit = mesh(new BoxGeometry(0.0002, w - 0.007, h * 0.4 - 0.004), material("#ffffff", { roughness: 0.2, map: shown, emissive: "#202020" }));
    lit.position.set(face + 0.0003, 0, h * 0.25);
    group.add(lit);
  }
  const key = material("#e8e8ea", { roughness: 0.5 });
  const ring = mesh(new CylinderGeometry(0.0032, 0.0032, 0.0008, 20), material("#c9c9cc", { roughness: 0.4 }));
  ring.rotation.z = Math.PI / 2;
  ring.position.set(face, 0, -h * 0.02);
  group.add(ring);
  const kw = (w - 0.006) / 3, kh = (h * 0.42) / 4;
  for (let row = 0; row < 4; row += 1) for (let col = 0; col < 3; col += 1) {
    const k = mesh(new BoxGeometry(0.0008, kw * 0.78, kh * 0.7), key);
    k.position.set(face, (col - 1) * kw, -h * 0.1 - (row + 0.5) * kh);
    group.add(k);
  }
}

/** A length of braided rope, `length` long down -z from the body's origin, `radius` thick. */
export function ropeModel(length, radius, rgb, along = "z") {
  const braid = canvasTexture(32, 64, (ctx, w, h) => {
    ctx.fillStyle = hex(rgb.map((v) => v * 0.35));
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = hex(rgb);
    ctx.lineWidth = 5;
    for (let y = -h; y < 2 * h; y += 12) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y + 12);
      ctx.stroke();
    }
  }, [1, 3]);
  const points = along === "y"
    ? [new Vector3(0, -length / 2, 0), new Vector3(0, length / 2, 0)]
    : [new Vector3(0, 0, 0), new Vector3(0, 0, -length)];
  const group = new Group();
  group.add(mesh(new TubeGeometry(new CatmullRomCurve3(points), 4, radius, 10, false), material("#ffffff", { roughness: 0.9, map: braid })));
  for (const p of points) group.add(mesh(new SphereGeometry(radius, 10, 8), material(hex(rgb.map((v) => v * 0.35)), { roughness: 0.9 }), p.toArray()));
  return group;
}

/** A child's sneaker, toe to +x: a white cupsole with its tread, a green upper rising to the heel, a
 * white toe cap, a tongue under white laces, the dark opening of its collar and a heel tab. */
export function sneakerModel({ length = 0.18, width = 0.065, sole = 0.025, rise = 0.05 }, rgb) {
  const group = new Group();
  const green = hex(rgb);
  const soleTop = -0.0125, soleBottom = soleTop - sole;
  // The sole, seen from above: a print, wide at the ball of the foot, narrow at the arch, round at the heel.
  const print = new Shape();
  const L = length / 2, W = width / 2;
  print.moveTo(-L + W * 0.9, -W * 0.82);
  print.quadraticCurveTo(-0.01, -W * 0.72, L * 0.45, -W);
  print.quadraticCurveTo(L, -W * 0.95, L, 0);
  print.quadraticCurveTo(L, W * 0.95, L * 0.45, W);
  print.quadraticCurveTo(-0.01, W * 0.72, -L + W * 0.9, W * 0.82);
  print.absarc(-L + W * 0.9, 0, W * 0.82, Math.PI / 2, 1.5 * Math.PI, false);
  const tread = canvasTexture(64, 64, (ctx, w, h) => {
    ctx.fillStyle = "#f4f4f2";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#cfd2d6";
    for (let y = 0; y < h; y += 10) ctx.fillRect(0, y, w, 4);
  }, [6, 1]);
  const soleGeom = new ExtrudeGeometry(print, { depth: sole - 0.004, bevelEnabled: true, bevelThickness: 0.002, bevelSize: 0.002, bevelSegments: 2, curveSegments: 16 });
  soleGeom.translate(0, 0, soleBottom + 0.002);
  group.add(mesh(soleGeom, material("#f4f4f2", { roughness: 0.6, map: tread })));
  // A green stripe round the sole's side, a band of the midsole.
  const stripe = new ExtrudeGeometry(print, { depth: 0.003, bevelEnabled: false, curveSegments: 16 });
  stripe.scale(1.012, 1.03, 1);
  stripe.translate(0, 0, soleTop - 0.008);
  group.add(mesh(stripe, material(green, { roughness: 0.5 })));
  // The upper, seen from the side and carried across the shoe: low over the toes, high at the collar.
  const side = new Shape();
  side.moveTo(L * 0.66, 0);
  side.quadraticCurveTo(L * 0.7, 0.02, L * 0.5, 0.026);
  side.lineTo(L * 0.05, 0.033);
  side.quadraticCurveTo(-L * 0.35, rise * 0.98, -L * 0.62, rise);
  side.quadraticCurveTo(-L * 0.95, rise * 1.02, -L * 0.96, rise * 0.6);
  side.quadraticCurveTo(-L * 1.0, 0.012, -L * 0.94, 0);
  side.lineTo(L * 0.66, 0);
  const upper = new ExtrudeGeometry(side, { depth: width * 0.84, bevelEnabled: true, bevelThickness: 0.006, bevelSize: 0.005, bevelSegments: 4, curveSegments: 14 });
  upper.translate(0, 0, -width * 0.42);
  upper.rotateX(Math.PI / 2);  // the profile's y up onto z, its extrusion across onto y
  upper.translate(0, 0, soleTop);
  group.add(mesh(upper, material(green, { roughness: 0.75 })));
  // The toe cap, white rubber over the front of the toes, and the heel counter cupping the heel.
  const toe = mesh(new SphereGeometry(1, 28, 14, 0, Math.PI * 2, 0, Math.PI / 2), material("#f4f4f2", { roughness: 0.5 }));
  toe.rotation.x = Math.PI / 2;  // the dome's pole (its +y) up onto z
  toe.scale.set(L * 0.42, 0.027, W * 0.95);
  toe.position.set(L * 0.54, 0, soleTop - 0.001);
  group.add(toe);
  const counter = mesh(new CylinderGeometry(W * 0.98, W * 0.98, rise * 0.62, 28, 1, true, Math.PI / 2, Math.PI),
    material("#e4e6e8", { roughness: 0.55, side: 2 }));
  counter.rotation.x = Math.PI / 2;  // its axis (y) up onto z
  counter.scale.set(1.25, 1, 1.0);
  counter.position.set(-L * 0.78, 0, soleTop + rise * 0.31);
  group.add(counter);
  // The collar's opening and the tongue in it.
  const collar = mesh(new CylinderGeometry(1, 1, 0.002, 24), material("#1c1d22", { roughness: 0.9 }));
  collar.rotation.x = Math.PI / 2;
  collar.scale.set(L * 0.26, 1, W * 0.62);
  collar.position.set(-L * 0.6, 0, soleTop + rise + 0.0045);
  group.add(collar);
  const tongue = mesh(new BoxGeometry(L * 0.62, W * 0.7, 0.004), material(hex(rgb.map((v) => 0.25 + 0.75 * v)), { roughness: 0.8 }));
  tongue.rotation.y = -0.38;
  tongue.position.set(-L * 0.08, 0, soleTop + 0.033 + 0.006);
  group.add(tongue);
  // Five white laces crossing the tongue, between their eyelets.
  const laceMat = material("#fbfbf8", { roughness: 0.7 });
  for (let i = 0; i < 5; i += 1) {
    const x = L * 0.2 - i * L * 0.13;
    const z = soleTop + 0.032 + 0.0042 + i * 0.0045;
    const lace = new TubeGeometry(new CatmullRomCurve3([
      new Vector3(x - 0.004, -W * 0.5, z - 0.001), new Vector3(x, 0, z + 0.0016), new Vector3(x + 0.004, W * 0.5, z - 0.001),
    ]), 8, 0.0012, 6, false);
    group.add(mesh(lace, laceMat));
    for (const y of [-W * 0.5, W * 0.5]) group.add(mesh(new SphereGeometry(0.0016, 8, 6), material("#2a2a2e", { roughness: 0.5 }), [x + (y > 0 ? 0.004 : -0.004), y, z - 0.001]));
  }
  // A heel tab.
  const tab = mesh(new BoxGeometry(0.004, 0.012, 0.016), material("#f4f4f2", { roughness: 0.6 }));
  tab.position.set(-L * 0.99, 0, soleTop + rise * 0.82);
  group.add(tab);
  return group;
}

// ---- the places and stands ----------------------------------------------------------------------

/** An open-topped container on the floor, outer half sizes `half`, `height` tall, its wall `wall`
 * thick, painted `rgb` and dressed by `kind`: a perforated wastebasket, a woven laundry basket, a
 * painted toy box, a felt-lined tray. */
export function containerModel(kind, half, height, wall, rgb) {
  const group = new Group();
  const colour = hex(rgb);
  const pattern = {
    bin: (ctx, w, h) => {
      ctx.fillStyle = colour; ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = "rgba(0,0,0,0.45)";
      for (let y = 10; y < h - 6; y += 12) for (let x = 6 + ((y / 12) % 2) * 6; x < w; x += 12) { ctx.beginPath(); ctx.arc(x, y, 3, 0, 2 * Math.PI); ctx.fill(); }
    },
    basket: (ctx, w, h) => {
      ctx.fillStyle = colour; ctx.fillRect(0, 0, w, h);
      for (let y = 0; y < h; y += 8) for (let x = 0; x < w; x += 16) {
        ctx.fillStyle = ((x + y) / 8) % 4 < 2 ? "rgba(255,255,255,0.22)" : "rgba(0,0,0,0.18)";
        ctx.fillRect(x + ((y / 8) % 2) * 8, y, 8, 8);
      }
    },
    toybox: (ctx, w, h) => {
      ctx.fillStyle = colour; ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "rgba(0,0,0,0.25)"; ctx.lineWidth = 2;
      for (let y = 0; y < h; y += 21) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
      ctx.fillStyle = "rgba(255,255,255,0.9)"; ctx.font = "bold 22px sans-serif"; ctx.fillText("TOYS", w / 2 - 30, h / 2 + 8);
    },
    lid: (ctx, w, h) => { ctx.fillStyle = colour; ctx.fillRect(0, 0, w, h); },
  }[kind] ?? null;
  const map = pattern ? canvasTexture(128, 128, pattern) : null;
  const shell = material(colour, { roughness: kind === "bin" ? 0.45 : 0.85, map });
  const inner = material(hex(rgb.map((v) => v * 0.55)), { roughness: 0.95 });
  const [hx, hy] = half;
  for (const [sx, sy, cx, cy] of [[hx, wall / 2, 0, hy - wall / 2], [hx, wall / 2, 0, -hy + wall / 2], [wall / 2, hy - wall, hx - wall / 2, 0], [wall / 2, hy - wall, -hx + wall / 2, 0]]) {
    const panel = mesh(new BoxGeometry(2 * sx, 2 * sy, height), [shell, shell, shell, shell, shell, shell], [cx, cy, height / 2]);
    group.add(panel);
  }
  group.add(mesh(new BoxGeometry(2 * hx - 2 * wall, 2 * hy - 2 * wall, 0.006), inner, [0, 0, 0.003]));
  // A rolled rim round the top.
  const rim = material(hex(rgb.map((v) => Math.min(1, v * 1.15))), { roughness: 0.5 });
  for (const [sx, sy, cx, cy] of [[hx + 0.002, 0.004, 0, hy], [hx + 0.002, 0.004, 0, -hy], [0.004, hy, hx, 0], [0.004, hy, -hx, 0]]) {
    group.add(mesh(new BoxGeometry(2 * sx, 2 * sy, 0.006), rim, [cx, cy, height - 0.001]));
  }
  if (kind === "basket") {  // two hand holes on the short sides
    for (const sx of [-1, 1]) group.add(mesh(new BoxGeometry(0.003, 0.04, 0.014), material("#20151a"), [sx * (hx + 0.0005), 0, height - 0.022]));
  }
  return group;
}

/** A hall's shoe bench against the wall, outer half sizes `half` (along it, deep), its seat `height` up and
 * `seat` thick on two side panels and a back `wall` thick, painted `rgb`, a cushion on the seat: shoes go on
 * the floor under it, open at the front (+y), as the physics has it (arena/tidy.py, place_boxes). */
export function benchModel(half, height, wall, rgb, seat = 0.03) {
  const group = new Group();
  const [hx, hy] = half;
  const panel = height - seat;
  const grain = (ctx, w, h) => {
    ctx.fillStyle = hex(rgb); ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(0,0,0,0.10)"; ctx.lineWidth = 1;
    for (let y = 3; y < h; y += 7) { ctx.beginPath(); ctx.moveTo(0, y); ctx.bezierCurveTo(w / 3, y + 2, 2 * w / 3, y - 2, w, y); ctx.stroke(); }
  };
  const paint = material(hex(rgb), { roughness: 0.6, map: canvasTexture(64, 128, grain) });
  for (const sx of [-1, 1]) {
    group.add(mesh(new BoxGeometry(wall, 2 * hy, panel), paint, [sx * (hx - wall / 2), 0, panel / 2]));
    // a hand hole near each panel's top, as a hall bench has
    group.add(mesh(new BoxGeometry(wall + 0.001, 0.09, 0.025), material("#1c1a17", { roughness: 0.9 }), [sx * (hx - wall / 2), 0, panel - 0.06]));
  }
  group.add(mesh(new BoxGeometry(2 * hx - 2 * wall, wall, panel), paint, [0, -hy + wall / 2, panel / 2]));
  const oak = material(hex([0.62, 0.45, 0.28]), { roughness: 0.5 });
  group.add(mesh(roundedSlab(2 * hx, 2 * hy, seat, 0.008, 0.002), oak, [0, 0, height - seat / 2]));
  const cushion = material(hex(rgb.map((v) => Math.min(1, v * 0.45 + 0.5))), { roughness: 0.95 });
  group.add(mesh(roundedSlab(2 * hx - 0.05, 2 * hy - 0.05, 0.03, 0.014, 0.006), cushion, [0, 0, height + 0.015]));
  return group;
}

/** A turned wooden stand, `height` tall, a little ring cup on top for a ball to sit in. */
export function ringStandModel(height, ring, rgb = [0.78, 0.6, 0.4]) {
  const group = new Group();
  const wood = material(hex(rgb), { roughness: 0.6 });
  const profile = [
    [0.0, 0.0], [0.028, 0.0], [0.028, 0.006], [0.016, 0.012], [0.011, 0.03], [0.009, height * 0.55],
    [0.011, height - 0.012], [0.015, height - 0.006], [0.0, height - 0.004],
  ].map(([r, z]) => new Vector2(r, z));
  const turned = new LatheGeometry(profile, 32);
  turned.rotateX(Math.PI / 2);  // the lathe's axis (y) onto z
  group.add(mesh(turned, wood));
  const cup = mesh(new TorusGeometry(ring, 0.003, 10, 28), material("#d8d2c8", { roughness: 0.35, metalness: 0.2 }), [0, 0, height - 0.003]);
  group.add(cup);
  return group;
}

/** A plain stool or side table: a top `half` (x, y) and `thick`, at `height`, on four legs `inset` in. */
export function tableModel(half, height, thick, rgb, legs = 0.009, inset = 0.015) {
  const group = new Group();
  const top = material(hex(rgb), { roughness: 0.55 });
  group.add(mesh(roundedSlab(2 * half[0], 2 * half[1], thick, 0.006, 0.0015), top, [0, 0, height - thick / 2]));
  const leg = material(hex(rgb.map((v) => v * 0.8)), { roughness: 0.6 });
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
    const l = mesh(new CylinderGeometry(legs, legs * 0.8, height - thick, 12), leg, [sx * (half[0] - inset), sy * (half[1] - inset), (height - thick) / 2]);
    l.rotation.x = Math.PI / 2;
    group.add(l);
  }
  return group;
}

/** A phone's charging dock: a rounded dark base with a cradle, `half` (x, y) and `height`. */
export function dockModel(half, height) {
  const group = new Group();
  group.add(mesh(roundedSlab(2 * half[0], 2 * half[1], height, 0.008, 0.002), material("#2b2d33", { roughness: 0.35 }), [0, 0, height / 2]));
  const light = mesh(new BoxGeometry(0.002, 0.008, 0.002), material("#7cf07c", { emissive: "#3bd83b" }), [half[0] + 0.0005, 0, height * 0.5]);
  group.add(light);
  return group;
}
