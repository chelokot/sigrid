import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { Reflector } from "three/addons/objects/Reflector.js";

export const HORIZON = new THREE.Color(0xd6c6a2);
const ZENITH = new THREE.Color(0x9fa8ad);
const SUN = new THREE.Vector3(-0.45, 0.32, 0.83).normalize();
const PLAZA = 3.4;
const BOUNDS = 31;
const PATH = new THREE.CatmullRomCurve3([[0, -3.1], [0.5, -6.2], [2.4, -9.3], [5.0, -12.1], [7.0, -14.2]].map(([x, z]) => new THREE.Vector3(x, 0, z)));
const PATH_POINTS = PATH.getSpacedPoints(80);
const HALL = { length: 9.0, width: 5.2, wall: 1.9, ridge: 4.6 };
const FIRE = new THREE.Vector3(-5.2, 0, 4.2);
const MIRROR = { x: 2.5, z: -2.3, width: 1.1, height: 2.0 };
const RUNE = { x: -2.6, z: -2.2 };
const COLORS = {
  grass: 0x6b7038, moss: 0x7d7640, slope: 0x5d5a34, dirt: 0x7a6147, stone: 0x77726b, granite: 0x6b6660, lichen: 0x74784a, bark: 0x4a3326, birch: 0xd8d2c4,
  needles: [0x3f5e33, 0x4d6b3a, 0x56733c], leaves: [0x6f8a3a, 0x8a9440, 0xa39a3c], wood: 0x6b4a30, plank: 0x7d5a3a, thatch: 0x9c8452, door: 0x3e2a1c, iron: 0x3a3a3c,
  cloud: 0xf4efe4, flame: 0xffa040, blade: [0x55632c, 0x93a048], flowers: [0xe8d27a, 0xd98a8a, 0xb7a3de, 0xf2efe6],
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
    return THREE.MathUtils.smoothstep(r, 6, 18) * (hills + 0.8) + THREE.MathUtils.smoothstep(r, 30, 44) * 9;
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
    color.multiplyScalar(0.9 + 0.2 * random());
    for (let k = 0; k < 3; k++) colors.push(color.r, color.g, color.b);
  }
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.95 }));
  mesh.receiveShadow = true;
  return { mesh, height };
}

function sky() {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { horizon: { value: HORIZON }, zenith: { value: ZENITH }, sun: { value: SUN } },
    vertexShader: "varying vec3 vDirection; void main() { vDirection = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: "uniform vec3 horizon; uniform vec3 zenith; uniform vec3 sun; varying vec3 vDirection; void main() { float h = clamp(vDirection.y, 0.0, 1.0); vec3 color = mix(horizon, zenith, pow(h, 0.6)); float glow = pow(max(dot(normalize(vDirection), sun), 0.0), 24.0); gl_FragColor = vec4(color + vec3(1.0, 0.82, 0.6) * glow * 0.55, 1.0);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}",
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(55, 32, 16), material);
  dome.onBeforeRender = (renderer, scene, camera) => dome.matrixWorld.setPosition(camera.position);
  return dome;
}

function plaza(random, height, parts) {
  const rings = [[0, 0.55, 1], [0.6, 1.35, 7], [1.42, 2.3, 12], [2.38, PLAZA, 17]];
  for (const [inner, outer, count] of rings) {
    const turn = random() * Math.PI;
    for (let i = 0; i < count; i++) {
      const a0 = turn + (i / count) * Math.PI * 2 + 0.035, a1 = turn + ((i + 1) / count) * Math.PI * 2 - 0.035;
      const shape = new THREE.Shape();
      if (inner === 0) {
        for (let k = 0; k < 7; k++) shape[k ? "lineTo" : "moveTo"](Math.cos((k / 7) * Math.PI * 2) * outer, Math.sin((k / 7) * Math.PI * 2) * outer);
      } else {
        const r0 = inner + 0.04, r1 = outer - 0.04, steps = 3;
        for (let k = 0; k <= steps; k++) { const a = a0 + ((a1 - a0) * k) / steps; shape[k ? "lineTo" : "moveTo"](Math.cos(a) * r1, Math.sin(a) * r1); }
        for (let k = steps; k >= 0; k--) { const a = a0 + ((a1 - a0) * k) / steps; shape.lineTo(Math.cos(a) * r0, Math.sin(a) * r0); }
      }
      const slab = new THREE.ExtrudeGeometry(shape, { depth: 0.1 + 0.03 * random(), bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.025, bevelSegments: 1 });
      slab.rotateX(Math.PI / 2);
      place(slab, { y: -0.012 + 0.008 * random(), rx: (random() - 0.5) * 0.02, rz: (random() - 0.5) * 0.02 });
      parts.push(paint(slab, COLORS.stone, random, 0.14));
    }
  }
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
      const color = dirt.clone().multiplyScalar(0.85 + 0.25 * random());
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
  const size = 1.3 + random() * 1.1, parts = [paint(new THREE.CylinderGeometry(0.07, 0.13, 1.4, 6).translate(0, 0.7, 0), COLORS.bark, random)];
  const tiers = 4 + Math.floor(random() * 2);
  for (let k = 0; k < tiers; k++) {
    const f = k / tiers, cone = roughen(new THREE.ConeGeometry(1.05 - f * 0.75, 1.25 - f * 0.3, 7 + Math.floor(random() * 2), 1), random, 0.14);
    parts.push(paint(place(cone, { y: 1.15 + k * 0.62, ry: random() * 3, rx: (random() - 0.5) * 0.1 }), COLORS.needles[Math.floor(random() * 3)], random, 0.1));
  }
  return { geometry: mergeGeometries(parts).scale(size, size * (0.9 + random() * 0.3), size), radius: 0.16 * size };
}

function broadleaf(random) {
  const size = 1.1 + random() * 0.8, birch = random() < 0.45, parts = [];
  parts.push(paint(roughen(new THREE.CylinderGeometry(0.06, 0.11, 2.2, 6, 3).translate(0, 1.1, 0), random, 0.05), birch ? COLORS.birch : COLORS.bark, random, 0.12));
  const leaves = COLORS.leaves[Math.floor(random() * 3)];
  for (let k = 0; k < 5; k++) {
    const a = random() * Math.PI * 2, r = k ? 0.45 + random() * 0.25 : 0, blob = roughen(new THREE.IcosahedronGeometry(0.62 + random() * 0.3, 1), random, 0.16);
    parts.push(paint(place(blob, { x: Math.cos(a) * r, y: 2.3 + (k ? random() * 0.7 : 0.6), z: Math.sin(a) * r, sy: 0.8 }), leaves, random, 0.12));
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
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2 + 0.2, x = Math.cos(a) * 9.5, z = Math.sin(a) * 9.5;
    if (pathDistance(x, z) < 2.2) continue;
    const tall = 1.6 + random() * 1.1, stone = roughen(new THREE.BoxGeometry(0.7, tall, 0.4, 1, 3, 1), random, 0.12);
    stone.attributes.position.array.forEach((_, j, array) => { if (j % 3 !== 1) array[j] *= 1 - 0.3 * Math.max(0, array[j - (j % 3) + 1] / tall + 0.2); });
    parts.push(paint(place(stone, { x, y: height(x, z) + tall / 2 - 0.1, z, ry: -a + Math.PI / 2, rz: (random() - 0.5) * 0.1 }), COLORS.granite, random, 0.1));
    colliders.push({ x, z, r: 0.45 });
  }
  const rune = new THREE.BoxGeometry(0.55, 1.9, 0.28, 1, 3, 1);
  rune.attributes.position.array.forEach((_, i, a) => { if (i % 3 !== 1) a[i] *= 1 - 0.18 * Math.max(0, a[i - (i % 3) + 1]); });
  parts.push(paint(place(rune, { x: RUNE.x, y: 0.9, z: RUNE.z, rx: 0.04, ry: 0.6, rz: -0.05 }), COLORS.granite, random, 0.06));
  colliders.push({ x: RUNE.x, z: RUNE.z, r: 0.4 });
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
  const flame = new THREE.Group(), material = new THREE.MeshBasicMaterial({ color: COLORS.flame, fog: true });
  for (const [r, h, dx] of [[0.2, 0.62, 0], [0.13, 0.42, 0.1], [0.12, 0.38, -0.09]]) {
    const cone = new THREE.Mesh(new THREE.ConeGeometry(r, h, 5), material);
    cone.position.set(dx, h / 2, dx * 0.5);
    flame.add(cone);
  }
  flame.position.set(FIRE.x, y + 0.12, FIRE.z);
  const light = new THREE.PointLight(0xff8a3a, 6, 7, 1.6);
  light.position.set(FIRE.x, y + 0.7, FIRE.z);
  group.add(flame, light);
  return (time) => {
    const flicker = 0.8 + 0.12 * Math.sin(time * 13) + 0.08 * Math.sin(time * 29 + 1.3);
    flame.scale.set(1, flicker, 1);
    flame.rotation.y = time * 0.7;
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

function grass(random, height, blocked) {
  const blades = [], shades = [];
  const [root, tip] = COLORS.blade.map((c) => new THREE.Color(c));
  for (let k = 0; k < 5; k++) {
    const a = (k / 5) * Math.PI * 2 + random(), lean = 0.05 + random() * 0.08, tall = 0.22 + random() * 0.2, w = 0.035;
    const cx = Math.cos(a) * 0.05, cz = Math.sin(a) * 0.05, tx = Math.cos(a) * lean, tz = Math.sin(a) * lean;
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
      float gust = sin(time * 1.6 + root.x * 0.45 + root.y * 0.3) + 0.5 * sin(time * 2.9 + root.x * 1.3);
      transformed.xz += vec2(0.7, 0.4) * gust * 0.06 * position.y / 0.3;`);
  };
  const count = 18000, mesh = new THREE.InstancedMesh(geometry, material, count), matrix = new THREE.Matrix4(), color = new THREE.Color();
  const flowers = COLORS.flowers.map((c) => new THREE.Color(c));
  let placed = 0;
  while (placed < count) {
    const a = random() * Math.PI * 2, r = PLAZA + 0.25 + Math.sqrt(random()) * (BOUNDS + 3 - PLAZA);
    const x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (blocked(x, z) || random() > THREE.MathUtils.smoothstep(r, PLAZA, PLAZA + 3)) continue;
    const size = 0.7 + random() * 0.7;
    matrix.compose(new THREE.Vector3(x, height(x, z) - 0.02, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), random() * 6.28), new THREE.Vector3(size, size * (0.8 + random() * 0.5), size));
    mesh.setMatrixAt(placed, matrix);
    mesh.setColorAt(placed, random() < 0.025 ? flowers[Math.floor(random() * flowers.length)] : color.setHSL(0, 0, 0.8 + random() * 0.4));
    placed++;
  }
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  return { mesh, update: (t) => (time.value = t) };
}

function clouds(random) {
  const parts = [];
  for (let i = 0; i < 14; i++) {
    const a = random() * Math.PI * 2, r = 22 + random() * 16, x = Math.cos(a) * r, z = Math.sin(a) * r, y = 20 + random() * 8;
    for (let k = 0; k < 5; k++) parts.push(paint(place(new THREE.IcosahedronGeometry(1.6 + random() * 1.4, 0), { x: x + (random() - 0.5) * 6, y: y + random(), z: z + (random() - 0.5) * 3, sy: 0.5 }), COLORS.cloud, random, 0.04));
  }
  const mesh = new THREE.Mesh(mergeGeometries(parts), new THREE.MeshBasicMaterial({ vertexColors: true, fog: false, transparent: true, opacity: 0.9 }));
  return { mesh, update: (t) => (mesh.rotation.y = t * 0.004) };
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
  const tick = mirror(random, parts, colliders, group);
  const clear = (x, z, margin) => Math.hypot(x, z) > PLAZA + margin && pathDistance(x, z) > 0.9 + margin && centre.distanceTo(new THREE.Vector3(x, 0, z)) > 6 + margin && Math.hypot(x - FIRE.x, z - FIRE.z) > 1.3 + margin;
  for (let i = 0; i < 130; i++) {
    const a = random() * Math.PI * 2, r = 12.5 + Math.pow(random(), 0.7) * 26, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 1.8) || Math.abs(r - 9.5) < 1.5) continue;
    const tree = random() < 0.62 ? pine(random) : broadleaf(random);
    parts.push(place(tree.geometry, { x, y: height(x, z) - 0.05, z, ry: random() * 6.28 }));
    colliders.push({ x, z, r: tree.radius + 0.1 });
  }
  for (let i = 0; i < 70; i++) {
    const a = random() * Math.PI * 2, r = PLAZA + 1.5 + random() * 26, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 0.6)) continue;
    const size = 0.12 + Math.pow(random(), 2.2) * 0.8;
    parts.push(rock(random, size, x, height(x, z), z));
    for (let k = 0; k < 2 && size > 0.4; k++) parts.push(rock(random, size * 0.35, x + (random() - 0.5) * size * 3, height(x, z), z + (random() - 0.5) * size * 3));
    if (size > 0.3) colliders.push({ x, z, r: size * 1.1 });
  }
  for (let i = 0; i < 40; i++) {
    const a = random() * Math.PI * 2, r = PLAZA + 2 + random() * 9, x = Math.cos(a) * r, z = Math.sin(a) * r;
    if (!clear(x, z, 0.5)) continue;
    for (let k = 0; k < 3; k++) parts.push(paint(place(roughen(new THREE.IcosahedronGeometry(0.28 + random() * 0.18, 0), random, 0.1), { x: x + (random() - 0.5) * 0.5, y: height(x, z) + 0.15, z: z + (random() - 0.5) * 0.5, sy: 0.75 }), COLORS.needles[Math.floor(random() * 3)], random, 0.12));
  }
  const statics = new THREE.Mesh(mergeGeometries(parts), new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: 0.9 }));
  statics.castShadow = statics.receiveShadow = true;
  const meadow = grass(random, height, (x, z) => !clear(x, z, 0.1) || colliders.some((c) => (c.r ? Math.hypot(x - c.x, z - c.z) < c.r * 0.8 : false)));
  const cloudLayer = clouds(random);
  group.add(sky(), land.mesh, pathRibbon(random, height), statics, meadow.mesh, cloudLayer.mesh);
  const environment = new THREE.Scene();
  environment.add(sky());
  return {
    group, environment, height, colliders, bounds: BOUNDS,
    update(time) {
      meadow.update(time);
      cloudLayer.update(time);
      fire(time);
      tick();
    },
  };
}
