import * as THREE from "three";
import { FAR, LIMBS, REGION } from "./contact.js";

const v = Array.from({ length: 8 }, () => new THREE.Vector3());
const m = new THREE.Matrix4(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), scale = new THREE.Vector3();
const GRAVITY = -9.81, GRIP = 14, KNIT = 40, SQUEEZE = 0.45, THIN = 0.02, LOFT = 2.5, BODY = 0x1ff ^ REGION.axe;
const { smoothstep } = THREE.MathUtils;
export const wind = { base: new THREE.Vector3(0.6, 0, -0.5), gust: 0.6, time: 0 };

export function windAt(x, y, z, out) {
  const t = wind.time;
  const g = 0.55 + 0.45 * Math.sin(t * 1.3 + x * 0.7) * Math.sin(t * 0.47 + z * 0.4 + 1.3) + 0.25 * Math.sin(t * 3.7 + x * 2.1 + y * 1.4);
  return out.copy(wind.base).multiplyScalar(1 + wind.gust * (g * 2 - 1)).addScaledVector(v[7].set(Math.sin(t * 2.3 + y * 3), 0.3 * Math.sin(t * 3.1 + x * 4), Math.cos(t * 1.9 + x * 3)), 0.35 * wind.gust * wind.base.length());
}

export class Flesh {
  constructor(asset, skeleton) {
    this.springs = asset.bones.filter((b) => b.jiggle).map((b) => {
      const bone = skeleton.bone(b.name);
      const { frequency, damping, inertia, limit, translate, length } = b.jiggle;
      return { bone, omega: 2 * Math.PI * frequency, damping: damping * 1.25, inertia, reach: length * Math.tan(THREE.MathUtils.degToRad(limit)), translate, length,
        offset: new THREE.Vector3(), velocity: new THREE.Vector3(), last: null, lastVelocity: new THREE.Vector3(), acceleration: new THREE.Vector3(), normal: new THREE.Vector3() };
    });
    this.amount = 1;
  }

  reset() {
    for (const s of this.springs) { s.last = null; s.offset.set(0, 0, 0); s.velocity.set(0, 0, 0); s.acceleration.set(0, 0, 0); s.lastVelocity.set(0, 0, 0); }
  }

  update(dt) {
    for (const s of this.springs) {
      const goal = v[0].set(0, s.length, 0).applyMatrix4(s.bone.matrixWorld);
      const at = v[1].setFromMatrixPosition(s.bone.matrixWorld);
      s.normal.copy(goal).sub(at).normalize();
      if (!s.last) { s.last = goal.clone(); s.lastVelocity.set(0, 0, 0); continue; }
      const speed = v[2].copy(goal).sub(s.last).divideScalar(dt);
      s.last.copy(goal);
      const raw = v[3].copy(speed).sub(s.lastVelocity).divideScalar(dt).clampLength(0, 70);
      s.lastVelocity.copy(speed);
      s.acceleration.lerp(raw, 1 - Math.exp(-dt / 0.028));
      const steps = Math.ceil(dt * 240), h = dt / steps;
      for (let i = 0; i < steps; i++) {
        const k = s.omega * s.omega;
        const force = v[4].copy(s.offset).multiplyScalar(-k).addScaledVector(s.normal, -6 * k * s.offset.dot(s.normal)).addScaledVector(s.acceleration, -s.inertia);
        s.velocity.addScaledVector(force, h).multiplyScalar(1 / (1 + 2 * s.damping * s.omega * h));
        s.offset.addScaledVector(s.velocity, h);
      }
      const size = s.offset.length();
      const shown = v[5].copy(s.offset).multiplyScalar(size > 1e-7 ? this.amount * s.reach * Math.tanh(size / s.reach) / size : 0);
      const swing = q.setFromUnitVectors(v[6].copy(goal).sub(at).normalize(), v[3].copy(goal).add(shown).sub(at).normalize());
      s.bone.parent.matrixWorld.decompose(v[2], q2, scale);
      const world = s.bone.getWorldQuaternion(new THREE.Quaternion());
      s.bone.quaternion.copy(q2.invert().multiply(swing).multiply(world));
      s.bone.position.copy(s.bone.parent.worldToLocal(at.addScaledVector(shown, s.translate)));
      s.bone.updateMatrixWorld(true);
    }
  }
}

export function approach(state, goal, pace, dt) {
  const fade = Math.exp(-pace * dt), gap = state.at - goal, drift = (state.speed + pace * gap) * dt;
  state.at = goal + (gap + drift) * fade; state.speed = (state.speed - pace * drift) * fade;
  return state.at;
}

export class Chain {
  constructor(skeleton, hull, name, count, { pull, damping, air, margin, reach, lay = 0 }) {
    this.bones = Array.from({ length: count }, (_, i) => skeleton.bone(`${name}_${i}`));
    const nodes = Array.from({ length: count + 1 }, (_, i) => i / count);
    Object.assign(this, { damping, air, lay, pull: nodes.map((t) => THREE.MathUtils.lerp(...pull, t)), reach: nodes.map((t) => reach * t) });
    this.anchors = [skeleton.bone("head"), skeleton.bone("spine_03")];
    this.homes = this.bones.map((bone) => new THREE.Vector3().setFromMatrixPosition(bone.rest.world)).concat(new THREE.Vector3(0, this.bones.at(-1).length, 0).applyMatrix4(this.bones.at(-1).rest.world));
    [this.P, this.O, this.V, this.G, this.S] = Array.from({ length: 5 }, () => new Float32Array((count + 1) * 3));
    this.berth = Array.from({ length: 2 * count + 1 }, (_, k) => {
      const { x, y, z } = v[0].copy(this.homes[k >> 1]).lerp(this.homes[(k + 1) >> 1], 0.5);
      return Math.max(0.004, Math.min(margin * (1.25 - 0.275 * k / count), hull.distance(x, y, z, BODY)));
    });
    this.arch = this.homes.map((home, i) => (i < 2 ? 0 : home.distanceTo(this.homes[i - 2]) * 0.96));
    this.sag = new THREE.Vector3(); this.touched = new Uint8Array(count + 1);
    this.fresh = true;
  }

  goals() {
    const { bones, G, homes, anchors, lay } = this, last = bones.length;
    for (const bone of bones) { bone.position.copy(bone.rest.position); bone.quaternion.copy(bone.rest.quaternion); }
    bones[0].updateMatrixWorld(true);
    const [near, far] = anchors.map((bone) => bone.rest.world.clone().invert().premultiply(bone.matrixWorld));
    homes.forEach((home, i) => { const share = lay * smoothstep(i / last, 0.12, 0.42); v[0].copy(home).applyMatrix4(near).lerp(v[1].copy(home).applyMatrix4(far), share).toArray(G, i * 3); });
    this.sag.set(0, -GRAVITY, 0).transformDirection(lay ? far : near).multiplyScalar(-GRAVITY).add(v[0].set(0, GRAVITY, 0));
  }

  clear(hull, touched) {
    const { P, berth } = this;
    for (let k = 3; k < berth.length; k++) {
      const i = k >> 1, j = (k + 1) >> 1, [x, y, z] = [0, 1, 2].map((c) => (P[i * 3 + c] + P[j * 3 + c]) / 2), deep = berth[k] - hull.distance(x, y, z, BODY);
      if (deep <= 0 || deep > berth[k] + THIN) continue;
      const need = deep * Math.min(1, deep / (SQUEEZE * berth[k]));
      for (const at of i < 2 ? [j] : [i, j]) { const part = need * (i === j ? 0.5 : i < 2 ? 2 : 1); P[at * 3] += hull.normal.x * part; P[at * 3 + 1] += hull.normal.y * part; P[at * 3 + 2] += hull.normal.z * part; touched[at] = 1; }
    }
  }

  tighten() {
    const { P, bones } = this;
    for (let i = 2; i <= bones.length; i++) {
      const a = (i - 1) * 3, b = i * 3, dx = P[b] - P[a], dy = P[b + 1] - P[a + 1], dz = P[b + 2] - P[a + 2];
      const f = bones[i - 1].length / Math.max(Math.hypot(dx, dy, dz), 1e-6) - 1, wa = i === 2 ? 0 : 0.5, wb = 1 - wa;
      P[a] -= dx * f * wa; P[a + 1] -= dy * f * wa; P[a + 2] -= dz * f * wa;
      P[b] += dx * f * wb; P[b + 1] += dy * f * wb; P[b + 2] += dz * f * wb;
    }
    for (let i = 2; i <= bones.length; i++) {
      const a = (i - 2) * 3, b = i * 3, dx = P[b] - P[a], dy = P[b + 1] - P[a + 1], dz = P[b + 2] - P[a + 2];
      const f = 0.5 * (this.arch[i] / Math.max(Math.hypot(dx, dy, dz), 1e-6) - 1), wa = i < 4 ? 0 : 0.5, wb = 1 - wa;
      if (f <= 0) continue;
      P[a] -= dx * f * wa; P[a + 1] -= dy * f * wa; P[a + 2] -= dz * f * wa;
      P[b] += dx * f * wb; P[b + 1] += dy * f * wb; P[b + 2] += dz * f * wb;
    }
  }

  step(h, share, hull) {
    const { P, O, V, G, S, pull, damping, air, sag, reach } = this, n = pull.length, { touched } = this;
    const goal = (j) => S[j] + (G[j] - S[j]) * share, moving = (j) => (G[j] - S[j]) / this.span;
    O.set(P); touched.fill(0);
    for (let j = 0; j < 6; j++) P[j] = goal(j);
    for (let i = 2; i < n; i++) {
      windAt(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], v[3]);
      const up = P[i * 3 + 1] - goal(i * 3 + 1), away = Math.hypot(P[i * 3] - goal(i * 3), up > 0 ? up * LOFT : up, P[i * 3 + 2] - goal(i * 3 + 2)) / reach[i];
      const stiff = pull[i] * pull[i] * (1 + 6 * Math.min(away, 1.6) ** 4), rub = 2 * damping * Math.sqrt(stiff);
      for (let c = 0, j = i * 3; c < 3; c++, j++) {
        V[j] = (V[j] + h * (stiff * (goal(j) - P[j]) + rub * moving(j) + sag.getComponent(c) + air * v[3].getComponent(c))) / (1 + h * (rub + air + h * stiff));
        P[j] += V[j] * h;
      }
    }
    for (let round = 0; round < 3; round++) { this.tighten(); this.clear(hull, touched); }
    for (let j = 6; j < n * 3; j++) { V[j] = (P[j] - O[j]) / h; if (touched[Math.floor(j / 3)]) V[j] = moving(j) + (V[j] - moving(j)) * Math.exp(-GRIP * h); }
    const knit = 1 - Math.exp(-KNIT * h);
    for (let j = 0; j < 6; j++) V[j] = moving(j);
    for (let j = 6; j < n * 3; j++) V[j] += (0.5 * (V[j - 3] + V[Math.min(j + 3, n * 3 - 3 + j % 3)]) - V[j]) * knit;
  }

  update(dt, hull) {
    const { P, V, G, S, bones } = this, steps = Math.max(1, Math.ceil(dt * 240));
    S.set(G); this.goals(); this.span = dt;
    if (this.fresh) { P.set(G); S.set(G); V.fill(0); this.fresh = false; }
    this.clear(hull, this.touched);
    for (let k = 1; k <= steps; k++) this.step(dt / steps, k / steps, hull);
    bones.forEach((bone, i) => {
      const at = v[0].fromArray(P, i * 3), next = v[1].fromArray(P, i * 3 + 3).sub(at).normalize();
      const world = bone.getWorldQuaternion(new THREE.Quaternion());
      const now = v[2].set(0, 1, 0).applyQuaternion(world);
      q.setFromUnitVectors(now, next);
      bone.parent.getWorldQuaternion(q2);
      bone.quaternion.copy(q2.invert().multiply(q).multiply(world));
      bone.position.copy(bone.parent.worldToLocal(at));
      bone.updateMatrixWorld(true);
    });
  }
}

export const quality = { rate: 240, fine: 3, rounds: 3, contacts: 6, patience: 14, substep: 1 / 600, thorough: true };

const LEGS = REGION.leg_l | REGION.leg_r, WELL = 0.08, LAP = 0.44, CLEAR = 0.014, RISE = 0.02, OUT = 120, BACK = 14, TURN = 45, YIELD = 1 - Math.cos(0.52 / 2);

export class Fabric {
  skin() {
    const { G, rest, skinIndex, skinWeight } = this, { bones, rig } = this.skeleton;
    this.used ??= [...new Set([...skinIndex, ...(this.thighs ?? [])])];
    this.matrices ??= Object.fromEntries(this.used.map((b) => [b, new THREE.Matrix4()]));
    for (const b of this.used) this.matrices[b].multiplyMatrices(bones[b].matrixWorld, rig.boneInverses[b]);
    for (let i = 0; i < this.count; i++) {
      const x = rest[i * 3], y = rest[i * 3 + 1], z = rest[i * 3 + 2];
      let X = 0, Y = 0, Z = 0;
      for (let k = i * 4; k < i * 4 + 4; k++) {
        const w = skinWeight[k];
        if (w === 0) continue;
        const e = this.matrices[skinIndex[k]].elements;
        X += w * (e[0] * x + e[4] * y + e[8] * z + e[12]);
        Y += w * (e[1] * x + e[5] * y + e[9] * z + e[13]);
        Z += w * (e[2] * x + e[6] * y + e[10] * z + e[14]);
      }
      G[i * 3] = X; G[i * 3 + 1] = Y; G[i * 3 + 2] = Z;
    }
  }

  along(row) { return row; }

  surface() {
    const { rows, columns, fine, deep } = this;
    this.panels = [];
    this.rims = [];
    const cuts = [...this.cut].sort((a, b) => a - b);
    if (!cuts.length) this.panels.push([0, this.wrap ? columns : columns - 1]);
    else cuts.forEach((c, i) => { const from = c + 1, to = cuts[(i + 1) % cuts.length] + (i + 1 === cuts.length ? columns : 0); this.panels.push([from, to]); });
    const R = (rows - 1) * fine + 1;
    const positions = [], uv = [], index = [], edge = [];
    this.spots = [];
    const beside = [];
    const rest = (r, c) => { const a = Math.min(Math.floor(r), rows - 2), b = Math.floor(c), s = r - a, t = c - b, at = (m, n) => (a + m) * columns + (b + n + columns) % columns; return new THREE.Vector3(...[0, 1, 2].map((k) => (1 - s) * ((1 - t) * this.rest[at(0, 0) * 3 + k] + t * this.rest[at(0, 1) * 3 + k]) + s * ((1 - t) * this.rest[at(1, 0) * 3 + k] + t * this.rest[at(1, 1) * 3 + k]))); };
    for (const [from, to] of this.panels) {
      const C = (to - from) * fine + 1, base = this.spots.length, column = (c) => cuts.length ? from - LAP + c / (C - 1) * (to - from + 2 * LAP) : from + c / fine;
      const grid = Array.from({ length: R }, (_, r) => Array.from({ length: C }, (_, c) => rest(r / fine, Math.min(column(c), this.wrap ? Infinity : columns - 1))));
      const walk = (count, at) => { let sum = 0; return Array.from({ length: count }, (_, i) => (sum += i ? at(i).distanceTo(at(i - 1)) : 0)); };
      const down = Array.from({ length: C }, (_, c) => walk(R, (r) => grid[r][c])), across = grid.map((row) => walk(C, (c) => row[c]));
      for (let r = 0; r < R; r++) for (let c = 0; c < C; c++) {
        this.spots.push([this.along(r / fine, (column(c) + columns) % columns), column(c), from, to]);
        const x = across[r][c], y = down[c][r], side = this.wrap && !cuts.length ? 1 : Math.min(x, across[r][C - 1] - x);
        uv.push(from * 0.1 + x, y); edge.push(Math.min(down[c][R - 1] - y, side));
        beside.push(base + r * C + Math.max(0, c - 1), base + r * C + Math.min(C - 1, c + 1), base + Math.max(0, r - 1) * C + c, base + Math.min(R - 1, r + 1) * C + c);
        if (r + 1 < R && c + 1 < C) { const a = base + r * C + c; index.push(a, a + C, a + 1, a + 1, a + C, a + C + 1); }
      }
      const at = (r, c) => base + r * C + c;
      this.rims.push([...Array.from({ length: R }, (_, r) => [at(r, 0), at(r, 1)]), ...Array.from({ length: C }, (_, c) => [at(R - 1, c), at(R - 2, c)]), ...Array.from({ length: R }, (_, r) => [at(R - 1 - r, C - 1), at(R - 1 - r, C - 2)])]);
    }
    const count = this.spots.length;
    this.beside = new Uint32Array(beside);
    this.table = new Uint16Array(count * 16);
    this.share = new Float32Array(count * 16);
    const cubic = (t) => [(2 * t ** 2 - t ** 3 - t) / 2, (3 * t ** 3 - 5 * t ** 2 + 2) / 2, (4 * t ** 2 - 3 * t ** 3 + t) / 2, (t ** 3 - t ** 2) / 2];
    this.spots.forEach(([r, c, from, to], i) => {
      const r0 = Math.min(Math.floor(r), deep - 2), c0 = Math.max(from, Math.min(Math.floor(c), to - 1));
      const wr = cubic(r - r0), t = c - c0, wc = cuts.length && (c < from || c > to) ? [0, 1 - t, t, 0] : cubic(t);
      for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++) {
        const rr = Math.max(0, Math.min(deep - 1, r0 + a - 1));
        const cc = this.wrap && !cuts.length ? c0 + b - 1 : Math.max(from, Math.min(to, c0 + b - 1));
        this.table[i * 16 + a * 4 + b] = rr * columns + ((cc + columns * 2) % columns);
        this.share[i * 16 + a * 4 + b] = wr[a] * wc[b];
      }
    });
    const g = (this.geometry = new THREE.BufferGeometry());
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(count * 3), 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("normal", new THREE.BufferAttribute(new Float32Array(count * 3), 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setAttribute("fold", new THREE.BufferAttribute(new Float32Array(count * 2), 2).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("edge", new THREE.Float32BufferAttribute(edge, 1));
    g.setIndex(index);
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e5);
    this.spread(); this.shade();
    const { array: at } = g.attributes.position, { array: way } = g.attributes.normal, middle = [0, 2].map((k) => { let sum = 0; for (let i = k; i < at.length; i += 3) sum += at[i]; return sum / count; });
    let outward = 0;
    for (let i = 0; i < at.length; i += 3) outward += way[i] * (at[i] - middle[0]) + way[i + 2] * (at[i + 2] - middle[1]);
    this.facing = Math.sign(outward);
  }

  spread() {
    const { table, share, P } = this, out = this.geometry.attributes.position.array;
    for (let i = 0, n = out.length / 3; i < n; i++) {
      let x = 0, y = 0, z = 0;
      for (let k = i * 16, end = k + 16; k < end; k++) { const s = share[k], j = table[k] * 3; x += s * P[j]; y += s * P[j + 1]; z += s * P[j + 2]; }
      out[i * 3] = x; out[i * 3 + 1] = y; out[i * 3 + 2] = z;
    }
  }

  finish() {
    const { beside, geometry } = this, P = geometry.attributes.position.array, uv = geometry.attributes.uv.array, fold = geometry.attributes.fold.array;
    for (let i = 0; i < fold.length / 2; i++) for (let k = 0; k < 2; k++) {
      const a = beside[i * 4 + k * 2], b = beside[i * 4 + k * 2 + 1], rest = Math.hypot(uv[b * 2] - uv[a * 2], uv[b * 2 + 1] - uv[a * 2 + 1]), now = Math.hypot(P[b * 3] - P[a * 3], P[b * 3 + 1] - P[a * 3 + 1], P[b * 3 + 2] - P[a * 3 + 2]);
      fold[i * 2 + k] += (Math.max(0, 1 - now / rest) - fold[i * 2 + k]) * 0.25;
    }
    for (const name of ["position", "normal", "fold"]) geometry.attributes[name].needsUpdate = true;
    this.hem?.update();
  }

  shade() {
    const out = this.geometry.attributes.position.array, normal = this.geometry.attributes.normal.array, index = this.geometry.index.array;
    normal.fill(0);
    for (let t = 0; t < index.length; t += 3) {
      const a = index[t] * 3, b = index[t + 1] * 3, c = index[t + 2] * 3;
      const ux = out[b] - out[a], uy = out[b + 1] - out[a + 1], uz = out[b + 2] - out[a + 2], wx = out[c] - out[a], wy = out[c + 1] - out[a + 1], wz = out[c + 2] - out[a + 2];
      const nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
      normal[a] += nx; normal[a + 1] += ny; normal[a + 2] += nz;
      normal[b] += nx; normal[b + 1] += ny; normal[b + 2] += nz;
      normal[c] += nx; normal[c + 1] += ny; normal[c + 2] += nz;
    }
    for (let i = 0; i < normal.length; i += 3) { const d = 1 / Math.max(Math.hypot(normal[i], normal[i + 1], normal[i + 2]), 1e-12); normal[i] *= d; normal[i + 1] *= d; normal[i + 2] *= d; }
  }
}

export class Cloth extends Fabric {
  constructor(asset, skeleton, name, { slack, cuts, layer, berth, bend, mass, shear = 0.6, stretch = 1, windy = 1 }) {
    super();
    const { data, shape } = asset.array(`${name}.position`);
    [this.rows, this.columns] = shape;
    this.deep = this.rows;
    this.name = name;
    Object.assign(this, { wrap: true, layer, berth, mass, windy });
    this.rest = Float32Array.from(data);
    this.count = this.rows * this.columns;
    this.P = Float32Array.from(data);
    this.O = Float32Array.from(data);
    this.G = Float32Array.from(data);
    this.last = Float32Array.from(data);
    this.face = new Float32Array(this.count * 3);
    this.begun = new Float32Array(this.count * 3);
    this.eased = new Float32Array(this.count * 3);
    this.D = new Float32Array(this.count * 3);
    this.E = new Float32Array(this.count * 3);
    this.room = new Float32Array(this.count).fill(FAR);
    this.skeleton = skeleton;
    this.skinIndex = asset.array(`${name}.skinIndex`).data;
    this.skinWeight = Float32Array.from(asset.array(`${name}.skinWeight`).data);
    this.thighs = ["thigh_l", "thigh_r"].map((bone) => skeleton.index[bone]);
    this.hung = Float32Array.from({ length: this.count }, (_, i) => { let sum = 0; for (let k = i * 4; k < i * 4 + 4; k++) if (this.thighs.includes(this.skinIndex[k])) { sum += this.skinWeight[k]; this.skinWeight[k] = 0; } return sum; });
    this.away = new Float32Array(this.count * 3);
    this.around = Float32Array.from({ length: this.count * 2 }, (_, i) => { const j = (i >> 1) * 3; return data[j + (i & 1) * 2] / Math.hypot(data[j], data[j + 2]); });
    this.cut = new Set(cuts);
    this.fresh = true;
    const constraints = [];
    const id = (r, c) => r * this.columns + ((c + this.columns) % this.columns);
    const add = (a, b, k, slackness = 1, folds = false) => constraints.push([a, b, k, Math.hypot(...[0, 1, 2].map((i) => this.rest[a * 3 + i] - this.rest[b * 3 + i])) * slackness, folds]);
    const joined = (r, c, span) => {
      if (r > this.rows * 0.46) for (let i = 0; i < span; i++) if (this.cut.has((c + i) % this.columns)) return false;
      return true;
    };
    for (let r = 0; r < this.rows; r++) for (let c = 0; c < this.columns; c++) {
      if (r + 1 < this.rows) add(id(r, c), id(r + 1, c), stretch);
      if (joined(r, c, 1)) {
        add(id(r, c), id(r, c + 1), stretch);
        if (r + 1 < this.rows) { add(id(r, c), id(r + 1, c + 1), shear); add(id(r, c + 1), id(r + 1, c), shear); }
      }
      if (r + 2 < this.rows) add(id(r, c), id(r + 2, c), bend(r / this.rows), 1, true);
      if (joined(r, c, 2)) add(id(r, c), id(r, c + 2), bend(r / this.rows), 1, true);
    }
    this.links = Uint32Array.from({ length: this.count * 4 }, (_, n) => {
      const i = n >> 2, r = Math.floor(i / this.columns), c = i % this.columns, to = [[r, c - 1], [r, c + 1], [r - 1, c], [r + 1, c]][n & 3];
      const severed = (r > this.rows * 0.46 && this.cut.has((Math.min(c, to[1]) + this.columns) % this.columns) && to[1] !== c) || to[0] < 0 || to[0] >= this.rows;
      return severed ? i : id(...to);
    });
    const order = constraints.map((_, i) => i);
    order.sort((a, b) => constraints[a][2] - constraints[b][2]);
    this.A = Uint32Array.from(order, (i) => constraints[i][0] * 3);
    this.B = Uint32Array.from(order, (i) => constraints[i][1] * 3);
    this.K = Float32Array.from(order, (i) => constraints[i][2]);
    this.L = Float32Array.from(order, (i) => constraints[i][3]);
    this.L0 = this.L.slice();
    this.creases = Uint32Array.from(order.map((i, n) => [constraints[i][4], n]).filter(([folds]) => folds), ([, n]) => n);
    this.gap = Float32Array.from({ length: this.count }, (_, i) => slack(Math.floor(i / this.columns) / (this.rows - 1), (i % this.columns) / this.columns));
    this.fine = quality.fine; this.breeze = new Float32Array(this.count * 3);
    this.surface();
  }

  skin() {
    super.skin();
    const { G, rest, hung, around, away, thighs } = this, { bones, rig, index } = this.skeleton;
    const [L, R] = thighs.map((b) => this.matrices[b].elements), front = v[0].set(0, 0, 1).transformDirection(rig.boneInverses[index.pelvis]).transformDirection(bones[index.pelvis].matrixWorld);
    const [raised, lowered] = thighs.map((b) => v[1].setFromMatrixColumn(bones[b].matrixWorld, 1).normalize().dot(front)), tilt = 0.45 * Math.sign(raised - lowered) * smoothstep(Math.abs(raised - lowered), 0.8, 1.4);
    for (let i = 0; i < this.count; i++) {
      if (!hung[i]) continue;
      const x = rest[i * 3], y = rest[i * 3 + 1], z = rest[i * 3 + 2], u = around[i * 2], w = around[i * 2 + 1];
      const share = smoothstep(u + tilt * w, -0.62, 0.62), l = hung[i] * share, r = hung[i] - l, way = v[2];
      for (let k = 0; k < 3; k++) {
        G[i * 3 + k] += (l * L[k] + r * R[k]) * x + (l * L[4 + k] + r * R[4 + k]) * y + (l * L[8 + k] + r * R[8 + k]) * z + l * L[12 + k] + r * R[12 + k];
        way.setComponent(k, (l * L[k] + r * R[k]) * u + (l * L[8 + k] + r * R[8 + k]) * w);
      }
      way.normalize().toArray(away, i * 3);
    }
    this.unfold(L, R, tilt);
  }

  unfold(L, R, tilt) {
    const { G, rest, hung, around, columns, count } = this, e = this.matrices[this.skeleton.index.pelvis].elements, hem = count - columns, at = v[0], way = v[1];
    const pressed = Float32Array.from({ length: columns }, (_, c) => { const a = c * 3, b = (hem + c) * 3; return Math.hypot(G[b] - G[a], G[b + 1] - G[a + 1], G[b + 2] - G[a + 2]) / Math.hypot(rest[b] - rest[a], rest[b + 1] - rest[a + 1], rest[b + 2] - rest[a + 2]); });
    for (let c = 0; c < columns; c++) {
      let sum = 0;
      for (let k = -4; k <= 4; k++) sum += pressed[(c + k + columns) % columns] * (5 - Math.abs(k)) / 25;
      const share = 1 - smoothstep(sum, 0.55, 0.92);
      if (share === 0) continue;
      at.fromArray(G, c * 3);
      for (let i = c + columns; i < count; i += columns) {
        const j = i * 3, o = j - columns * 3, x = rest[j] - rest[o], y = rest[j + 1] - rest[o + 1], z = rest[j + 2] - rest[o + 2];
        const led = hung[i] + (1 - hung[i]) * share * smoothstep(i / columns, 1, 5), left = led * smoothstep(around[i * 2] + tilt * around[i * 2 + 1], -0.62, 0.62), right = led - left, still = 1 - led;
        for (let k = 0; k < 3; k++) way.setComponent(k, (still * e[k] + left * L[k] + right * R[k]) * x + (still * e[4 + k] + left * L[4 + k] + right * R[4 + k]) * y + (still * e[8 + k] + left * L[8 + k] + right * R[8 + k]) * z);
        at.addScaledVector(way.normalize(), Math.hypot(x, y, z));
        G[j] += (at.x - G[j]) * share; G[j + 1] += (at.y - G[j + 1]) * share; G[j + 2] += (at.z - G[j + 2]) * share;
      }
    }
  }

  step(h, k) {
    const { P, O, G, last, A, B, K, L, columns, count, gap, breeze: W, room, face } = this;
    const keep = Math.exp(-1.6 * h);
    for (let i = 0; i < columns; i++) for (let c = 0; c < 3; c++) { const j = i * 3 + c; O[j] = P[j]; P[j] = last[j] * (1 - k) + G[j] * k; }
    for (let i = columns; i < count; i++) {
      const j = i * 3;
      const r = (i / columns) | 0, c = i % columns;
      const left = r * columns + Math.max(c - 1, 0), right = r * columns + Math.min(c + 1, columns - 1), up = i - columns, down = r + 1 < this.rows ? i + columns : i;
      const ax = P[right * 3] - P[left * 3], ay = P[right * 3 + 1] - P[left * 3 + 1], az = P[right * 3 + 2] - P[left * 3 + 2];
      const bx = P[down * 3] - P[up * 3], by = P[down * 3 + 1] - P[up * 3 + 1], bz = P[down * 3 + 2] - P[up * 3 + 2];
      let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
      const n = 1 / Math.max(Math.hypot(nx, ny, nz), 1e-9);
      nx *= n; ny *= n; nz *= n;
      const vx = (P[j] - O[j]) / h, vy = (P[j + 1] - O[j + 1]) / h, vz = (P[j + 2] - O[j + 2]) / h;
      const flow = (W[j] - vx) * nx + (W[j + 1] - vy) * ny + (W[j + 2] - vz) * nz;
      const force = flow * Math.min(Math.abs(flow), 14) * 0.62 / this.mass + flow * 0.7 / this.mass;
      O[j] = P[j]; O[j + 1] = P[j + 1]; O[j + 2] = P[j + 2];
      P[j] += (vx * keep + force * nx * h) * h;
      P[j + 1] += (vy * keep + (force * ny + GRAVITY) * h) * h;
      P[j + 2] += (vz * keep + force * nz * h) * h;
    }
    for (let round = 0; round < quality.rounds; round++) for (let n = 0; n < A.length; n++) {
      const a = A[n], b = B[n];
      const dx = P[b] - P[a], dy = P[b + 1] - P[a + 1], dz = P[b + 2] - P[a + 2];
      const d = Math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9;
      const f = (d - L[n]) / d * K[n];
      const wa = a < columns * 3 ? 0 : 0.5, wb = b < columns * 3 ? 0 : wa === 0 ? 1 : 0.5;
      P[a] += dx * f * wa; P[a + 1] += dy * f * wa; P[a + 2] += dz * f * wa;
      P[b] -= dx * f * wb; P[b + 1] -= dy * f * wb; P[b + 2] -= dz * f * wb;
    }
    for (let i = columns; i < count; i++) {
      const j = i * 3;
      const gx = last[j] * (1 - k) + G[j] * k, gy = last[j + 1] * (1 - k) + G[j + 1] * k, gz = last[j + 2] * (1 - k) + G[j + 2] * k;
      const dx = P[j] - gx, dy = P[j + 1] - gy, dz = P[j + 2] - gz, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (d > gap[i]) { const s = gap[i] / d; P[j] = gx + dx * s; P[j + 1] = gy + dy * s; P[j + 2] = gz + dz * s; }
      P[j + 1] = Math.min(P[j + 1], gy + RISE);
      const deep = room[i] + (P[j] - gx) * face[j] + (P[j + 1] - gy) * face[j + 1] + (P[j + 2] - gz) * face[j + 2];
      if (deep < 0) { P[j] -= deep * face[j]; P[j + 1] -= deep * face[j + 1]; P[j + 2] -= deep * face[j + 2]; }
    }
  }

  heed(held, x, y, z, j, out, back) {
    const size = Math.hypot(x, y, z), stay = 1 - back;
    held[j] *= stay; held[j + 1] *= stay; held[j + 2] *= stay;
    if (size < 1e-7) return;
    const owed = (1 - (held[j] * x + held[j + 1] * y + held[j + 2] * z) / size ** 2) * out;
    if (owed > 0) { held[j] += x * owed; held[j + 1] += y * owed; held[j + 2] += z * owed; }
  }

  guide(hull, dt) {
    const { G, away, count, columns, layer } = this, { normal } = hull, near = (this.near ??= new Int32Array(count).fill(-1)), { D, E } = this;
    const { rest } = this, e = this.matrices[this.skeleton.index.pelvis].elements;
    if (this.fresh) { near.fill(-1); this.beat = 0; }
    this.beat++;
    for (let j = 0; j < count * 3; j += 3) for (let k = 0; k < 3; k++) { const rigid = e[k] * rest[j] + e[4 + k] * rest[j + 1] + e[8 + k] * rest[j + 2] + e[12 + k]; D[j + k] = G[j + k] - rigid; G[j + k] = rigid; }
    const { begun } = this;
    begun.set(D);
    for (let round = 0, last = quality.contacts - 1; round <= last; round++) {
      for (let i = columns; i < count; i++) {
        const j = i * 3, x = G[j] + D[j], y = G[j + 1] + D[j + 1], z = G[j + 2] + D[j + 2];
        let gap = FAR;
        if (round === 0 && (near[i] < 0 || ((i + this.beat) & 3) === 0)) { gap = hull.distance(x, y, z, 0x1ff, layer); near[i] = hull.near; } else if (near[i] >= 0) { gap = hull.trace(x, y, z, near[i], layer); near[i] = hull.near; }
        let need = (CLEAR - gap) * smoothstep(i / columns, 0.5, 3);
        if (need <= 0) continue;
        if (round < 3 && !(hull.region[near[i]] & LIMBS) && gap < -0.012) {
          const inside = (step) => hull.distance(x + away[j] * step, y + away[j + 1] * step, z + away[j + 2] * step, 0x1ff ^ LIMBS, layer) < CLEAR;
          let step = 0.015;
          while (step < 0.16 && inside(step)) step += 0.015;
          for (let half = 0.0075; half > 0.001; half /= 2) step += inside(step - half) ? 0 : -half;
          if (step < 0.16) { for (let k = 0; k < 3; k++) D[j + k] += away[j + k] * step; near[i] = hull.near < 0 ? near[i] : hull.near; continue; }
        }
        need = hull.yielding(x, y, z, need, CLEAR, layer);
        if (hull.region[hull.near] & LIMBS) normal.set(-away[j], -away[j + 1], -away[j + 2]);
        D[j] += normal.x * need; D[j + 1] += normal.y * need; D[j + 2] += normal.z * need;
      }
      for (let pass = round < last ? 3 : 1; pass > 0; pass--) {
        E.set(D.subarray(0, columns * 3));
        for (let i = columns; i < count; i++) {
          const c = i % columns, left = i - c + (c + columns - 1) % columns, right = i - c + (c + 1) % columns, down = i + columns < count ? i + columns : i;
          for (let k = 0; k < 3; k++) E[i * 3 + k] = 0.4 * D[i * 3 + k] + 0.15 * (D[left * 3 + k] + D[right * 3 + k] + D[(i - columns) * 3 + k] + D[down * 3 + k]);
        }
        D.set(E);
      }
    }
    for (let j = 0; j < count * 3; j++) G[j] += D[j];
    for (let round = 0; round < (quality.thorough ? 2 : 1); round++) {
      const height = this.bulge(hull, round ? 0.03 : 0.10);
      for (let i = columns; i < count; i++) for (let k = 0; k < 3; k++) { const rise = away[i * 3 + k] * height[i] * smoothstep(i / count, 0.25, 0.5); G[i * 3 + k] += rise; D[i * 3 + k] += rise; }
    }
    for (let j = 0; j < count * 3; j++) G[j] -= D[j];
    const { eased, fresh } = this, [out, back, turn] = [OUT, BACK, TURN].map((pace) => (fresh ? 1 : 1 - Math.exp(-pace * dt)));
    for (let j = columns * 3; j < count * 3; j += 3) {
      this.heed(eased, D[j] - begun[j], D[j + 1] - begun[j + 1], D[j + 2] - begun[j + 2], j, out, back);
      for (let k = j; k < j + 3; k++) D[k] = begun[k] + eased[k];
    }
    for (let j = 0; j < count * 3; j++) G[j] += D[j];
    const { face, room } = this;
    for (let i = columns; i < count; i++) {
      const j = i * 3;
      const limb = near[i] >= 0 && hull.region[near[i]] & LIMBS, known = near[i] >= 0;
      const free = known ? Math.min(FAR, (limb ? hull.distance(G[j], G[j + 1], G[j + 2], 0x1ff ^ LIMBS, layer) : hull.trace(G[j], G[j + 1], G[j + 2], near[i], layer)) - this.berth - 0.005) : FAR;
      room[i] += (free - room[i]) * (free < room[i] ? out : back);
      if (known) for (let k = 0; k < 3; k++) face[j + k] += (normal.getComponent(k) - face[j + k]) * turn;
    }
  }

  even(D, passes) {
    const { E, links, columns, count } = this;
    for (; passes > 0; passes--) {
      for (let i = columns; i < count; i++) for (let k = 0; k < 3; k++) E[i * 3 + k] = 0.4 * D[i * 3 + k] + 0.15 * (D[links[i * 4] * 3 + k] + D[links[i * 4 + 1] * 3 + k] + D[links[i * 4 + 2] * 3 + k] + D[links[i * 4 + 3] * 3 + k]);
      D.set(E.subarray(columns * 3), columns * 3);
    }
  }

  bulge(hull, limit) {
    const { G, away, links, count, columns, layer } = this, height = (this.height ??= new Float32Array(count)).fill(0), next = (this.chain ??= new Int32Array(count)), heads = (this.heads ??= new Int32Array(4096)).fill(-1);
    const key = (x, y, z) => (x * 73856093 ^ y * 19349663 ^ z * 83492791) & 4095, cell = (x) => Math.floor(x / WELL);
    for (let i = columns; i < count; i++) { const k = key(cell(G[i * 3]), cell(G[i * 3 + 1]), cell(G[i * 3 + 2])); next[i] = heads[k]; heads[k] = i; }
    const { P, N, region, skip, bodies } = hull;
    for (let n = 0; n < bodies; n++) {
      if (region[n] & LIMBS || skip[n] & layer) continue;
      const leg = region[n] & LEGS, most = leg ? limit : Math.min(limit, 0.04), facing = leg ? -0.2 : 0.5, x = P[n * 3], y = P[n * 3 + 1], z = P[n * 3 + 2], X = cell(x), Y = cell(y), Z = cell(z);
      for (let u = X - 1; u <= X + 1; u++) for (let v = Y - 1; v <= Y + 1; v++) for (let w = Z - 1; w <= Z + 1; w++) for (let i = heads[key(u, v, w)]; i >= 0; i = next[i]) {
        const j = i * 3, dx = x - G[j], dy = y - G[j + 1], dz = z - G[j + 2], up = dx * away[j] + dy * away[j + 1] + dz * away[j + 2] + CLEAR;
        if (up > height[i] && up < most * (1 + 1.4 * i / count) && N[n * 3] * away[j] + N[n * 3 + 1] * away[j + 1] + N[n * 3 + 2] * away[j + 2] > facing && dx * dx + dy * dy + dz * dz - (up - CLEAR) ** 2 < 0.0004) height[i] = up;
      }
    }
    for (let pass = 0; pass < 4; pass++) {
      const from = (this.flat ??= new Float32Array(count)); from.set(height);
      for (let i = columns; i < count; i++) { const l = links[i * 4], r = links[i * 4 + 1], u = links[i * 4 + 2], d = links[i * 4 + 3]; height[i] = pass < 2 ? Math.max(from[i], from[l], from[r], from[u], from[d]) : 0.4 * from[i] + 0.15 * (from[l] + from[r] + from[u] + from[d]); }
    }
    return height;
  }

  crease(dt) {
    const { P, A, B, L, L0, creases } = this, forget = Math.exp(-dt / 9), take = 1 - Math.exp(-dt * 6);
    for (const n of creases) {
      const a = A[n], b = B[n], whole = L0[n], strain = 1 - Math.hypot(P[b] - P[a], P[b + 1] - P[a + 1], P[b + 2] - P[a + 2]) / whole, set = 1 - L[n] / whole, spare = strain - set - YIELD;
      L[n] = whole * (1 - Math.min(0.30, (set + Math.max(spare, 0) * take) * forget));
    }
  }

  rub(h) {
    const { P, O, links, columns, count } = this, stick = 2.2 * h * h;
    for (let i = columns; i < count; i++) {
      const j = i * 3, l = links[i * 4] * 3, r = links[i * 4 + 1] * 3, u = links[i * 4 + 2] * 3, d = links[i * 4 + 3] * 3;
      const x = P[j] - O[j], y = P[j + 1] - O[j + 1], z = P[j + 2] - O[j + 2];
      const ax = (P[l] - O[l] + P[r] - O[r] + P[u] - O[u] + P[d] - O[d]) / 4 - x, ay = (P[l + 1] - O[l + 1] + P[r + 1] - O[r + 1] + P[u + 1] - O[u + 1] + P[d + 1] - O[d + 1]) / 4 - y, az = (P[l + 2] - O[l + 2] + P[r + 2] - O[r + 2] + P[u + 2] - O[u + 2] + P[d + 2] - O[d + 2]) / 4 - z;
      const size = Math.hypot(ax, ay, az), part = Math.min(1, stick / Math.max(size, 1e-12) + 0.22);
      O[j] -= ax * part; O[j + 1] -= ay * part; O[j + 2] -= az * part;
    }
  }

  calm() {
    const { P, O, G, D, columns, count } = this;
    for (let j = 0; j < count * 3; j++) D[j] = P[j] - G[j];
    this.even(D, 2);
    for (let j = columns * 3; j < count * 3; j++) { const eased = G[j] + D[j]; O[j] += eased - P[j]; P[j] = eased; }
  }

  press(hull) {
    const { table, near, layer, berth, spots, beside, facing } = this, close = (i, mask) => (quality.thorough ? hull.distance(out[i * 3], out[i * 3 + 1], out[i * 3 + 2], mask, layer) : near[table[i * 16 + 5]] < 0 ? FAR : hull.trace(out[i * 3], out[i * 3 + 1], out[i * 3 + 2], near[table[i * 16 + 5]], layer)), { normal } = hull, { position, normal: way } = this.geometry.attributes, out = position.array, n = out.length / 3, lift = (this.lift ??= new Float32Array(n)).fill(0);
    this.shade();
    const face = way.array.slice(), buried = (i, step) => hull.distance(out[i * 3] + face[i * 3] * facing * step, out[i * 3 + 1] + face[i * 3 + 1] * facing * step, out[i * 3 + 2] + face[i * 3 + 2] * facing * step, 0x1ff ^ LIMBS, layer) < berth;
    let any = false;
    for (let i = 0; i < n; i++) {
      if (spots[i][0] < this.rows * 0.4 || close(i, LEGS) > -0.002) continue;
      let step = 0.008;
      while (step < 0.09 && buried(i, step)) step += 0.008;
      if (step < 0.09) { lift[i] = step; any = true; }
    }
    for (let pass = 0; any && pass < 8; pass++) { const from = lift.slice(); for (let i = 0; i < n; i++) { const b = i * 4; lift[i] = Math.max(from[i], 0.93 * (from[beside[b]] + from[beside[b + 1]] + from[beside[b + 2]] + from[beside[b + 3]]) / 4, 0.8 * Math.max(from[beside[b]], from[beside[b + 1]], from[beside[b + 2]], from[beside[b + 3]])); } }
    if (any) for (let i = 0; i < n * 3; i++) out[i] += face[i] * facing * lift[(i / 3) | 0];
    for (let i = 0; i < n; i++) {
      const j = i * 3;
      const [row, column, from, to] = spots[i];
      if (row < 1) continue;
      const loose = row > this.rows * 0.46 && Math.min(column - from, to - column) < 3.5;
      for (let round = 0; round < (loose ? 5 : 3); round++) {
        let need = berth - (round ? hull.trace(out[j], out[j + 1], out[j + 2], hull.near, layer) : close(i, 0x1ff));
        if (need <= 0) break;
        need = hull.yielding(out[j], out[j + 1], out[j + 2], need, berth, layer);
        if (hull.region[hull.near] & LIMBS) { normal.fromArray(face, j).multiplyScalar(-facing); need = Math.min(need, 0.003); }
        if ((normal.x * face[j] + normal.y * face[j + 1] + normal.z * face[j + 2]) * facing < 0 && !loose && !(hull.region[hull.near] & LIMBS)) break;
        out[j] += normal.x * need; out[j + 1] += normal.y * need; out[j + 2] += normal.z * need;
      }
    }
  }

  update(dt, hull) {
    this.skin();
    this.guide(hull, dt);
    const jumped = Math.hypot(this.G[0] - this.last[0], this.G[1] - this.last[1], this.G[2] - this.last[2]) > 0.8;
    if (this.fresh || jumped) { this.P.set(this.G); this.O.set(this.G); this.last.set(this.G); this.L.set(this.L0); }
    const { P, breeze } = this;
    for (let j = 0; j < breeze.length; j += 3) windAt(P[j], P[j + 1], P[j + 2], v[3]).multiplyScalar(this.windy).toArray(breeze, j);
    const steps = Math.max(1, Math.round(dt * quality.rate));
    for (let s = 1; s <= steps; s++) { this.step(dt / steps, s / steps); this.rub(dt / steps); }
    this.calm();
    this.crease(dt);
    this.last.set(this.G);
    this.spread();
    this.press(hull);
    this.fresh = false;
    this.shade();
    this.finish();
  }
}

export class Overlay extends Fabric {
  constructor(asset, name, under, { cuts, lift }) {
    super();
    const { data, shape } = asset.array(`${name}.position`);
    [this.rows, this.columns] = shape;
    Object.assign(this, { name, under, lift, wrap: true, deep: under.rows, cut: new Set(cuts), fine: under.fine, P: under.P });
    this.rest = data;
    this.surface();
    this.rest = under.rest;
    const R = (under.rows - 1) * under.fine + 1, bases = [];
    under.panels.reduce((base, [from, to]) => { bases.push(base); return base + R * ((to - from) * under.fine + 1); }, 0);
    this.seat = new Uint32Array(this.spots.length * 4); this.part = new Float32Array(this.spots.length * 4);
    this.spots.forEach(([r, c, start], i) => {
      const n = under.panels.findIndex(([from, to]) => start >= from && start < to || start + this.columns < to), [from, to] = under.panels[n], C = (to - from) * under.fine + 1;
      const x = ((start < from ? c + this.columns : c) - from + LAP) / (to - from + 2 * LAP) * (C - 1), y = r * under.fine, a = Math.min(Math.floor(y), R - 2), b = Math.max(0, Math.min(Math.floor(x), C - 2)), s = y - a, t = x - b, at = bases[n] + a * C + b;
      this.seat.set([at, at + 1, at + C, at + C + 1], i * 4); this.part.set([(1 - s) * (1 - t), (1 - s) * t, s * (1 - t), s * t], i * 4);
    });
  }

  along(row, column) {
    const { rest, columns, under } = this, c = Math.round(column) % columns, length = (grid, i) => Math.hypot(...[0, 1, 2].map((k) => grid[(i * columns + c) * 3 + k] - grid[((i - 1) * columns + c) * 3 + k]));
    let walk = 0, u = 0;
    for (let i = 1; i <= Math.floor(row); i++) walk += length(rest, i);
    if (row % 1) walk += (row % 1) * length(rest, Math.ceil(row));
    for (let i = 1; i < under.rows; i++) { const d = length(under.rest, i); if (u + d >= walk) return i - 1 + (walk - u) / d; u += d; }
    return under.rows - 1;
  }

  update() {
    const { seat, part } = this, from = this.under.geometry.attributes.position.array, to = this.geometry.attributes.position.array;
    for (let i = 0; i < to.length; i++) { const k = (i / 3 | 0) * 4, c = i % 3; to[i] = part[k] * from[seat[k] * 3 + c] + part[k + 1] * from[seat[k + 1] * 3 + c] + part[k + 2] * from[seat[k + 2] * 3 + c] + part[k + 3] * from[seat[k + 3] * 3 + c]; }
    this.shade();
    const { array: at } = this.geometry.attributes.position, { array: way } = this.geometry.attributes.normal, index = this.geometry.index.array, { facing } = this, room = (this.room ??= new Float32Array(this.spots.length)).fill(this.lift);
    for (let n = 0; n < index.length; n++) {
      const i = index[n], j = index[n % 3 === 2 ? n - 2 : n + 1], a = i * 3, b = j * 3, dx = at[b] - at[a], dy = at[b + 1] - at[a + 1], dz = at[b + 2] - at[a + 2];
      const closing = -facing * ((way[b] - way[a]) * dx + (way[b + 1] - way[a + 1]) * dy + (way[b + 2] - way[a + 2]) * dz);
      if (closing <= 0) continue;
      const most = 0.6 * (dx * dx + dy * dy + dz * dz) / closing;
      room[i] = Math.min(room[i], most); room[j] = Math.min(room[j], most);
    }
    for (let i = 0; i < at.length; i++) at[i] += way[i] * facing * Math.max(room[(i / 3) | 0], 0.0015);
    this.finish();
  }
}
