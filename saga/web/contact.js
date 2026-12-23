import * as THREE from "three";

export const REGION = Object.fromEntries(["trunk", "head", "arm_l", "arm_r", "hand_l", "hand_r", "leg_l", "leg_r", "axe"].map((name, i) => [name, 1 << i]));
export const LIMBS = REGION.arm_l | REGION.arm_r | REGION.hand_l | REGION.hand_r | REGION.axe;
const MATES = 12, CELL = 0.034, SIDE = 96, HALF = SIDE / 2;
export const FAR = 0.080;
const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), d = new THREE.Vector3(), e = new THREE.Vector3(), q = new THREE.Quaternion(), p = new THREE.Quaternion();

export class Hull {
  constructor(asset, skeleton) {
    this.skeleton = skeleton;
    const body = asset.array("hull.position"), axe = asset.array("hull.axe"), count = body.shape[0], total = count + axe.shape[0];
    this.count = total; this.bodies = count;
    this.rest = new Float32Array(total * 3); this.rest.set(body.data); this.rest.set(axe.data, count * 3);
    this.aim = new Float32Array(total * 3); this.aim.set(asset.array("hull.normal").data);
    this.joint = new Uint8Array(total * 4); this.joint.set(asset.array("hull.skinIndex").data);
    this.weight = new Float32Array(total * 4); this.weight.set(asset.array("hull.skinWeight").data);
    this.region = new Uint16Array(total); this.skip = new Uint8Array(total);
    const tags = asset.array("hull.region").data;
    for (let i = 0; i < count; i++) { this.region[i] = 1 << tags[i * 2]; this.skip[i] = tags[i * 2 + 1]; }
    for (let i = count; i < total; i++) { this.region[i] = REGION.axe; this.joint[i * 4] = skeleton.index.hand_r; this.weight[i * 4] = 1; }
    this.P = this.rest.slice(); this.N = this.aim.slice();
    this.head = new Int32Array(SIDE ** 3).fill(-1); this.next = new Int32Array(total); this.cell = new Int32Array(total).fill(-1);
    this.matrices = skeleton.bones.map(() => new THREE.Matrix4());
    this.used = [...new Set(this.joint)];
    this.normal = new THREE.Vector3(); this.centre = new THREE.Vector3(0, 1, 0);
    this.sort();
    this.mates = new Int32Array(total * MATES).fill(-1);
    for (let i = 0; i < count; i++) this.link(i);
  }

  link(i) {
    const { rest, aim, head, next, centre, region } = this, j = i * 3, [X, Y, Z] = [0, 1, 2].map((k) => Math.floor((rest[j + k] - centre.getComponent(k)) / CELL) + HALF), found = [];
    for (let u = X - 1; u <= X + 1; u++) for (let v = Y - 1; v <= Y + 1; v++) for (let w = Z - 1; w <= Z + 1; w++) for (let n = head[(u * SIDE + v) * SIDE + w]; n >= 0; n = next[n]) {
      if (n === i || region[n] === REGION.axe || aim[j] * aim[n * 3] + aim[j + 1] * aim[n * 3 + 1] + aim[j + 2] * aim[n * 3 + 2] < 0.1) continue;
      found.push([Math.hypot(rest[j] - rest[n * 3], rest[j + 1] - rest[n * 3 + 1], rest[j + 2] - rest[n * 3 + 2]), n]);
    }
    found.sort((p, q) => p[0] - q[0]).slice(0, MATES).forEach(([, n], k) => { this.mates[i * MATES + k] = n; });
  }

  away(i, x, y, z) { const { P } = this, dx = x - P[i * 3], dy = y - P[i * 3 + 1], dz = z - P[i * 3 + 2]; return dx * dx + dy * dy + dz * dz; }

  trace(x, y, z, start, skip) {
    const { P, N, mates, normal } = this;
    let near = start, best = this.away(start, x, y, z);
    for (let walk = 0; walk < 5; walk++) {
      const from = near;
      for (let k = from * MATES, end = k + MATES; k < end; k++) {
        const n = mates[k];
        if (n < 0) break;
        if (this.skip[n] & skip) continue;
        const s = this.away(n, x, y, z);
        if (s < best) { best = s; near = n; }
      }
      if (near === from) break;
    }
    this.near = near;
    const j = near * 3, r = Math.sqrt(best);
    if (this.region[near] === REGION.axe) { normal.set(x - P[j], y - P[j + 1], z - P[j + 2]).divideScalar(Math.max(r, 1e-6)); return r - 0.014; }
    const reach = r + 0.022, first = (1 - r / reach) ** 2;
    let sum = first, f = first * ((x - P[j]) * N[j] + (y - P[j + 1]) * N[j + 1] + (z - P[j + 2]) * N[j + 2]), nx = first * N[j], ny = first * N[j + 1], nz = first * N[j + 2];
    for (let k = near * MATES, end = k + MATES; k < end; k++) {
      const n = mates[k];
      if (n < 0) break;
      if (this.skip[n] & skip) continue;
      const m = n * 3, dx = x - P[m], dy = y - P[m + 1], dz = z - P[m + 2], s = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (s > reach || N[m] * N[j] + N[m + 1] * N[j + 1] + N[m + 2] * N[j + 2] < 0.35) continue;
      const g = (1 - s / reach) ** 2;
      sum += g; f += g * (dx * N[m] + dy * N[m + 1] + dz * N[m + 2]); nx += g * N[m]; ny += g * N[m + 1]; nz += g * N[m + 2];
    }
    normal.set(nx, ny, nz).normalize();
    return Math.max(-r, f / sum);
  }

  yielding(x, y, z, need, berth, skip) {
    const { near } = this;
    if (!(this.region[near] & LIMBS)) return need;
    const room = this.distance(x, y, z, 0x1ff ^ LIMBS, skip) - berth;
    this.near = near; this.normal.negate();
    return Math.min(need, Math.max(room, 0));
  }

  probes(mask) { return Array.from({ length: this.count }, (_, i) => i).filter((i) => this.region[i] & mask); }

  refresh() { const { bones, rig } = this.skeleton; for (const j of this.used) this.matrices[j].multiplyMatrices(bones[j].matrixWorld, rig.boneInverses[j]); }

  place(i) {
    const { rest, aim, joint, weight, P, N, matrices } = this, j = i * 3, x = rest[j], y = rest[j + 1], z = rest[j + 2], u = aim[j], v = aim[j + 1], w = aim[j + 2];
    let px = 0, py = 0, pz = 0, nx = 0, ny = 0, nz = 0;
    for (let k = i * 4; k < i * 4 + 4; k++) {
      const s = weight[k];
      if (s === 0) continue;
      const e = matrices[joint[k]].elements;
      px += s * (e[0] * x + e[4] * y + e[8] * z + e[12]); py += s * (e[1] * x + e[5] * y + e[9] * z + e[13]); pz += s * (e[2] * x + e[6] * y + e[10] * z + e[14]);
      nx += s * (e[0] * u + e[4] * v + e[8] * w); ny += s * (e[1] * u + e[5] * v + e[9] * w); nz += s * (e[2] * u + e[6] * v + e[10] * w);
    }
    const l = 1 / Math.max(Math.hypot(nx, ny, nz), 1e-9);
    P[j] = px; P[j + 1] = py; P[j + 2] = pz; N[j] = nx * l; N[j + 1] = ny * l; N[j + 2] = nz * l;
  }

  sort() {
    const { head, next, cell, P, centre } = this;
    for (const k of cell) if (k >= 0) head[k] = -1;
    for (let i = 0; i < this.count; i++) {
      const x = Math.floor((P[i * 3] - centre.x) / CELL) + HALF, y = Math.floor((P[i * 3 + 1] - centre.y) / CELL) + HALF, z = Math.floor((P[i * 3 + 2] - centre.z) / CELL) + HALF;
      if (x < 0 || y < 0 || z < 0 || x >= SIDE || y >= SIDE || z >= SIDE) { cell[i] = -1; continue; }
      const k = (x * SIDE + y) * SIDE + z;
      cell[i] = k; next[i] = head[k]; head[k] = i;
    }
  }

  update(moved = null) {
    this.refresh();
    this.centre.setFromMatrixPosition(this.skeleton.bone("pelvis").matrixWorld);
    if (moved) for (const i of moved) this.place(i); else for (let i = 0; i < this.count; i++) this.place(i);
    this.sort();
  }

  distance(x, y, z, mask, skip = 0) {
    const { head, next, P, N, region, centre, normal } = this;
    const X = Math.floor((x - centre.x) / CELL) + HALF, Y = Math.floor((y - centre.y) / CELL) + HALF, Z = Math.floor((z - centre.z) / CELL) + HALF;
    if (X < 2 || Y < 2 || Z < 2 || X >= SIDE - 2 || Y >= SIDE - 2 || Z >= SIDE - 2) return FAR;
    let best = FAR * FAR, near = -1;
    for (let u = X - 1; u <= X + 1; u++) for (let v = Y - 1; v <= Y + 1; v++) for (let w = Z - 1, k = (u * SIDE + v) * SIDE + w; w <= Z + 1; w++, k++) for (let i = head[k]; i >= 0; i = next[i]) {
      if (!(region[i] & mask) || this.skip[i] & skip) continue;
      const j = i * 3, dx = x - P[j], dy = y - P[j + 1], dz = z - P[j + 2], s = dx * dx + dy * dy + dz * dz;
      if (s < best) { best = s; near = i; }
    }
    this.near = near;
    if (near < 0) return FAR;
    const j = near * 3, r = Math.sqrt(best), reach = r + 0.022, ax = N[j], ay = N[j + 1], az = N[j + 2];
    if (region[near] === REGION.axe) { normal.set(x - P[j], y - P[j + 1], z - P[j + 2]).divideScalar(Math.max(r, 1e-6)); return r - 0.014; }
    let sum = 0, f = 0, nx = 0, ny = 0, nz = 0;
    for (let u = X - 1; u <= X + 1; u++) for (let v = Y - 1; v <= Y + 1; v++) for (let w = Z - 1, k = (u * SIDE + v) * SIDE + w; w <= Z + 1; w++, k++) for (let i = head[k]; i >= 0; i = next[i]) {
      if (!(region[i] & mask) || this.skip[i] & skip) continue;
      const m = i * 3;
      if (N[m] * ax + N[m + 1] * ay + N[m + 2] * az < 0.35) continue;
      const dx = x - P[m], dy = y - P[m + 1], dz = z - P[m + 2], s = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (s > reach) continue;
      const g = (1 - s / reach) ** 2;
      sum += g; f += g * (dx * N[m] + dy * N[m + 1] + dz * N[m + 2]); nx += g * N[m]; ny += g * N[m + 1]; nz += g * N[m + 2];
    }
    if (sum < 1e-9) { normal.set(ax, ay, az); return Math.max(-r, (x - P[j]) * ax + (y - P[j + 1]) * ay + (z - P[j + 2]) * az); }
    normal.set(nx, ny, nz).normalize();
    return Math.max(-r, f / sum);
  }

  deepest(probes, mask, margin, aside) {
    let worst = 0, at = -1, under = -1;
    for (const i of probes) {
      this.place(i);
      const f = this.distance(this.P[i * 3], this.P[i * 3 + 1], this.P[i * 3 + 2], mask);
      if (margin - f > worst) { worst = margin - f; at = i; under = this.near; a.copy(this.normal); }
    }
    return at < 0 ? null : { push: (aside ? this.beside(aside, a, worst) : this.outward(under, c.fromArray(this.P, at * 3), a).multiplyScalar(worst)), at: c.fromArray(this.P, at * 3) };
  }

  beside(aside, normal, depth) {
    const share = 1.4 * THREE.MathUtils.smoothstep(normal.dot(aside), 0.05, 0.55), way = e.copy(normal).addScaledVector(aside, share).normalize();
    return way.multiplyScalar(depth / Math.max(way.dot(normal), 0.4));
  }

  outward(i, at, normal) {
    let k = i * 4;
    for (let n = k; n < i * 4 + 4; n++) if (this.weight[n] > this.weight[k]) k = n;
    const bone = this.skeleton.bones[this.joint[k]], from = d.setFromMatrixPosition(bone.matrixWorld), along = b.set(0, bone.length, 0).applyMatrix4(bone.matrixWorld).sub(from);
    const t = THREE.MathUtils.clamp(e.copy(at).sub(from).dot(along) / along.lengthSq(), 0, 1);
    return e.copy(at).sub(from).addScaledVector(along, -t).normalize().addScaledVector(normal, 0.5).normalize();
  }
}

const spin = (bone, by) => { bone.parent.getWorldQuaternion(p); bone.quaternion.premultiply(p.clone().invert().multiply(by).multiply(p)); };

export const elbow = (bones) => {
  const [root, mid, tip] = bones.map((bone) => new THREE.Vector3().setFromMatrixPosition(bone.rest.world));
  return mid.clone().sub(root).cross(tip.sub(mid)).normalize().transformDirection(bones[0].rest.world.clone().invert());
};

export function fold([upper, lower, end], hinge, goal) {
  const keep = end.getWorldQuaternion(new THREE.Quaternion()), [root, mid, tip] = [upper, lower, end].map((bone) => new THREE.Vector3().setFromMatrixPosition(bone.matrixWorld));
  const u = root.distanceTo(mid), l = mid.distanceTo(tip), held = root.distanceTo(tip), room = Math.max((u + l) * 0.999 - held, 1e-5), more = root.distanceTo(goal) - held;
  const span = held + (more > 0 ? room * (1 - Math.exp(-more / room)) : more), first = mid.clone().sub(root), second = tip.clone().sub(mid);
  const bent = first.clone().cross(second).divideScalar(u * l), axis = bent.clone();
  axis.addScaledVector(d.copy(hinge).transformDirection(upper.matrixWorld), 0.15 * Math.max(0, 1 - bent.length() / 0.4)).normalize();
  const now = Math.PI - Math.atan2(bent.dot(axis), first.dot(second) / (u * l)), want = Math.acos(THREE.MathUtils.clamp((u * u + l * l - span * span) / (2 * u * l), -1, 1));
  spin(lower, q.setFromAxisAngle(axis, now - want)); lower.updateMatrixWorld(true);
  const from = new THREE.Vector3().setFromMatrixPosition(end.matrixWorld).sub(root).normalize();
  spin(upper, q.setFromUnitVectors(from, d.copy(goal).sub(root).normalize())); upper.updateMatrixWorld(true);
  end.quaternion.copy(lower.getWorldQuaternion(new THREE.Quaternion()).invert().multiply(keep)); end.updateMatrixWorld(true);
}

export class Arm {
  constructor(hull, skeleton, side, rivals, patience) {
    Object.assign(this, { hull, rivals, patience });
    this.bones = ["upperarm", "lowerarm", "hand"].map((n) => skeleton.bone(`${n}_${side}`));
    const [from, to] = this.bones.map((bone) => new THREE.Vector3().setFromMatrixPosition(bone.rest.world)), along = to.clone().sub(from).normalize();
    this.probes = hull.probes(REGION[`hand_${side}`] | REGION[`arm_${side}`]).filter((i) => c.fromArray(hull.rest, i * 3).sub(to).dot(along) > -0.05);
    this.hinge = elbow(this.bones);
    this.offset = new THREE.Vector3(); this.aside = new THREE.Vector3(side === "l" ? 1 : -1, 0, 0);
  }

  free(dt, heading, margin) {
    const [upper, lower, hand] = this.bones, { offset, hull } = this;
    offset.multiplyScalar(Math.exp(-dt * 7));
    const wrist = new THREE.Vector3().setFromMatrixPosition(hand.matrixWorld), turned = offset.clone().applyAxisAngle(THREE.Object3D.DEFAULT_UP, heading), aside = this.aside.clone().applyAxisAngle(THREE.Object3D.DEFAULT_UP, heading), poses = [upper, lower, hand].map((bone) => bone.quaternion.clone());
    for (let round = 0; round < this.patience; round++) {
      if (turned.lengthSq() > 1e-9) {
        [upper, lower, hand].forEach((bone, i) => bone.quaternion.copy(poses[i])); upper.updateMatrixWorld(true);
        fold(this.bones, this.hinge, wrist.clone().add(turned));
      }
      hull.refresh();
      const hit = hull.deepest(this.probes, this.rivals, margin, aside);
      if (!hit) break;
      turned.add(hit.push).clampLength(0, 0.12);
    }
    offset.copy(turned).applyAxisAngle(THREE.Object3D.DEFAULT_UP, -heading);
  }
}

export class Weapon {
  constructor(hull, skeleton, patience) {
    this.patience = patience; this.hull = hull; this.hand = skeleton.bone("hand_r");
    this.probes = hull.probes(REGION.axe); this.swing = new THREE.Quaternion();
    this.rivals = REGION.trunk | REGION.head | REGION.leg_l | REGION.leg_r | REGION.arm_l | REGION.hand_l;
  }

  free(dt, margin) {
    const { hand, swing, hull } = this, pose = hand.quaternion.clone(), wrist = new THREE.Vector3().setFromMatrixPosition(hand.matrixWorld);
    swing.slerp(new THREE.Quaternion(), 1 - Math.exp(-dt * 7));
    for (let round = 0; round < this.patience; round++) {
      hand.quaternion.copy(pose).multiply(swing); hand.updateMatrixWorld(true);
      hull.refresh();
      const hit = hull.deepest(this.probes, this.rivals, margin);
      if (!hit) break;
      const arm = hit.at.clone().sub(wrist), axis = arm.clone().cross(hit.push), reach = arm.lengthSq();
      const angle = Math.min(axis.length() / reach, 0.35);
      if (angle < 1e-5) break;
      const world = hand.getWorldQuaternion(new THREE.Quaternion());
      swing.multiply(world.clone().invert().multiply(new THREE.Quaternion().setFromAxisAngle(axis.normalize(), angle)).multiply(world)).normalize();
      const whole = 2 * Math.acos(Math.min(1, Math.abs(swing.w)));
      if (whole > 0.45) { swing.slerp(new THREE.Quaternion(), 1 - 0.45 / whole); hand.quaternion.copy(pose).multiply(swing); hand.updateMatrixWorld(true); break; }
    }
  }
}

const { clamp } = THREE.MathUtils;
const WIDE = 72, TALL = 96, GRAIN = 0.02, RISE = 90, FALL = 12;

export class Veil {
  constructor(hull, sheets, skip) {
    this.hull = hull; this.sheets = sheets;
    this.points = Array.from({ length: hull.count }, (_, i) => i).filter((i) => !(hull.skip[i] & skip));
    this.depth = new Float32Array(WIDE * TALL); this.soft = new Float32Array(WIDE * TALL); this.kept = new Float32Array(WIDE * TALL).fill(NaN);
  }

  mark(x, y, z) {
    const u = (x * this.cos - z * this.sin - this.side) / GRAIN + WIDE / 2, w = (y - this.low) / GRAIN, back = x * this.sin + z * this.cos;
    if (u < 1 || w < 1 || u >= WIDE - 2 || w >= TALL - 2) return;
    const k = Math.floor(w) * WIDE + Math.floor(u);
    for (const n of [k, k + 1, k + WIDE, k + WIDE + 1]) if (back > this.depth[n]) this.depth[n] = back;
  }

  sort(heading, position, dt) {
    const { hull, depth, soft } = this;
    this.cos = Math.cos(heading); this.sin = Math.sin(heading);
    this.side = position.x * this.cos - position.z * this.sin; this.low = position.y - 0.06; this.open = position.x * this.sin + position.z * this.cos - 0.10;
    depth.fill(this.open);
    for (const i of this.points) this.mark(hull.P[i * 3], hull.P[i * 3 + 1], hull.P[i * 3 + 2]);
    for (const { geometry } of this.sheets) { const P = geometry.attributes.position.array; for (let j = 0; j < P.length; j += 6) this.mark(P[j], P[j + 1], P[j + 2]); }
    for (let pass = 0; pass < 10; pass++) {
      const [from, to] = pass & 1 ? [soft, depth] : [depth, soft], gather = pass < 4;
      to.set(from);
      for (let w = 1; w < TALL - 1; w++) for (let k = w * WIDE + 1, end = k + WIDE - 2; k < end; k++) {
        if (gather) to[k] = Math.max(from[k], from[k - 1], from[k + 1], from[k - WIDE], from[k + WIDE]);
        else to[k] = (4 * from[k] + 2 * (from[k - 1] + from[k + 1] + from[k - WIDE] + from[k + WIDE]) + from[k - WIDE - 1] + from[k - WIDE + 1] + from[k + WIDE - 1] + from[k + WIDE + 1]) / 16;
      }
    }
    this.settle(dt);
  }

  settle(dt) {
    const { depth, kept, open } = this, rise = 1 - Math.exp(-RISE * dt), fall = 1 - Math.exp(-FALL * dt);
    for (let k = 0; k < depth.length; k++) {
      const above = depth[k] - open, gap = above - kept[k];
      kept[k] = Number.isNaN(gap) ? above : kept[k] + gap * (gap < 0 ? fall : rise);
      depth[k] = open + kept[k];
    }
  }

  part(P, V, from, count, margin, ease, most = Infinity) {
    const { depth, sin, cos } = this;
    for (let i = from; i < count; i++) {
      const j = i * 3, x = P[j], z = P[j + 2], u = clamp((x * cos - z * sin - this.side) / GRAIN + WIDE / 2 - 0.5, 0, WIDE - 1.001), w = clamp((P[j + 1] - this.low) / GRAIN - 0.5, 0, TALL - 1.001);
      const a = Math.floor(u), b = Math.floor(w), s = u - a, t = w - b, k = b * WIDE + a;
      const need = Math.min(most, ((depth[k] * (1 - s) + depth[k + 1] * s) * (1 - t) + (depth[k + WIDE] * (1 - s) + depth[k + WIDE + 1] * s) * t + margin(i) - x * sin - z * cos) * ease(i));
      if (need <= 0) continue;
      P[j] += sin * need; P[j + 2] += cos * need;
      if (!V) continue;
      const inward = Math.min(0, V[j] * sin + V[j + 2] * cos);
      V[j] -= sin * inward; V[j + 2] -= cos * inward;
    }
  }
}
