import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { Reflector } from "three/addons/objects/Reflector.js";
import { SEA, fjord, sky } from "./fjord.js";

export { HORIZON } from "./fjord.js";
const PLAZA = 3.4;
const BOUNDS = 31;
const PATH = new THREE.CatmullRomCurve3([[0, -3.1], [0.5, -6.2], [2.4, -9.3], [5.0, -12.1], [7.0, -14.2]].map(([x, z]) => new THREE.Vector3(x, 0, z)));
const PATH_POINTS = PATH.getSpacedPoints(80);
const HALL = { length: 9.0, width: 5.2, wall: 1.9, ridge: 4.6 };
const FIRE = new THREE.Vector3(-5.2, 0, 4.2);
const MIRROR = { x: 2.5, z: -2.3, width: 1.1, height: 2.0 };
const RUNE = { x: -2.6, z: -2.2 };
const COLORS = {
  grass: 0x17342d, moss: 0x67512a, slope: 0x2a2330, dirt: 0x553320, stone: 0x403640, granite: 0x343137, lichen: 0x253d2b, bark: 0x2d1f1b, birch: 0xa99982,
  needles: [0x102f2f, 0x193e36, 0x2d513d], leaves: [0x9f4f1b, 0xc48120, 0x97832a], wood: 0x462419, plank: 0x6b3e22, thatch: 0x7c5c2c, door: 0x311d17, iron: 0x26282a,
  flame: 0xffa040, blade: [0x0d231f, 0xd5a343], flowers: [0xf8a641, 0xe45780, 0x997de7, 0xffdfbb],
};

function seeded(seed) {
  return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
}

function paint(geometry, color, random, jitter = 0.08) {
  const g = geometry.index ? geometry.toNonIndexed() : geometry;
  g.deleteAttribute("uv");
  const base = new THREE.Color(color), colors = new Float32Array(g.attributes.position.count * 3);
  for (let i = 0; i < g.attributes.position.count; i += 3) {
    const shade = 1 - jitter + 2 * jitter * random();
    for (let k = 0; k < 3; k++) colors.set([base.r * shade, base.g * shade, base.b * shade], (i + k) * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  return g;
}

function place(geometry, { x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1 }) {
  return geometry.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz, "YXZ")), new THREE.Vector3(sx, sy, sz)));
}

function roughen(geometry, random, amount) {
  const position = geometry.attributes.position, moved = new Map();
  for (let i = 0; i < position.count; i++) {
    const key = `${position.getX(i).toFixed(3)},${position.getY(i).toFixed(3)},${position.getZ(i).toFixed(3)}`;
    if (!moved.has(key)) moved.set(key, [random() - 0.5, random() - 0.5, random() - 0.5].map((v) => v * amount));
    const [dx, dy, dz] = moved.get(key);
    position.setXYZ(i, position.getX(i) + dx, position.getY(i) + dy, position.getZ(i) + dz);
  }
  return geometry;
}

function pathDistance(x, z) {
  let best = Infinity;
  for (let i = 0; i < PATH_POINTS.length - 1; i++) {
    const a = PATH_POINTS[i], b = PATH_POINTS[i + 1];
    const t = THREE.MathUtils.clamp(((x - a.x) * (b.x - a.x) + (z - a.z) * (b.z - a.z)) / ((b.x - a.x) ** 2 + (b.z - a.z) ** 2), 0, 1);
    best = Math.min(best, Math.hypot(x - a.x - t * (b.x - a.x), z - a.z - t * (b.z - a.z)));
  }
  return best;
}

function hall() {
  const end = PATH_POINTS[PATH_POINTS.length - 1], before = PATH_POINTS[PATH_POINTS.length - 6];
  const axis = new THREE.Vector3().subVectors(end, before).normalize();
  const centre = end.clone().addScaledVector(axis, HALL.length / 2 + 0.7);
  return { centre, axis, angle: Math.atan2(axis.x, axis.z) };
}

function terrain(random, flats) {
  const raw = (x, z) => {
    const r = Math.hypot(x, z);
    const hills = Math.sin(x * 0.21) * Math.cos(z * 0.17) * 0.9 + Math.sin(x * 0.07 + z * 0.11) * 1.6;
    const land = THREE.MathUtils.smoothstep(r, 6, 18) * (hills * 0.75 + 0.94) + THREE.MathUtils.smoothstep(r, 32, 48) * 3;
    const shore = z - 0.018 * x * x + 0.9 * Math.sin(x * 0.45) + 0.4 * Math.cos(x * 0.97);
    const beach = (SEA - 0.20) * THREE.MathUtils.smoothstep(shore, 5, 16) - 3 * THREE.MathUtils.smoothstep(r, 39, 43);
    return THREE.MathUtils.lerp(land, beach, THREE.MathUtils.smoothstep(shore, 2, 8));
  };
  const levels = flats.map(([x, z]) => raw(x, z));
  const height = (x, z) => flats.reduce((h, [fx, fz, radius], i) => THREE.MathUtils.lerp(levels[i], h, THREE.MathUtils.smoothstep(Math.hypot(x - fx, z - fz), radius, radius + 4)), raw(x, z));
  const geometry = new THREE.PlaneGeometry(96, 96, 96, 96).toNonIndexed();
  geometry.rotateX(-Math.PI / 2);
  const position = geometry.attributes.position;
  for (let i = 0; i < position.count; i++) position.setY(i, height(position.getX(i), position.getZ(i)) - 0.02);
  geometry.computeVertexNormals();
  const tints = [COLORS.grass, COLORS.moss, COLORS.lichen].map((c) => new THREE.Color(c)), slope = new THREE.Color(COLORS.slope), dirt = new THREE.Color(COLORS.dirt), colors = [];
  for (let i = 0; i < position.count; i += 3) {
    const x = (position.getX(i) + position.getX(i + 1) + position.getX(i + 2)) / 3, z = (position.getZ(i) + position.getZ(i + 1) + position.getZ(i + 2)) / 3;
    const patch = 0.5 + 0.5 * Math.sin(x * 0.35 + Math.sin(z * 0.23) * 2) * Math.cos(z * 0.31);
    const color = tints[Math.min(2, Math.floor(patch * 2.2 + random() * 0.8))].clone();
    if (geometry.attributes.normal.getY(i) < 0.85) color.copy(slope);
    color.lerp(dirt, 0.7 * (1 - THREE.MathUtils.smoothstep(pathDistance(x, z), 0.6, 1.8)));
    color.lerp(slope, 1 - THREE.MathUtils.smoothstep(position.getY(i) - SEA, 0, 0.55));
    color.multiplyScalar(0.52 + 0.48 * THREE.MathUtils.smoothstep(Math.hypot(x, z), PLAZA - 0.2, PLAZA + 1));
    color.multiplyScalar(0.9 + 0.2 * random());
    for (let k = 0; k < 3; k++) colors.push(color.r, color.g, color.b);
  }
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.95 }));
  mesh.receiveShadow = true;
  return { mesh, height };
}

const glyphs = [
  [[[0, -1], [0, 1]], [[-1, 0.65], [0, 0], [1, 0.65]]],
  [[[0, 1], [1, 0], [0, -1], [-1, 0], [0, 1]], [[0, 1], [0, -1]], [[-0.65, 0.35], [0.65, -0.35]], [[-0.65, -0.35], [0.65, 0.35]]],
  [[[-1, -0.5], [0, 1], [1, -0.5]], [[-1, 0.5], [0, -1], [1, 0.5]]],
  [[[0, -1], [0, 1]], [[-1, 0.15], [0, 1], [1, 0.15]], [[-1, -0.6], [0, 0.25], [1, -0.6]]],
  [[[-1, 0.6], [0, 1], [1, 0.6], [-1, -0.6], [0, -1], [1, -0.6]]],
  [[[-1, -1], [-1, 1], [1, 0.2], [-1, -0.45]], [[0, -0.16], [1, -1]]],
];

function inlay(paths, width, tint) {
  const strip = (w, z, color) => {
    const points = [];
    for (const path of paths) {
      for (let i = 1; i < path.length; i++) {
        const [ax, ay] = path[i - 1], [bx, by] = path[i];
        const scale = w / Math.hypot(bx - ax, by - ay), dx = (bx - ax) * scale, dy = (by - ay) * scale;
        const a = [ax - dx + dy, ay - dy - dx, z], b = [bx + dx + dy, by + dy - dx, z];
        const c = [bx + dx - dy, by + dy + dx, z], d = [ax - dx - dy, ay - dy + dx, z];
        points.push(...a, ...b, ...c, ...c, ...d, ...a);
      }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    geometry.computeVertexNormals();
    return paint(geometry, color, seeded(53), 0.06);
  };
  return mergeGeometries([strip(width, 0.002, 0x191c21), strip(width * 0.48, 0.004, tint)]);
}

function plaza(random, height, parts) {
  const rings = [[0, 0.55, 1], [0.6, 1.35, 8], [1.42, 2.3, 12], [2.38, PLAZA, 16]];
  const etching = [];
  const radial = (a, r) => [Math.cos(a) * r, -Math.sin(a) * r];
  for (const [inner, outer, count] of rings) {
    const turn = Math.PI / count;
    for (let i = 0; i < count; i++) {
      const gap = 0.04 / (inner + 0.1);
      const a0 = turn + (i / count) * Math.PI * 2 + gap, a1 = turn + ((i + 1) / count) * Math.PI * 2 - gap;
      const mid = (a0 + a1) / 2;
      const shape = new THREE.Shape();
      if (inner === 0) {
        for (let k = 0; k < 12; k++) shape[k ? "lineTo" : "moveTo"](...radial(k * Math.PI / 6, outer));
        etching.push(Array.from({ length: 17 }, (_, k) => radial(k * Math.PI / 8, k % 2 ? 0.17 : 0.45)));
      } else {
        const r0 = inner + 0.04, r1 = outer - 0.04, steps = 3;
        for (let k = 0; k <= steps; k++) { const a = a0 + ((a1 - a0) * k) / steps; shape[k ? "lineTo" : "moveTo"](Math.cos(a) * r1, Math.sin(a) * r1); }
        for (let k = steps; k >= 0; k--) { const a = a0 + ((a1 - a0) * k) / steps; shape.lineTo(Math.cos(a) * r0, Math.sin(a) * r0); }
        const arc = (r) => Array.from({ length: 7 }, (_, j) => radial(a0 + 0.026 + (a1 - a0 - 0.052) * j / 6, r));
        if (outer === PLAZA) {
          etching.push(arc(outer - 0.17), arc(outer - 0.24));
          etching.push([radial(mid - 0.13, 2.75), radial(mid, 2.91), radial(mid + 0.13, 2.75), radial(mid, 2.59), radial(mid - 0.13, 2.75)]);
        } else if (count === 8) {
          etching.push(arc(r0 + 0.08), [radial(mid - 0.18, 0.89), radial(mid, 1.21), radial(mid + 0.18, 0.89)]);
        } else {
          for (const path of glyphs[i % glyphs.length]) etching.push(path.map(([x, y]) => radial(mid + x * 0.083, 1.86 + y * 0.25)));
        }
      }
      const slab = new THREE.ExtrudeGeometry(shape, { depth: 0.1 + 0.03 * random(), bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.025, bevelSegments: 1 });
      slab.rotateX(Math.PI / 2);
      place(slab, { y: -0.02 });
      parts.push(paint(slab, new THREE.Color(0x282630).multiplyScalar(0.75 + 0.45 * random()), random, 0.065));
    }
  }
  parts.push(inlay(etching, 0.024, 0xcc7130).rotateX(-Math.PI / 2));
  for (let s = 0.02; s < 0.99; s += 0.028) {
    const point = PATH.getPointAt(s), tangent = PATH.getTangentAt(s);
    const offset = (random() - 0.5) * 0.7, side = new THREE.Vector3(-tangent.z, 0, tangent.x);
    const x = point.x + side.x * offset, z = point.z + side.z * offset;
    if (Math.hypot(x, z) < PLAZA + 0.3) continue;
    const stone = roughen(new THREE.CylinderGeometry(0.22 + 0.1 * random(), 0.26, 0.08, 6), random, 0.05);
    parts.push(paint(place(stone, { x, y: height(x, z) + 0.01, z, ry: random() * 3 }), COLORS.stone, random, 0.15));
  }
}

function pathRibbon(random, height) {
  const positions = [], colors = [], dirt = new THREE.Color(COLORS.dirt), steps = 120;
  const edge = (s, side) => {
    const point = PATH.getPointAt(s), tangent = PATH.getTangentAt(s), width = 0.7 + 0.15 * Math.sin(s * 37) + 0.08 * Math.sin(s * 91);
    const x = point.x - tangent.z * width * side, z = point.z + tangent.x * width * side;
    return [x, height(x, z) + 0.015, z];
  };
  for (let i = 0; i < steps; i++) {
    const s0 = i / steps, s1 = (i + 1) / steps;
    const [a, b, c, d] = [edge(s0, -1), edge(s0, 1), edge(s1, -1), edge(s1, 1)];
    for (const tri of [[a, b, c], [b, d, c]]) {
      const color = dirt.clone().multiplyScalar(0.92 + 0.055 * random() + 0.04 * Math.sin(s0 * 24));
      for (const v of tri) { positions.push(...v); colors.push(color.r, color.g, color.b); }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 1, polygonOffset: true, polygonOffsetFactor: -2 }));
  mesh.receiveShadow = true;
  return mesh;
}

function pine(random) {
  const size = 1.15 + random() * 1.15, parts = [paint(new THREE.CylinderGeometry(0.06, 0.13, 2, 6).translate(0, 1, 0), COLORS.bark, random)];
  const tiers = 5 + Math.floor(random() * 2);
  for (let k = 0; k < tiers; k++) {
    const f = k / tiers, cone = new THREE.ConeGeometry(1.3 - f, 1.65 - f * 0.54, 14);
    const p = cone.attributes.position;
    for (let i = 0; i < p.count; i++) {
      if (p.getY(i) > 0) continue;
      const a = Math.atan2(p.getX(i), p.getZ(i)), notch = Math.cos(7 * a);
      const scale = 0.78 + 0.24 * notch + 0.07 * Math.sin(3 * a);
      p.setXYZ(i, p.getX(i) * scale, p.getY(i) - notch * 0.2, p.getZ(i) * scale);
    }
    const branch = place(roughen(cone, random, 0.18), { y: 1.4 + k * 0.53, ry: random() * 3, rx: (random() - 0.5) * 0.18 });
    parts.push(paint(branch, COLORS.needles[Math.floor(3 * f)], random, 0.27));
  }
  return { geometry: mergeGeometries(parts).scale(size, size * (0.9 + random() * 0.3), size), radius: 0.16 * size };
}

function broadleaf(random) {
  const size = 1.1 + random() * 0.8, birch = random() < 0.45, parts = [];
  parts.push(paint(roughen(new THREE.CylinderGeometry(0.06, 0.11, 2.2, 6, 3).translate(0, 1.1, 0), random, 0.05), birch ? COLORS.birch : COLORS.bark, random, 0.12));
  const leaves = new THREE.Color(COLORS.leaves[Math.floor(random() * 3)]);
  for (let k = 0; k < 5; k++) {
    const a = k * 2.4 + random() * 0.6, r = k ? 0.54 + random() * 0.39 : 0;
    const crown = roughen(new THREE.IcosahedronGeometry(0.63 + random() * 0.3, 0), random, 0.28);
    const fork = new THREE.CylinderGeometry(0.025, 0.055, 1.42, 5).rotateZ(-r * 0.9).rotateY(-a);
    parts.push(paint(place(fork, { x: Math.cos(a) * r * 0.52, y: 1.88, z: Math.sin(a) * r * 0.52 }), birch ? 0x806d5d : COLORS.bark, random));
    parts.push(paint(place(crown, { x: Math.cos(a) * r, y: k ? 2.24 + random() * 0.5 : 3.08, z: Math.sin(a) * r, sy: 1.13 }), leaves.clone().multiplyScalar(k ? 0.75 : 1.15), random, 0.29));
  }
  return { geometry: mergeGeometries(parts).scale(size, size, size), radius: 0.13 * size };
}

function rock(random, size, x, y, z) {
  const geometry = roughen(new THREE.DodecahedronGeometry(size, 0), random, size * 0.35);
  place(geometry, { x, y: y + size * 0.15, z, rx: random(), ry: random() * 3, sx: 1 + random() * 0.4, sy: 0.55 + random() * 0.35, sz: 1 + random() * 0.4 });
  const g = paint(geometry, COLORS.granite, random, 0.12);
  const color = g.attributes.color, normal = new THREE.Vector3(), moss = new THREE.Color(COLORS.lichen);
  g.computeVertexNormals();
  for (let i = 0; i < color.count; i += 3) {
    normal.fromBufferAttribute(g.attributes.normal, i);
    if (normal.y > 0.7 && random() < 0.7) for (let k = 0; k < 3; k++) color.setXYZ(i + k, moss.r, moss.g, moss.b);
  }
  return g;
}

function shingle(random, height, parts) {
  for (let i = 0; i < 76; i++) {
    const cx = random() * 48 - 24;
    let high = 6, low = 32;
    for (let k = 0; k < 9; k++) {
      const z = (high + low) / 2;
      if (height(cx, z) > SEA + 0.045) high = z;
      else low = z;
    }
    const size = 0.045 + random() ** 3 * (Math.abs(cx) > 5 ? 0.26 : 0.08);
    for (let k = 0; k < 6; k++) {
      const x = cx + (random() - 0.5) * 1.6, z = low + (random() - 0.5) * 1.94;
      const stone = rock(random, size * (0.36 + random() * 0.65), x, height(x, z) - 0.015, z);
      parts.push(stone);
    }
  }
}

function islands(random) {
  const parts = [];
  for (const [x, z, width, scale] of [[-32.5, 37, 16, 1.65], [-22, 42, 4.2, 0.97], [-6.4, 57, 4.8, 0.54], [7, 53, 7.3, 0.76], [35, 40, 13, 1.5]]) {
    for (let k = 0; k < 18; k++) {
      const u = (k + random()) / 9 - 1;
      const cx = x + width * u, cz = z + (random() - 0.5) * scale * 5;
      const size = scale * (0.25 + (0.8 + random() * 1.3) * (1 - u * u));
      const stone = rock(random, size, cx, SEA - size * 0.23, cz);
      parts.push(stone);
      if (size < scale || random() < 0.18) continue;
      stone.computeBoundingBox();
      const tree = pine(random).geometry;
      const s = scale * (0.17 + 0.45 * random());
      parts.push(place(tree, { x: cx, y: stone.boundingBox.max.y - size * 0.46, z: cz, sx: s * 0.82, sy: s, sz: s * 0.82, ry: random() * 6.28, rz: random() * 0.16 - 0.06 }));
    }
  }
  const geometry = mergeGeometries(parts);
  const { position, color, normal } = geometry.attributes;
  const shade = new THREE.Color(), haze = new THREE.Color(0x7d5065);
  for (let i = 0; i < position.count; i++) {
    const distance = THREE.MathUtils.smoothstep(position.getZ(i), 40, 64);
    const rim = Math.max(0, normal.getZ(i) * 0.75 - normal.getX(i) * 0.41);
    shade.fromBufferAttribute(color, i).multiplyScalar(0.59 + rim).lerp(haze, distance * 0.47);
    color.setXYZ(i, shade.r + 0.082 * rim ** 4, shade.g + 0.008, shade.b + 0.034);
  }
  return geometry;
}

function longship(random) {
  const parts = [], oak = 0x39211b, red = 0x9d251b, flax = 0xd9bd83, brass = 0xc98b38;
  const rod = (a, b, radius, color) => {
    const axis = b.clone().sub(a);
    const pole = new THREE.CylinderGeometry(radius, radius, axis.length(), 5);
    pole.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), axis.normalize()));
    pole.translate(...a.clone().lerp(b, 0.5).toArray());
    parts.push(paint(pole, color, random));
  };
  const panel = (a, b, c, d, color) => {
    const geometry = new THREE.BufferGeometry().setFromPoints([a, b, c, c, d, a]);
    geometry.computeVertexNormals();
    parts.push(paint(geometry, color, random, 0.04));
  };
  const hull = (u, level, side) => new THREE.Vector3(
    u * (5.5 + 0.65 * level), -0.5 + 1.35 * level + 0.55 * u ** 4 + 0.67 * u ** 8,
    side * (1 - u * u) * (0.53 + 0.76 * level)
  );
  const sail = (u, v) => new THREE.Vector3(
    u * (3.95 - v * 0.62), 1.83 + v * 4.65 + 0.36 * (1 - u * u) * (1 - v) + u * 0.17,
    -0.24 - Math.sin(v * Math.PI) * (1.36 - u * u * 0.45) + u * 0.62
  );
  for (const side of [-1, 1]) {
    const levels = [0, 0.32, 0.53, 0.68, 0.75, 0.9, 1];
    const planks = [oak, 0x572a19, 0x6a371e, brass, 0x321f1a, 0x73402b];
    for (let i = 0; i < 16; i++) {
      const u = i / 8 - 1, v = u + 1 / 8;
      planks.forEach((color, j) => panel(hull(u, levels[j], side), hull(v, levels[j], side), hull(v, levels[j + 1], side), hull(u, levels[j + 1], side), color));
    }
    for (let i = -4; i <= 4; i++) {
      const u = i * 0.135, anchor = hull(u, 0.83, side);
      for (const [radius, offset, color] of [[0.38, 0.18, brass], [0.34, 0.21, i % 2 ? red : 0x193139], [0.11, 0.25, brass]]) {
        const disc = new THREE.CylinderGeometry(radius, radius, 0.055, 12).rotateX(Math.PI / 2);
        parts.push(paint(place(disc, { x: anchor.x, y: anchor.y, z: anchor.z + side * offset, ry: side * u * 0.45 }), color, random));
      }
    }
    const curl = [[5.47, 0.94], [6.18, 2.04], [6.35, 2.68], [6.15, 3.09], [5.77, 3.16], [5.56, 2.93], [5.62, 2.73]];
    const stem = curl.map(([x, y]) => new THREE.Vector3(x * side, y, 0));
    for (let i = 1; i < stem.length; i++) rod(stem[i - 1], stem[i], 0.18 - i * 0.015, i === 3 ? brass : oak);
    rod(new THREE.Vector3(0, 7.68, 0), stem[0], 0.027, oak);
    rod(new THREE.Vector3(0, 7.35, 0), sail(side, 1), 0.019, oak);
    rod(sail(side, 0), hull(0.82 * side, 1, -1), 0.019, oak);
  }
  rod(new THREE.Vector3(0, 0.34, 0), new THREE.Vector3(0, 8, 0), 0.113, oak);
  rod(sail(-1.14, 1), sail(1.14, 1), 0.074, oak);
  for (let i = 0; i < 9; i++) {
    const u = i * 2 / 9 - 1, next = u + 2 / 9;
    for (let j = 0; j < 8; j++) {
      const v = j / 8, top = v + 1 / 8;
      panel(sail(u, v), sail(next, v), sail(next, top), sail(u, top), i % 2 ? flax : red);
    }
  }
  panel(new THREE.Vector3(0, 7.3, 0), new THREE.Vector3(0, 7.96, 0), new THREE.Vector3(1.1, 7.8, 0.17), new THREE.Vector3(2.82, 7.17, 0.12), red);
  return new THREE.Mesh(mergeGeometries(parts), new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.95, side: THREE.DoubleSide, fog: false }));
}

function longhouse(random, height, parts, colliders) {
  const { centre, angle } = hall(), y = height(centre.x, centre.z), house = [];
  const { length, width, wall, ridge } = HALL;
  house.push(paint(roughen(new THREE.BoxGeometry(width + 0.4, 0.35, length + 0.4, 4, 1, 6).translate(0, 0.1, 0), random, 0.08), COLORS.stone, random, 0.15));
  for (const side of [-1, 1]) {
    for (let k = 0; k < 6; k++) {
      const log = new THREE.CylinderGeometry(0.17, 0.17, length, 7);
      log.rotateX(Math.PI / 2);
      house.push(paint(place(log, { x: side * (width / 2 - 0.17), y: 0.45 + k * 0.29 }), COLORS.wood, random, 0.12));
    }
    const gable = new THREE.Shape([new THREE.Vector2(-width / 2, 0), new THREE.Vector2(width / 2, 0), new THREE.Vector2(0.001, ridge - wall - 0.2), new THREE.Vector2(-0.001, ridge - wall - 0.2)]);
    const plane = new THREE.ExtrudeGeometry(gable, { depth: 0.14, bevelEnabled: false }).translate(0, 0, -0.07);
    house.push(paint(place(new THREE.BoxGeometry(width - 0.2, wall - 0.25, 0.16), { y: 0.3 + (wall - 0.25) / 2, z: side * (length / 2 - 0.08) }), COLORS.plank, random, 0.1));
    house.push(paint(place(plane, { y: wall + 0.05, z: side * (length / 2 - 0.08) }), COLORS.plank, random, 0.1));
    const slope = Math.atan2(ridge - wall, width / 2), span = Math.hypot(ridge - wall, width / 2) + 0.7;
    house.push(paint(roughen(place(new THREE.BoxGeometry(span, 0.28, length + 1.1, 5, 1, 8), { x: side * (width / 4 + 0.12), y: (wall + ridge) / 2 + 0.05, rz: -side * slope }), random, 0.06), COLORS.thatch, random, 0.12));
    for (const end of [-1, 1]) {
      const board = new THREE.BoxGeometry(0.12, 1.3, 0.06);
      house.push(paint(place(board, { x: side * 0.38, y: ridge + 0.35, z: end * (length / 2 + 0.52), rz: side * 0.55 }), COLORS.wood, random, 0.1));
    }
  }
  house.push(paint(place(new THREE.BoxGeometry(1.0, 1.6, 0.1), { y: 1.05, z: -length / 2 - 0.02 }), COLORS.door, random, 0.05));
  house.push(paint(place(new THREE.BoxGeometry(1.2, 0.12, 0.2), { y: 1.9, z: -length / 2 - 0.05 }), COLORS.wood, random, 0.05));
  const grain = seeded(213), door = -length / 2, brass = 0xcc903d;
  const timber = (w, h, d, x, y, z, tint, rz = 0) => {
    house.push(paint(place(new THREE.BoxGeometry(w, h, d), { x, y, z: door - z, rz }), tint, grain, 0.07));
  };
  for (let i = -10; i <= 10; i++) {
    const h = 3.95 - Math.abs(i) * 0.237;
    timber(0.22, h, 0.055, i * 0.23, 0.29 + h / 2, 0.013, new THREE.Color(0x592f1a).multiplyScalar(0.81 + grain() * 0.47));
  }
  timber(width, 0.18, 0.18, 0, wall + 0.1, 0.17, COLORS.bark);
  for (const side of [-1, 1]) {
    const x = side * 1.48;
    timber(0.15, 1.71, 0.17, side * 0.56, 1.095, 0.13, COLORS.bark);
    timber(0.23, 2.15, 0.21, side * 2.31, 1.25, 0.14, COLORS.bark);
    timber(4.29, 0.14, 0.145, side * 1.41, 3.28, 0.6, COLORS.bark, -side * 0.805);
    timber(2.58, 0.13, 0.11, side * 0.97, 2.89, 0.13, COLORS.wood, -side * 0.73);
    timber(0.94, 0.8, 0.13, x, 1.33, 0.10, COLORS.bark);
    timber(0.76, 0.6, 0.08, x, 1.33, 0.15, new THREE.Color(0xff9d39).multiplyScalar(2.55));
    timber(0.057, 0.63, 0.093, x, 1.33, 0.157, COLORS.bark);
    timber(0.8, 0.057, 0.093, x, 1.33, 0.157, COLORS.bark);
    timber(1.04, 0.09, 0.29, x, 0.9, 0.17, COLORS.wood);
    timber(1.07, 0.083, 0.035, 0, 1.06 + side * 0.52, 0.12, COLORS.iron);
    timber(0.055, 1.29, 0.042, side * 0.286, 1.06, 0.071, COLORS.wood);
  }
  for (const [radius, z, color] of [[0.59, 0.23, 0x251919], [0.54, 0.28, brass], [0.49, 0.32, 0x741d18]]) {
    house.push(paint(new THREE.CylinderGeometry(radius, radius, 0.07, 16).rotateX(Math.PI / 2).translate(0, 2.89, door - z), color, grain));
  }
  const mark = glyphs[1].map(path => path.map(([x, y]) => [x * 0.24, y * 0.40]));
  house.push(inlay(mark, 0.034, 0xffc364).rotateY(Math.PI).translate(0, 2.89, door - 0.36));
  house.push(paint(new THREE.TorusGeometry(0.073, 0.018, 5, 14).translate(0.25, 1.03, door - 0.143), brass, grain));
  for (const g of house) parts.push(place(g, { x: centre.x, y, z: centre.z, ry: angle }));
  colliders.push({ x: centre.x, z: centre.z, hx: width / 2 + 0.25, hz: length / 2 + 0.25, angle });
  const side = new THREE.Vector3(Math.cos(angle), 0, -Math.sin(angle)), front = new THREE.Vector3(Math.sin(angle), 0, Math.cos(angle));
  const spot = (across, along) => centre.clone().addScaledVector(side, across).addScaledVector(front, along);
  for (const [across, along] of [[1.1, -length / 2 - 0.5], [1.55, -length / 2 - 0.2], [-1.3, -length / 2 - 0.6]]) {
    const p = spot(across, along), barrel = new THREE.LatheGeometry([[0.24, 0], [0.3, 0.2], [0.32, 0.4], [0.3, 0.6], [0.24, 0.8]].map(([r, h]) => new THREE.Vector2(r, h)), 9);
    parts.push(paint(place(barrel, { x: p.x, y: height(p.x, p.z), z: p.z, ry: random() }), COLORS.plank, random, 0.1));
    for (const h of [0.18, 0.62]) parts.push(paint(place(new THREE.CylinderGeometry(0.315, 0.315, 0.05, 9, 1, true), { x: p.x, y: height(p.x, p.z) + h, z: p.z }), COLORS.iron, random, 0.05));
    colliders.push({ x: p.x, z: p.z, r: 0.35 });
  }
  for (let row = 0; row < 3; row++) {
    for (let k = 0; k < 4 - row; k++) {
      const log = new THREE.CylinderGeometry(0.12, 0.12, 1.8, 7);
      log.rotateX(Math.PI / 2);
      const p = spot(width / 2 + 0.45 + (k + row / 2) * 0.25, 1.0);
      parts.push(paint(place(log, { x: p.x, y: height(p.x, p.z) + 0.12 + row * 0.21, z: p.z, ry: angle }), COLORS.wood, random, 0.15));
    }
  }
  const pile = spot(width / 2 + 0.8, 1.0);
  colliders.push({ x: pile.x, z: pile.z, hx: 0.55, hz: 0.95, angle });
}

function fence(random, height, parts, colliders) {
  let previous = null;
  for (let s = 0.2; s <= 0.93; s += 0.06) {
    const point = PATH.getPointAt(s), tangent = PATH.getTangentAt(s);
    const x = point.x + tangent.z * 1.35, z = point.z - tangent.x * 1.35, y = height(x, z);
    parts.push(paint(place(roughen(new THREE.CylinderGeometry(0.06, 0.07, 1.1, 5), random, 0.02), { x, y: y + 0.5, z, rx: (random() - 0.5) * 0.08 }), COLORS.wood, random, 0.12));
    if (previous) {
      const [px, py, pz] = previous, span = Math.hypot(x - px, z - pz), yaw = Math.atan2(x - px, z - pz);
      for (const h of [0.45, 0.85]) parts.push(paint(place(new THREE.BoxGeometry(0.05, 0.09, span + 0.1), { x: (x + px) / 2, y: (y + py) / 2 + h, z: (z + pz) / 2, ry: yaw, rx: -Math.atan2(y - py, span) }), COLORS.plank, random, 0.12));
      colliders.push({ x: (x + px) / 2, z: (z + pz) / 2, hx: 0.08, hz: span / 2, angle: yaw });
    }
    previous = [x, y, z];
  }
}

function menhirs(random, height, parts, colliders) {
  const stone = (x, z, tall, index) => {
    const cut = [[-0.34, -0.15], [0.34, -0.15], [0.29, tall - 0.38], [0.22, tall - 0.15], [-0.08, tall], [-0.27, tall - 0.23]];
    const face = new THREE.Shape(cut.map(([u, v]) => new THREE.Vector2(u, v)));
    const block = new THREE.ExtrudeGeometry(face, { depth: 0.31, bevelSize: 0.065, bevelThickness: 0.06, bevelSegments: 1 });
    const pose = { x, y: height(x, z), z, ry: Math.atan2(-x, -z), rz: (random() - 0.5) * 0.09 };
    parts.push(paint(place(block.translate(0, 0, -0.155), pose), 0x31343b, random, 0.14));
    const y = tall - 0.65;
    const script = glyphs[index].map((path) => path.map(([u, v]) => [u * 0.145, y + v * 0.25]));
    script.push([[-0.22, 0.24], [-0.2, tall - 0.35], [0, tall - 0.2], [0.2, tall - 0.35], [0.22, 0.24]]);
    script.push([[0, y - 0.37], [0.075, y - 0.53], [0, 0.31], [-0.075, y - 0.53], [0, y - 0.37]]);
    parts.push(place(inlay(script, 0.025, 0xe7a454).translate(0, 0, 0.215), pose));
    colliders.push({ x, z, r: 0.45 });
  };
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2 + 0.2, x = Math.cos(a) * 9.5, z = Math.sin(a) * 9.5;
    if (pathDistance(x, z) < 2.2) continue;
    stone(x, z, 1.9 + random() * 0.65, i % glyphs.length);
  }
  stone(RUNE.x, RUNE.z, 1.9, 3);
}

function campfire(random, height, parts, colliders, group) {
  const y = height(FIRE.x, FIRE.z);
  for (let i = 0; i < 9; i++) {
    const a = (i / 9) * Math.PI * 2;
    parts.push(rock(random, 0.14, FIRE.x + Math.cos(a) * 0.55, y, FIRE.z + Math.sin(a) * 0.55));
  }
  for (let i = 0; i < 4; i++) {
    const log = new THREE.CylinderGeometry(0.06, 0.07, 0.8, 6);
    log.rotateX(Math.PI / 2 - 0.45);
    parts.push(paint(place(log, { x: FIRE.x, y: y + 0.2, z: FIRE.z, ry: (i / 4) * Math.PI * 2 }), COLORS.bark, random, 0.15));
  }
  for (const [dx, dz, yaw] of [[-1.5, 0.6, 0.4], [1.2, 1.3, -0.8]]) {
    const seat = new THREE.CylinderGeometry(0.2, 0.22, 1.4, 8);
    seat.rotateZ(Math.PI / 2);
    parts.push(paint(place(seat, { x: FIRE.x + dx, y: y + 0.18, z: FIRE.z + dz, ry: yaw }), COLORS.wood, random, 0.1));
    colliders.push({ x: FIRE.x + dx, z: FIRE.z + dz, hx: 0.7, hz: 0.22, angle: yaw });
  }
  colliders.push({ x: FIRE.x, z: FIRE.z, r: 0.75 });
  const tongues = [], heat = new THREE.Color(COLORS.flame).multiplyScalar(2.8);
  for (let i = 0; i < 6; i++) {
    const h = i ? 0.5 + 0.16 * Math.cos(i * 2) : 0.95;
    const cone = new THREE.ConeGeometry(0.16, h, 5).translate(0, h / 2, 0);
    const color = paint(cone, heat, random, 0.15);
    for (let k = 0; k < color.attributes.position.count; k++) {
      if (color.attributes.position.getY(k) > 0.1) color.attributes.color.setXYZ(k, 1.5, 0.13, 0.015);
    }
    tongues.push(place(color, { x: 0.15 * Math.cos(i * 2.4), z: 0.15 * Math.sin(i * 2.4), rz: Math.cos(i * 3.2) * 0.27 }));
  }
  const flame = new THREE.Mesh(mergeGeometries(tongues), new THREE.MeshBasicMaterial({ vertexColors: true }));
  const motes = new THREE.BufferAttribute(new Float32Array(24 * 3), 3);
  const sparks = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", motes), new THREE.PointsMaterial({ size: 0.028, color: heat, depthWrite: false, blending: THREE.AdditiveBlending }));
  sparks.frustumCulled = false;
  flame.position.set(FIRE.x, y + 0.12, FIRE.z);
  sparks.position.copy(flame.position);
  const light = new THREE.PointLight(0xff8a3a, 6, 7, 1.6);
  light.position.set(FIRE.x, y + 0.7, FIRE.z);
  group.add(flame, sparks, light);
  return (time) => {
    const flicker = 0.8 + 0.12 * Math.sin(time * 13) + 0.08 * Math.sin(time * 29 + 1.3);
    flame.scale.set(1, flicker, 1);
    flame.rotation.y = time * 0.7;
    for (let i = 0; i < motes.count; i++) {
      const f = (i * 0.618 + time * (0.62 + 0.17 * Math.cos(i))) % 1;
      motes.setXYZ(i, 0.35 * f * f + Math.sin(i + f * 4) * 0.21, 0.22 + f * 1.2, Math.cos(i * 2 + f) * 0.22);
    }
    motes.needsUpdate = true;
    light.intensity = 6 * flicker;
  };
}

function mirror(random, parts, colliders, group) {
  const { x, z, width, height: tall } = MIRROR, yaw = Math.atan2(-x, -z);
  const frame = [
    new THREE.BoxGeometry(width + 0.24, 0.14, 0.12).translate(0, tall + 0.42, 0), new THREE.BoxGeometry(width + 0.34, 0.2, 0.2).translate(0, 0.28, 0),
    new THREE.BoxGeometry(0.12, tall + 0.25, 0.12).translate(-(width / 2 + 0.06), tall / 2 + 0.3, 0), new THREE.BoxGeometry(0.12, tall + 0.25, 0.12).translate(width / 2 + 0.06, tall / 2 + 0.3, 0),
    new THREE.BoxGeometry(width, tall, 0.04).translate(0, tall / 2 + 0.38, -0.05), new THREE.ConeGeometry(0.1, 0.22, 4).translate(0, tall + 0.6, 0),
  ];
  for (const g of frame) parts.push(paint(place(g, { x, z, ry: yaw }), COLORS.wood, random, 0.08));
  for (const side of [-1, 1]) parts.push(paint(place(new THREE.BoxGeometry(0.16, 0.08, 0.6), { x: x + Math.cos(yaw) * side * (width / 2 + 0.06), y: 0.04, z: z - Math.sin(yaw) * side * (width / 2 + 0.06), ry: yaw }), COLORS.wood, random, 0.08));
  const glass = new Reflector(new THREE.PlaneGeometry(width, tall), { textureWidth: 1024, textureHeight: Math.round((1024 * tall) / width), color: 0xc9cfd2, clipBias: 0.002 });
  glass.position.set(x, tall / 2 + 0.38, z);
  glass.rotation.y = yaw;
  glass.translateZ(0.001);
  const reflect = glass.onBeforeRender;
  let frameDrawn = -1, frameNow = 0;
  glass.onBeforeRender = (...args) => {
    if (frameDrawn === frameNow) return;
    frameDrawn = frameNow;
    reflect(...args);
  };
  group.add(glass);
  colliders.push({ x, z, hx: width / 2 + 0.2, hz: 0.35, angle: yaw });
  return () => frameNow++;
}

function heather(random) {
  const parts = [];
  for (let k = 0; k < 4; k++) {
    const h = 0.27 + random() * 0.18, x = 0.085 * Math.cos(2.4 * k), z = 0.085 * Math.sin(2.4 * k);
    const stem = new THREE.CylinderGeometry(0.003, 0.006, h, 3, 1, true);
    parts.push(paint(stem.translate(x, h / 2, z), 0x404c32, random));
    for (let i = 0; i < 5; i++) {
      const bud = new THREE.OctahedronGeometry(0.027 - i * 0.003);
      bud.scale(1, 1.36, 1).translate(x + 0.012 * Math.cos(i * 2.4), h - i * 0.028, z + 0.012 * Math.sin(i * 2.4));
      parts.push(paint(bud, new THREE.Color().setScalar(1.65 - i * 0.29), random, 0.26));
    }
  }
  return mergeGeometries(parts);
}

function grass(random, height, blocked) {
  const blades = [], shades = [];
  const [root, tip] = COLORS.blade.map((c) => new THREE.Color(c));
  for (let k = 0; k < 10; k++) {
    const a = k * 2.4 + random(), lean = 0.03 + random() * 0.15, tall = 0.12 + random() * 0.2, w = 0.009 + random() * 0.012;
    const cx = Math.cos(a) * 0.08, cz = Math.sin(a) * 0.08, tx = Math.cos(a) * lean, tz = Math.sin(a) * lean;
    blades.push(cx - Math.sin(a) * w, 0, cz + Math.cos(a) * w, cx + Math.sin(a) * w, 0, cz - Math.cos(a) * w, cx + tx, tall, cz + tz);
    shades.push(root.r, root.g, root.b, root.r, root.g, root.b, tip.r, tip.g, tip.b);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(blades, 3));
  geometry.setAttribute("normal", new THREE.Float32BufferAttribute(blades.map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(shades, 3));
  const time = { value: 0 };
  const material = new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.9 });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.time = time;
    shader.vertexShader = "uniform float time;\n" + shader.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
      vec2 root = instanceMatrix[3].xz;
      float gust = sin(time * 1.6 + root.x * 0.73 + root.y * 0.56) + 0.5 * sin(time * 2.9 + root.x * 1.3);
      transformed.xz -= vec2(0.75, 0.26) * (gust + 0.75) * 0.06 * pow(max(0.0, position.y / 0.3), 1.5);`);
  };
  const count = 18300, mesh = new THREE.InstancedMesh(geometry, material, count), matrix = new THREE.Matrix4(), color = new THREE.Color();
  const flowers = COLORS.flowers.map((c) => new THREE.Color(c));
  const stems = heather(random), patches = [];
  let placed = 0;
  while (placed < count) {
    const a = random() * Math.PI * 2, r = PLAZA + 0.17 + random() ** 1.22 * (BOUNDS + 3 - PLAZA);
    const x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (blocked(x, z) || random() > THREE.MathUtils.smoothstep(r, PLAZA, PLAZA + 3)) continue;
    const size = 0.65 + random() * 0.68 + 0.21 * Math.sin(x * 2.7 + Math.sin(z * 0.5) * 2) * Math.cos(z * 0.88);
    matrix.compose(new THREE.Vector3(x, height(x, z) - 0.02, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), random() * 6.28), new THREE.Vector3(size, size * (0.8 + random() * 0.5), size));
    mesh.setMatrixAt(placed, matrix);
    const gold = 0.54 + 0.46 * Math.cos(x * 0.66 + 1.8 * Math.sin(z));
    mesh.setColorAt(placed, color.setRGB(0.17 + gold, 0.69 + 0.4 * random(), 0.8 - gold * 0.58));
    const patch = Math.cos(x * 1.75 + 0.58 * Math.sin(z * 2.44)) * Math.sin(z * 1.87 + x);
    if (patch > 0.59 && random() < 0.32) {
      const tint = Math.floor((1 + Math.cos(x * 3 - z * 0.47)) * flowers.length / 2);
      patches.push([placed, flowers[tint % flowers.length]]);
    }
    placed++;
  }
  const blooms = new THREE.InstancedMesh(stems, material, patches.length);
  patches.forEach(([index, tint], i) => {
    mesh.getMatrixAt(index, matrix);
    blooms.setMatrixAt(i, matrix);
    blooms.setColorAt(i, tint);
  });
  mesh.receiveShadow = true;
  blooms.receiveShadow = true;
  mesh.add(blooms);
  return { mesh, update: (t) => (time.value = t) };
}

export function createWorld() {
  const random = seeded(7), group = new THREE.Group(), parts = [], colliders = [];
  const { centre } = hall();
  const land = terrain(random, [[centre.x, centre.z, 7.5], [FIRE.x, FIRE.z, 2.5]]);
  const { height } = land;
  plaza(random, height, parts);
  longhouse(random, height, parts, colliders);
  fence(random, height, parts, colliders);
  menhirs(random, height, parts, colliders);
  const fire = campfire(random, height, parts, colliders, group);
  shingle(seeded(821), height, parts);
  const tick = mirror(random, parts, colliders, group);
  const clear = (x, z, margin) => Math.hypot(x, z) > PLAZA + margin && pathDistance(x, z) > 0.9 + margin && centre.distanceTo(new THREE.Vector3(x, 0, z)) > 6 + margin && Math.hypot(x - FIRE.x, z - FIRE.z) > 1.3 + margin;
  for (let i = 0; i < 130; i++) {
    const a = random() * Math.PI * 2, r = 12.5 + Math.pow(random(), 0.7) * 26, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 1.8) || height(x, z) < SEA + 0.65 || z > Math.abs(x) * 0.85) continue;
    const tree = random() < 0.62 ? pine(random) : broadleaf(random);
    parts.push(place(tree.geometry, { x, y: height(x, z) - 0.05, z, ry: random() * 6.28 }));
    colliders.push({ x, z, r: tree.radius + 0.1 });
  }
  for (let i = 0; i < 70; i++) {
    const a = random() * Math.PI * 2, r = PLAZA + 1.5 + random() * 26, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 0.6) || height(x, z) < SEA - 0.1) continue;
    const size = 0.12 + Math.pow(random(), 2.2) * 0.8;
    parts.push(rock(random, size, x, height(x, z), z));
    for (let k = 0; k < 2 && size > 0.4; k++) parts.push(rock(random, size * 0.35, x + (random() - 0.5) * size * 3, height(x, z), z + (random() - 0.5) * size * 3));
    if (size > 0.3) colliders.push({ x, z, r: size * 1.1 });
  }
  for (let i = 0; i < 40; i++) {
    const a = random() * Math.PI * 2, r = PLAZA + 2 + random() * 9, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 0.5) || height(x, z) < SEA + 0.45) continue;
    for (let k = 0; k < 3; k++) parts.push(paint(place(roughen(new THREE.IcosahedronGeometry(0.28 + random() * 0.18, 0), random, 0.1), { x: x + (random() - 0.5) * 0.5, y: height(x, z) + 0.15, z: z + (random() - 0.5) * 0.5, sy: 0.75 }), COLORS.needles[Math.floor(random() * 3)], random, 0.12));
  }
  const statics = new THREE.Mesh(mergeGeometries(parts), new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.9 }));
  statics.castShadow = statics.receiveShadow = true;
  const meadow = grass(random, height, (x, z) => height(x, z) < SEA + 0.3 || !clear(x, z, 0.1) || colliders.some((c) => (c.r ? Math.hypot(x - c.x, z - c.z) < c.r * 0.8 : false)));
  const tide = fjord(group, seeded(137), height, longship(seeded(23)), islands(seeded(341)));
  group.add(land.mesh, pathRibbon(random, height), statics, meadow.mesh);
  const environment = new THREE.Scene();
  environment.add(sky());
  return {
    group, environment, height, colliders, bounds: BOUNDS, wade: tide.wade,
    update(time) {
      meadow.update(time);
      tide.update(time);
      fire(time);
      tick();
    },
  };
}
