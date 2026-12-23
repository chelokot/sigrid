import * as THREE from "three";
import { Fabric, quality, windAt } from "./physics.js";

const THICK = 0.018, PINNED = 2, FOLDS = 5, LAG = 22, SHOVE = 8;
const STRETCH = 4e6, SHEAR = 3e4, BEND = 9000, SLACK = 6000, CALM = 60;
const { mix, smoothstep } = { mix: THREE.MathUtils.lerp, smoothstep: THREE.MathUtils.smoothstep };
const gale = new THREE.Vector3(), v = Array.from({ length: 8 }, () => new THREE.Vector3());

export class Cape extends Fabric {
  constructor(asset, skeleton, name) {
    super();
    const { data, shape } = asset.array(`${name}.position`);
    [this.rows, this.columns] = shape;
    Object.assign(this, { name, skeleton, wrap: false, deep: this.rows, cut: new Set(), fine: quality.fine, fresh: true });
    this.count = this.rows * this.columns;
    this.rest = Float32Array.from(data);
    [this.P, this.O, this.V, this.G, this.last, this.Q, this.W] = Array.from({ length: 7 }, () => new Float32Array(this.count * 3));
    this.P.set(data);
    this.skinIndex = asset.array(`${name}.skinIndex`).data;
    this.skinWeight = asset.array(`${name}.skinWeight`).data;
    this.pattern();
    this.weave();
    this.buckets = new Int32Array(4096); this.next = new Int32Array(this.count);
    this.travel = new THREE.Vector3(); this.chest = skeleton.bone("spine_03"); this.turned = new THREE.Quaternion(); this.whip = 0; this.phase = 0;
    this.surface();
  }

  pattern() {
    const { rest, rows, columns } = this, span = (a, b) => Math.hypot(rest[a * 3] - rest[b * 3], rest[a * 3 + 1] - rest[b * 3 + 1], rest[a * 3 + 2] - rest[b * 3 + 2]);
    const measure = (r) => { let sum = 0; for (let i = r * columns + 1; i < (r + 1) * columns; i++) sum += span(i, i - 1); return sum; };
    let fall = 0;
    for (let i = columns; i < this.count; i++) fall += span(i, i - columns) / columns;
    const top = measure(0), fan = (measure(rows - 1) - top) / fall;
    this.fall = fall; this.girth = Float32Array.from({ length: rows }, (_, r) => top + fan * fall * r / (rows - 1)); this.lean = new Float32Array(rows); this.hang = new Float32Array(rows * 3); this.side = new Float32Array(rows * 3); this.hand = Math.sign(rest[(columns - 1) * 3] - rest[0]);
    this.flat = Float32Array.from({ length: this.count * 2 }, (_, n) => { const i = n >> 1, radius = top / fan + Math.floor(i / columns) / (rows - 1) * fall, angle = ((i % columns) / (columns - 1) - 0.5) * fan; return n & 1 ? radius * Math.cos(angle) : radius * Math.sin(angle); });
  }

  weave() {
    const { rows, columns, flat } = this, id = (r, c) => r * columns + c, ties = [], bows = [];
    const tie = (a, b, soft) => ties.push([a, b, Math.hypot(flat[a * 2] - flat[b * 2], flat[a * 2 + 1] - flat[b * 2 + 1]), soft]);
    for (let r = 0; r < rows; r++) for (let c = 0; c < columns; c++) {
      if (r + 1 < rows) tie(id(r, c), id(r + 1, c), STRETCH);
      if (c + 1 < columns) tie(id(r, c), id(r, c + 1), STRETCH);
      if (r + 1 < rows && c + 1 < columns) { tie(id(r, c), id(r + 1, c + 1), SHEAR); tie(id(r, c + 1), id(r + 1, c), SHEAR); }
      for (const s of [1, 2]) { if (r >= s && r + s < rows) bows.push([id(r - s, c), id(r, c), id(r + s, c)]); if (c >= s && c + s < columns) bows.push([id(r, c - s), id(r, c), id(r, c + s)]); }
    }
    this.A = Uint32Array.from(ties, (t) => t[0]); this.B = Uint32Array.from(ties, (t) => t[1]); this.L = Float32Array.from(ties, (t) => t[2]); this.S = Float32Array.from(ties, (t) => t[3]);
    this.bows = Uint32Array.from(bows.flat());
    this.leash = Float32Array.from({ length: this.count }, (_, i) => { const a = columns * (PINNED - 1) + i % columns; return 1.01 * Math.hypot(flat[i * 2] - flat[a * 2], flat[i * 2 + 1] - flat[a * 2 + 1]); });
  }

  drape(dt, back, ground, stoop) {
    const { G, Q, hang, side, travel, rows, columns } = this, centre = v[0].set(0, 0, 0), flow = v[1], right = v[2].set(-back.z, 0, back.x), D = v[3], R = v[4], N = v[5], spot = v[6];
    for (let c = 0; c < columns; c++) centre.add(spot.fromArray(G, c * 3));
    centre.divideScalar(columns);
    windAt(centre.x, centre.y, centre.z, flow).multiplyScalar(0.5).sub(travel);
    const push = Math.max(flow.dot(back), 0), swift = push / (push + 3), tilt = 0.06 + 0.98 * swift * swift + 0.05 * swift, across = THREE.MathUtils.clamp(0.10 * flow.dot(right), -0.22, 0.22), rise = THREE.MathUtils.clamp(0.10 * flow.y, -0.12, 0.30);
    this.phase += dt * (1.6 + 1.5 * push);
    const fall = this.fall / (rows - 1), rate = this.fresh ? 1 : 1 - Math.exp(-dt * LAG);
    for (let r = 0; r < rows; r++) {
      const k = r / (rows - 1), j = r * 3, wave = swift * k * (0.13 * Math.sin(this.phase - 5.2 * k) + 0.05 * Math.sin(1.7 * this.phase - 8 * k + 1)), angle = tilt * mix(0.55, 1.15, k) + rise * k + wave;
      if (r) { D.fromArray(hang, j - 3); R.fromArray(side, j - 3); } else { D.set(0, -Math.cos(angle), 0).addScaledVector(back, Math.sin(angle)).addScaledVector(right, across); R.copy(right); }
      N.fromArray(hang, j).lerp(D, rate).normalize().toArray(hang, j);
      N.fromArray(side, j).lerp(R, rate).normalize().toArray(side, j);
      this.lean[r] = angle - tilt * 0.55;
    }
    const slope = new THREE.Vector3(), bent = smoothstep(stoop, 0.1, 0.5);
    for (let c = 0; c < columns; c++) slope.add(spot.fromArray(G, (6 * columns + c) * 3)).sub(spot.fromArray(G, c * 3));
    slope.normalize();
    const run = v[7].set(0, 0, 0), snow = ground(centre.x, centre.z) + 0.05 - centre.y;
    for (let r = 0; r < rows; r++) {
      const k = r / (rows - 1), j = r * 3;
      D.fromArray(hang, j); R.fromArray(side, j); D.applyAxisAngle(R, this.lean[r]).lerp(spot.copy(back).setY(-0.02), smoothstep(snow - run.y, -0.14, -0.01)).lerp(slope, 1 - smoothstep(k, 0.36 * bent, 0.2 + 0.4 * bent)).normalize(); N.crossVectors(R, D).normalize();
      if (r) run.addScaledVector(D, fall);
      const girth = this.girth[r], open = mix(1.48, 1.09, swift), wide = girth / mix(1.1, open, Math.min(1, k * 3)), depth = Math.sqrt(Math.max((girth / wide) ** 2 - 1, 0)) * wide / (FOLDS * 2 * Math.PI) * 1.35 * Math.sqrt(2);
      for (let c = 0; c < columns; c++) {
        const n = (r * columns + c) * 3, u = c / (columns - 1) - 0.5, warp = u + 0.020 * Math.sin(5 * u + 1.3) + 0.012 * Math.sin(11 * u + 3 * k), turn = 2 * Math.PI * FOLDS * warp + 0.5 * swift * Math.sin(this.phase * 0.7 - 3 * k), gain = 1 + 0.28 * Math.sin(7.3 * u + 2.1);
        const fold = depth * (gain * Math.cos(turn) + 0.8) - (1 - swift) * 0.30 * k * u * u + swift * 0.05 * k * Math.sin(3 * u + this.phase * 0.6 - 3 * k), shift = u * wide - u * this.girth[0] / 1.1, ease = smoothstep(k, 0, 0.12);
        for (let q = 0; q < 3; q++) Q[n + q] = G[c * 3 + q] + run.getComponent(q) + R.getComponent(q) * shift * this.hand + N.getComponent(q) * fold * ease;
      }
    }
  }

  carry(dt, heading) {
    const { P, O, V, Q, G, hang, side, count, columns, chest, turned } = this, middle = (columns >> 1) * 3, now = chest.getWorldQuaternion(new THREE.Quaternion()), swung = heading - (this.heading ?? heading), turn = Math.atan2(Math.sin(swung), Math.cos(swung));
    this.whip = Math.max(this.fresh ? 0 : smoothstep(now.angleTo(turned) / dt, 4, 10), this.whip * Math.exp(-dt * 5));
    this.heading = heading; turned.copy(now);
    const spin = (A, j, angle, x, z) => { const u = A[j] - x, w = A[j + 2] - z, sin = Math.sin(angle), cos = Math.cos(angle); A[j] = x + u * cos + w * sin; A[j + 2] = z + w * cos - u * sin; };
    for (let i = 0; i < count; i++) {
      const angle = turn * mix(1, 0.93, i / count);
      for (const A of [P, O, Q]) spin(A, i * 3, angle, G[middle], G[middle + 2]);
      spin(V, i * 3, angle, 0, 0);
    }
    for (let j = 0; j < hang.length; j += 3) for (const A of [hang, side]) spin(A, j, turn, 0, 0);
  }

  swing(h) {
    const { P, O, V, Q, W, whip, columns, count } = this;
    for (let i = columns * PINNED; i < count; i++) {
      const k = i / count, pull = mix(520, 150, k) * (1 + 14 * whip), drag = mix(26, 12, k) * (1 + 3.2 * whip);
      for (let j = i * 3; j < i * 3 + 3; j++) { V[j] += ((Q[j] - P[j]) * pull + (W[j] - V[j]) * drag) * h; O[j] = P[j]; P[j] += V[j] * h; }
    }
  }

  pull(h) {
    const { P, Q, A, B, L, S, bows, leash, columns, count } = this, fixed = columns * PINNED, soft = 1 / (h * h);
    for (let n = 0; n < A.length; n++) {
      const a = A[n] * 3, b = B[n] * 3, wa = A[n] < fixed ? 0 : 1, wb = B[n] < fixed ? 0 : 1;
      if (wa + wb === 0) continue;
      const dx = P[b] - P[a], dy = P[b + 1] - P[a + 1], dz = P[b + 2] - P[a + 2], d = Math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9, f = (d - L[n]) / d / (wa + wb + soft / (d < L[n] ? SLACK : S[n]));
      P[a] += dx * f * wa; P[a + 1] += dy * f * wa; P[a + 2] += dz * f * wa;
      P[b] -= dx * f * wb; P[b + 1] -= dy * f * wb; P[b + 2] -= dz * f * wb;
    }
    const bend = 1 / (6 + soft / BEND);
    for (let n = 0; n < bows.length; n += 3) {
      const a = bows[n] * 3, b = bows[n + 1] * 3, c = bows[n + 2] * 3, wa = bows[n] < fixed ? 0 : bend, wb = bows[n + 1] < fixed ? 0 : 2 * bend, wc = bows[n + 2] < fixed ? 0 : bend;
      for (let k = 0; k < 3; k++) { const e = P[a + k] - Q[a + k] - 2 * (P[b + k] - Q[b + k]) + P[c + k] - Q[c + k]; P[a + k] -= e * wa; P[b + k] += e * wb; P[c + k] -= e * wc; }
    }
    for (let i = fixed; i < count; i++) {
      const j = i * 3, a = (fixed - columns + i % columns) * 3, dx = P[j] - P[a], dy = P[j + 1] - P[a + 1], dz = P[j + 2] - P[a + 2], d = Math.hypot(dx, dy, dz);
      if (d > leash[i]) { const s = leash[i] / d; P[j] = P[a] + dx * s; P[j + 1] = P[a + 1] + dy * s; P[j + 2] = P[a + 2] + dz * s; }
    }
  }

  apart() {
    const { P, O, flat, buckets, next, columns, count } = this, key = (x, y, z) => (x * 73856093 ^ y * 19349663 ^ z * 83492791) & 4095;
    buckets.fill(-1);
    for (let i = columns * PINNED; i < count; i++) {
      const j = i * 3, X = Math.floor(P[j] / THICK), Y = Math.floor(P[j + 1] / THICK), Z = Math.floor(P[j + 2] / THICK);
      for (let u = -1; u <= 1; u++) for (let v = -1; v <= 1; v++) for (let w = -1; w <= 1; w++) for (let n = buckets[key(X + u, Y + v, Z + w)]; n >= 0; n = next[n]) {
        const m = n * 3, dx = P[m] - P[j], dy = P[m + 1] - P[j + 1], dz = P[m + 2] - P[j + 2], square = dx * dx + dy * dy + dz * dz;
        if (square >= THICK * THICK) continue;
        const own = Math.hypot(flat[n * 2] - flat[i * 2], flat[n * 2 + 1] - flat[i * 2 + 1]);
        if (own < THICK * 2.2) continue;
        const d = Math.sqrt(square), push = (THICK - d) / 2 / Math.max(d, 1e-6);
        for (const Q of [P, O]) { Q[j] -= dx * push; Q[j + 1] -= dy * push; Q[j + 2] -= dz * push; Q[m] += dx * push; Q[m + 1] += dy * push; Q[m + 2] += dz * push; }
      }
      const k = key(X, Y, Z); next[i] = buckets[k]; buckets[k] = i;
    }
  }

  drift(h) {
    const { P, O, V, columns, count } = this, part = 1 - Math.exp(-CALM * h);
    for (let j = columns * PINNED * 3; j < count * 3; j++) V[j] = (P[j] - O[j]) / h;
    for (let i = columns * PINNED; i < count; i++) {
      const c = i % columns, j = i * 3, l = (c ? i - 1 : i + 1) * 3, r = (c + 1 < columns ? i + 1 : i - 1) * 3, u = j - columns * 3, d = i + columns < count ? j + columns * 3 : u;
      for (let k = 0; k < 3; k++) V[j + k] += ((V[l + k] + V[r + k] + V[u + k] + V[d + k]) / 4 - V[j + k]) * part;
    }
  }

  update(dt, ground, veil, back, stoop) {
    this.skin();
    const { P, O, V, G, Q, W, last, travel, columns, count, spots } = this, fixed = columns * PINNED * 3, out = this.geometry.attributes.position.array, middle = (columns >> 1) * 3, free = (row) => smoothstep(row, PINNED - 1, PINNED + 6);
    this.fresh ||= Math.hypot(G[0] - last[0], G[1] - last[1], G[2] - last[2]) > 0.8;
    if (this.fresh) last.set(G);
    gale.set(G[middle] - last[middle], (G[middle + 1] - last[middle + 1]) * 0.6, G[middle + 2] - last[middle + 2]).divideScalar(dt);
    travel.lerp(gale, 1 - Math.exp(-dt * 7));
    this.carry(dt, Math.atan2(back.x, back.z));
    W.set(Q);
    this.drape(dt, back, ground, stoop);
    veil.part(Q, null, columns * PINNED, count, () => 0.018, (i) => free(i / columns));
    for (let j = 0; j < fixed; j++) G[j] = Q[j];
    if (this.fresh) { for (const to of [P, O, W, last]) to.set(Q); V.fill(0); this.fresh = false; }
    for (let j = 0; j < count * 3; j++) W[j] = (Q[j] - W[j]) / dt;
    const steps = Math.ceil(dt / quality.substep), h = dt / steps;
    for (let s = 1; s <= steps; s++) {
      for (let j = 0; j < fixed; j++) { P[j] = mix(last[j], G[j], s / steps); V[j] = (G[j] - last[j]) / dt; }
      if (s === 1) veil.part(P, V, columns * PINNED, count, () => 0.016, (i) => free(i / columns), SHOVE * dt);
      this.swing(h); this.pull(h);
      if (s % 2) this.apart();
      veil.part(P, null, columns * PINNED, count, () => 0.016, (i) => free(i / columns), SHOVE * h);
      for (let j = fixed; j < count * 3; j += 3) { const y = ground(P[j], P[j + 2]) + 0.018; if (P[j + 1] < y) { P[j + 1] = y; O[j] = mix(O[j], P[j], 0.6); O[j + 2] = mix(O[j + 2], P[j + 2], 0.6); } }
      this.drift(h);
    }
    last.set(G);
    this.spread();
    veil.part(out, null, 0, spots.length, () => 0.010, (i) => free(spots[i][0]), SHOVE * dt);
    for (let j = 0; j < out.length; j += 3) out[j + 1] = Math.max(out[j + 1], ground(out[j], out[j + 2]) + 0.012);
    this.shade();
    this.finish();
  }
}
