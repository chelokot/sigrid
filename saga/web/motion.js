import * as THREE from "three";

const q = new THREE.Quaternion(), p = new THREE.Quaternion(), axis = new THREE.Vector3();
const UPPER = /^(spine_0[23]|clavicle|upperarm|lowerarm|hand|thumb|index|middle|ring|pinky|neck|head)/;

export const through = (t) => [t * (t * (2 - t) - 1), t * t * (3 * t - 5) + 2, t * (t * (4 - 3 * t) + 1), t * t * (t - 1)].map((w) => w / 2);

export class Animator {
  constructor(asset, skeleton) {
    this.asset = asset;
    this.skeleton = skeleton;
    this.clips = Object.fromEntries(Object.entries(asset.clips).map(([name, clip]) => [name, { ...clip, q: asset.array(`clip.${name}.q`).data, p: asset.array(`clip.${name}.p`).data }]));
    this.slots = asset.moving.map((name) => skeleton.index[name]);
    this.upper = asset.moving.map((name) => UPPER.test(name));
    this.count = this.slots.length;
    this.pose = { q: new Float32Array(this.count * 4), p: new THREE.Vector3() };
    this.other = { q: new Float32Array(this.count * 4), p: new THREE.Vector3() };
    this.pelvis = skeleton.bone("pelvis");
    this.rootInverse = this.pelvis.parent.rest.world.clone().invert();
    this.trail = [0, 1].map(() => ({ q: new Float32Array(this.count * 4), p: new THREE.Vector3(), dt: 0 }));
    this.play("Stand", 0);
  }

  sample({ name, loop }, time, out) {
    const clip = this.clips[name], span = clip.frames - 1, stride = this.count * 4;
    const f = loop ? (((time / clip.duration) % 1) + 1) % 1 * span : THREE.MathUtils.clamp(time / clip.duration, 0, 1) * span;
    const a = Math.min(Math.floor(f), span - 1), t = f - a, key = (k) => (loop ? (k + span) % span : THREE.MathUtils.clamp(k, 0, span));
    const keys = [key(a - 1), a, a + 1, a + 2 > span ? key(a + 2) : a + 2], share = through(t);
    out.q.fill(0); out.p.set(0, 0, 0);
    keys.forEach((k, n) => {
      const from = k * stride, base = a * stride, m = k * 3;
      for (let i = 0; i < stride; i += 4) {
        let dot = 0;
        for (let c = i; c < i + 4; c++) dot += clip.q[from + c] * clip.q[base + c];
        const s = dot < 0 ? -share[n] : share[n];
        for (let c = i; c < i + 4; c++) out.q[c] += clip.q[from + c] * s;
      }
      out.p.x += clip.p[m] * share[n]; out.p.y += clip.p[m + 2] * share[n]; out.p.z -= clip.p[m + 1] * share[n];
    });
  }

  route(layer) {
    const { travel, duration } = this.clips[layer.name];
    if (!travel) return null;
    const f = Math.min(layer.time / duration, 1) * (travel.length - 1), a = Math.min(Math.floor(f), travel.length - 2), t = f - a;
    return [0, 1].map((k) => travel[a][k] * (1 - t) + travel[a + 1][k] * t);
  }

  play(name, fade = 0.25, { rate = 1, time = 0, loop = true } = {}) {
    this.current = { name, time, rate, loop };
    this.blend = fade === 0 ? null : { span: fade, time: 0 };
    return this.current;
  }

  depart(blend) {
    const { current, other, trail, count } = this, [now, past] = trail;
    const gap = (from, time) => {
      this.sample(current, time, other);
      const out = new Float32Array(count * 3 + 3);
      for (let j = 0; j < count; j++) {
        q.fromArray(from.q, j * 4).normalize().multiply(p.fromArray(other.q, j * 4).normalize().invert());
        const size = Math.hypot(q.x, q.y, q.z), turned = size < 1e-6 ? 2 : (2 * Math.atan2(size, Math.abs(q.w))) / size * Math.sign(q.w || 1);
        out[j * 3] = q.x * turned; out[j * 3 + 1] = q.y * turned; out[j * 3 + 2] = q.z * turned;
      }
      axis.copy(from.p).sub(other.p).toArray(out, count * 3);
      return out;
    };
    blend.gap = gap(now, current.time);
    const before = gap(past, current.time), after = gap(now, current.time + now.dt * current.rate);
    blend.speed = blend.gap.map((at, k) => (after[k] - before[k]) / now.dt);
  }

  arrive(blend, dt) {
    const { pose, count } = this, { gap, speed, span } = blend, t = Math.min(1, (blend.time += dt) / span), u = t * t * t;
    const stay = 1 - u * (10 - t * (15 - 6 * t)), carry = span * (t - u * (6 - t * (8 - 3 * t))), left = (k) => gap[k] * stay + speed[k] * carry;
    for (let j = 0; j < count; j++) {
      axis.set(left(j * 3), left(j * 3 + 1), left(j * 3 + 2));
      const angle = axis.length();
      p.setFromAxisAngle(axis.divideScalar(Math.max(angle, 1e-9)), angle).multiply(q.fromArray(pose.q, j * 4)).toArray(pose.q, j * 4);
    }
    pose.p.add(axis.set(left(count * 3), left(count * 3 + 1), left(count * 3 + 2)));
    if (t === 1) this.blend = null;
  }

  strike(rate = 1) {
    this.action = { name: "Swing", time: 0, rate };
  }

  update(dt, full = 0) {
    const { current, blend, pose, trail } = this, before = this.route(current);
    if (blend && !blend.gap) this.depart(blend);
    current.time += dt * current.rate;
    this.step = before ? this.route(current).map((v, k) => v - before[k]) : [0, 0];
    this.sample(current, current.time, pose);
    if (blend) this.arrive(blend, dt);
    const last = trail.pop(); last.q.set(pose.q); last.p.copy(pose.p); last.dt = dt; trail.unshift(last);
    if (this.action) {
      this.action.time += dt * this.action.rate;
      const { duration } = this.clips[this.action.name];
      const t = this.action.time;
      if (t >= duration) this.action = null;
      else {
        this.sample(this.action, t, this.other);
        const w = THREE.MathUtils.smoothstep(t, 0, 0.14) * (1 - THREE.MathUtils.smoothstep(t, duration - 0.35, duration));
        this.mix(w, full);
      }
    }
    this.write();
  }

  mix(w, lowerShare) {
    const a = this.pose.q, b = this.other.q;
    for (let j = 0; j < this.count; j++) {
      const share = this.upper[j] ? w : w * lowerShare;
      const i = j * 4;
      const s = a[i] * b[i] + a[i + 1] * b[i + 1] + a[i + 2] * b[i + 2] + a[i + 3] * b[i + 3] < 0 ? -share : share;
      for (let k = 0; k < 4; k++) a[i + k] = a[i + k] * (1 - share) + b[i + k] * s;
    }
    this.pose.p.lerp(this.other.p, w * lowerShare);
  }

  write() {
    const { bones } = this.skeleton;
    this.slots.forEach((slot, j) => {
      const bone = bones[slot], i = j * 4;
      bone.quaternion.set(this.pose.q[i], this.pose.q[i + 1], this.pose.q[i + 2], this.pose.q[i + 3]).normalize();
      bone.position.copy(bone.rest.position);
      bone.scale.set(1, 1, 1);
    });
    const root = bones[this.slots[0]];
    if (root !== this.pelvis) root.quaternion.copy(root.rest.quaternion);
    this.pelvis.position.copy(this.pose.p).applyMatrix4(this.rootInverse);
  }
}

export function turn(bone, axis, angle) {
  bone.parent.getWorldQuaternion(q);
  p.setFromAxisAngle(axis, angle);
  bone.quaternion.premultiply(q.clone().invert().multiply(p).multiply(q));
}
