import * as THREE from "three";

const GRAVITY = new THREE.Vector3(0, -9.81, 0);
const STRAND_RADIUS = 0.024;
const collision = { head: new THREE.Vector3(), axis: new THREE.Vector3(), offset: new THREE.Vector3(), point: new THREE.Vector3() };
const COUPLING = [["breast_l", "breast_r", 0.18], ["glute_l", "glute_r", 0.15], ["belly", "breast_l", 0.06], ["belly", "breast_r", 0.06],
                  ...["l", "r"].flatMap((s) => [[`thigh_front_${s}`, `thigh_back_${s}`, 0.2], [`thigh_front_${s}`, `thigh_inner_${s}`, 0.15],
                                               [`hip_${s}`, `glute_${s}`, 0.12], ["belly", `hip_${s}`, 0.1],
                                               [`thigh_outer_${s}`, `thigh_front_${s}`, 0.15], [`thigh_outer_${s}`, `thigh_back_${s}`, 0.15]])];
const STEP = 1 / 240;
const scratch = { a: new THREE.Vector3(), b: new THREE.Vector3(), c: new THREE.Vector3(), q: new THREE.Quaternion(), q2: new THREE.Quaternion(), s: new THREE.Vector3() };

const MAX_ACCELERATION = 60;
const NORMAL_STIFFNESS = 10;
const NORMAL_DAMPING = Math.sqrt(NORMAL_STIFFNESS);
const GLUTE_VERTICAL_INERTIA = 0.3;
const TELEPORT_DISTANCE = 0.75;

function saturate(vector, limit) {
  const length = vector.length();
  if (length > 1e-9) vector.multiplyScalar((limit * Math.tanh(length / limit)) / length);
  return vector;
}

function capsuleGap(shape, point, away) {
  const head = collision.head.setFromMatrixPosition(shape.bone.matrixWorld);
  const axis = collision.axis.set(0, shape.length, 0).applyMatrix4(shape.bone.matrixWorld).sub(head);
  const t = THREE.MathUtils.clamp(away.copy(point).sub(head).dot(axis) / axis.lengthSq(), 0, 1);
  return away.copy(point).sub(head).addScaledVector(axis, -t).length() - shape.radius - STRAND_RADIUS;
}

class Spring {
  constructor(bone, scene, settings) {
    const params = JSON.parse(bone.userData.jiggle);
    this.settings = settings;
    this.bone = bone;
    this.params = params;
    this.region = Object.keys(settings.regions).find((r) => bone.name.startsWith(r));
    this.stages = ["breast", "glute", "belly"].includes(this.region) && !bone.name.includes("tip") ? 2 : 1;
    this.leaf = !bone.children.some((c) => c.isBone);
    this.restPosition = bone.position.clone();
    this.restQuaternion = bone.quaternion.clone();
    this.restScale = bone.scale.clone();
    this.tail = new THREE.Vector3(0, params.length, 0);
    this.head = new THREE.Vector3();
    this.goal = new THREE.Vector3();
    this.normal = new THREE.Vector3();
    this.inertia = new THREE.Vector3(1, this.region === "glute" ? GLUTE_VERTICAL_INERTIA : 1, 1).multiplyScalar(params.inertia);
    this.worldQuaternion = new THREE.Quaternion();
    this.bindInverse = new THREE.Quaternion();
    this.offset = new THREE.Vector3();
    this.velocity = new THREE.Vector3();
    this.lagOffset = new THREE.Vector3();
    this.lagVelocity = new THREE.Vector3();
    this.display = new THREE.Vector3();
    this.shown = new THREE.Vector3();
    this.acceleration = new THREE.Vector3();
    this.previousGoal = new THREE.Vector3();
    this.goalVelocity = new THREE.Vector3();
    this.goalAcceleration = new THREE.Vector3();
    this.coupled = [];
    this.obstacles = [];
    this.leader = null;
    this.marker = new THREE.Mesh(new THREE.SphereGeometry(0.012, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffb070, depthTest: false }));
    this.marker.renderOrder = 10;
    this.marker.visible = false;
    scene.add(this.marker);
  }

  get reach() {
    return this.params.length * Math.tan(THREE.MathUtils.degToRad(this.params.limit));
  }

  capture() {
    this.bone.matrixWorld.decompose(scratch.a, this.bindInverse, scratch.s);
    this.bindInverse.invert();
  }

  aim() {
    const bone = this.bone;
    bone.position.copy(this.restPosition);
    bone.quaternion.copy(this.restQuaternion);
    bone.scale.copy(this.restScale);
    bone.updateMatrixWorld(true);
    this.head.setFromMatrixPosition(bone.matrixWorld);
    this.goal.copy(this.tail).applyMatrix4(bone.matrixWorld);
    this.normal.copy(this.goal).sub(this.head).normalize();
    bone.matrixWorld.decompose(scratch.a, this.worldQuaternion, scratch.s);
  }

  track(dt) {
    if (this.goal.distanceTo(this.previousGoal) > TELEPORT_DISTANCE) {
      this.reset();
    } else if (dt > 0) {
      const velocity = scratch.a.copy(this.goal).sub(this.previousGoal).divideScalar(dt);
      const interval = (dt + this.previousDt) / 2;
      const raw = scratch.b.copy(velocity).sub(this.goalVelocity).divideScalar(interval);
      this.goalAcceleration.lerp(raw, 1 - Math.exp(-interval / 0.03)).clampLength(0, MAX_ACCELERATION);
      this.goalVelocity.copy(velocity);
      this.previousDt = dt;
    }
    this.previousGoal.copy(this.goal);
  }

  reset() {
    this.aim();
    this.previousDt = 0;
    for (const v of [this.offset, this.velocity, this.lagOffset, this.lagVelocity, this.goalVelocity, this.goalAcceleration, this.display]) v.set(0, 0, 0);
    this.previousGoal.copy(this.goal);
  }

  force() {
    const settings = this.settings;
    const p = this.params;
    this.omega = 2 * Math.PI * p.frequency / settings.softness;
    this.zeta = p.damping / settings.bounce;
    const k = this.omega * this.omega;
    const drift = scratch.b.copy(GRAVITY).applyQuaternion(this.bindInverse).applyQuaternion(this.worldQuaternion);
    this.acceleration.copy(this.offset).multiplyScalar(-k).addScaledVector(this.normal, -k * (NORMAL_STIFFNESS - 1) * this.offset.dot(this.normal))
      .sub(scratch.a.copy(this.goalAcceleration).multiply(this.inertia)).addScaledVector(GRAVITY, p.gravity * settings.gravity).addScaledVector(drift, -p.gravity);
    for (const [other, strength] of this.coupled) this.acceleration.addScaledVector(scratch.a.copy(other.offset).sub(this.offset), strength * k);
  }

  integrate(h) {
    const drag = 2 * this.zeta * this.omega * h;
    const tangent = 1 / (1 + drag), normal = 1 / (1 + drag * NORMAL_DAMPING);
    this.velocity.addScaledVector(this.acceleration, h);
    const along = this.velocity.dot(this.normal);
    this.velocity.multiplyScalar(tangent).addScaledVector(this.normal, along * (normal - tangent));
    this.offset.addScaledVector(this.velocity, h);
    if (this.obstacles.length) this.collide(h);
    const limit = this.reach * 1.5;
    if (this.offset.lengthSq() > limit * limit) {
      const outward = scratch.a.copy(this.offset).normalize();
      this.offset.copy(outward).multiplyScalar(limit);
      this.velocity.addScaledVector(outward, -Math.max(0, this.velocity.dot(outward)));
    }
    if (this.stages === 2) {
      const fast = this.omega * 2.0;
      const pull = scratch.a.copy(this.offset).sub(this.lagOffset).multiplyScalar(fast * fast).addScaledVector(this.lagVelocity, -2 * 0.7 * fast);
      this.lagVelocity.addScaledVector(pull, h);
      this.lagOffset.addScaledVector(this.lagVelocity, h);
    } else {
      this.lagOffset.copy(this.offset);
    }
  }

  collide(h) {
    const point = collision.point.copy(this.goal).add(this.offset);
    for (const shape of this.obstacles) {
      const away = collision.offset;
      const gap = capsuleGap(shape, point, away);
      const distance = away.length();
      if (gap >= 0 || distance < 1e-6) continue;
      away.divideScalar(distance);
      const push = Math.min(-gap, h);
      this.offset.addScaledVector(away, push);
      point.addScaledVector(away, push);
      const inward = this.velocity.dot(away);
      if (inward < 0) this.velocity.addScaledVector(away, -inward);
    }
  }

  kick(velocity) {
    if (this.leader) return;
    this.velocity.add(velocity);
    if (this.stages === 2) this.lagVelocity.add(velocity);
  }

  apply(dt, inhale) {
    const settings = this.settings;
    const p = this.params, bone = this.bone;
    const amount = settings.regions[this.region] ? settings.strength : 0;
    if (this.leader) {
      const blend = p.lag && amount ? 1 - Math.exp(-dt / p.lag) : 1;
      this.display.lerp(this.leader.display, blend);
    } else {
      this.display.copy(this.lagOffset);
      if (this.region === "belly") this.display.addScaledVector(this.normal, 0.0045 * inhale);
      saturate(this.display.multiplyScalar(amount), this.reach * Math.max(amount, 1));
    }
    this.shown.copy(this.goal).add(this.display);
    const rest = scratch.a.copy(this.goal).sub(this.head).normalize();
    const reach = scratch.b.copy(this.shown).sub(this.head);
    const length = reach.length();
    const swing = scratch.q.setFromUnitVectors(rest, reach.divideScalar(length));
    const parent = bone.parent;
    parent.matrixWorld.decompose(scratch.c, scratch.q2, scratch.s);
    bone.quaternion.copy(scratch.q2.invert().multiply(swing.multiply(this.worldQuaternion)));
    bone.position.copy(parent.worldToLocal(scratch.c.copy(this.display).multiplyScalar(p.translate).add(this.head)));
    if (this.leaf) {
      const stretch = 1 + p.squash * Math.tanh((length / p.length - 1) / Math.max(p.squash, 1e-3));
      bone.scale.set(this.restScale.x / Math.sqrt(stretch), this.restScale.y * stretch, this.restScale.z / Math.sqrt(stretch));
    }
    bone.updateMatrixWorld(true);
    this.marker.position.copy(this.shown);
  }
}

export function weld(position) {
  const keys = new Map(), master = new Int32Array(position.count);
  for (let i = 0; i < position.count; i++) {
    const key = `${position.getX(i).toFixed(5)},${position.getY(i).toFixed(5)},${position.getZ(i).toFixed(5)}`;
    if (!keys.has(key)) keys.set(key, i);
    master[i] = keys.get(key);
  }
  return master;
}

const PUSHERS = [...["l", "r"].flatMap((s) => [[`thigh_${s}`, 0.3, 1.0], [`calf_${s}`, 0.0, 0.9], [`upperarm_${s}`, 0.3, 1.0], [`lowerarm_${s}`, 0.0, 1.0]])];
const PUSH_MARGIN = 0.012;

export function patch(material, key, change) {
  const base = material.onBeforeCompile, cacheKey = material.customProgramCacheKey.bind(material);
  material.onBeforeCompile = (shader, renderer) => {
    base.call(material, shader, renderer);
    change(shader);
  };
  material.customProgramCacheKey = () => `${cacheKey()}|${key}`;
  material.needsUpdate = true;
}

function deformable(material) {
  if (material.userData.deformable) return;
  material.userData.deformable = true;
  patch(material, "deform", (shader) => {
    shader.vertexShader = "attribute vec3 deform;\n" + shader.vertexShader.replace("#include <morphtarget_vertex>", "#include <morphtarget_vertex>\ntransformed += deform;");
  });
}

class Deformer {
  constructor(mesh, colliders, select, contact) {
    this.mesh = mesh;
    const geometry = mesh.geometry, position = geometry.attributes.position;
    const skinIndex = geometry.attributes.skinIndex, skinWeight = geometry.attributes.skinWeight;
    const master = weld(position);
    const active = [];
    for (let i = 0; i < position.count; i++) if (master[i] === i && select(i)) active.push(i);
    this.active = Int32Array.from(active);
    this.slot = new Int32Array(position.count).fill(-1);
    this.active.forEach((v, n) => (this.slot[v] = n));
    this.master = master;
    const n = this.active.length;
    this.bind = Float32Array.from([...this.active].flatMap((v) => [position.getX(v), position.getY(v), position.getZ(v)]));
    this.bones = Uint16Array.from([...this.active].flatMap((v) => [0, 1, 2, 3].map((k) => skinIndex.getComponent(v, k))));
    this.weights = Float32Array.from([...this.active].flatMap((v) => [0, 1, 2, 3].map((k) => skinWeight.getComponent(v, k))));
    this.skinned = new Float32Array(n * 3);
    this.linear = new Float32Array(n * 9);
    this.contact = new Float32Array(n * 3);
    this.copies = Array.from({ length: n }, () => []);
    for (let i = 0; i < position.count; i++) if (this.slot[master[i]] >= 0) this.copies[this.slot[master[i]]].push(i);
    this.morph = new THREE.Float32BufferAttribute(new Float32Array(position.count * 3), 3);
    this.morph.setUsage(THREE.DynamicDrawUsage);
    geometry.setAttribute("deform", this.morph);
    deformable(mesh.material);
    const bones = mesh.skeleton.bones;
    const family = (root) => new Set(bones.map((b, i) => { for (let o = b; o; o = o.parent) if (o === root) return i; return -1; }).filter((i) => i >= 0));
    const limbs = new Set(PUSHERS.flatMap(([name]) => [...family(colliders.find((c) => c.bone.name === name).bone)]));
    const share = (v, members) => {
      let w = 0;
      for (let k = 0; k < 4; k++) if (members.has(this.bones[4 * v + k])) w += this.weights[4 * v + k];
      return w;
    };
    this.pushers = PUSHERS.map(([name, from, scale]) => {
      const collider = colliders.find((c) => c.bone.name === name);
      const members = family(collider.bone);
      const exempt = Uint8Array.from({ length: n }, (_, v) => (share(v, contact.torso ? limbs : members) > 0.3 ? 1 : 0));
      return { collider, from, radius: collider.radius * scale * contact.scale + contact.margin, exempt, head: new THREE.Vector3(), axis: new THREE.Vector3() };
    });
  }

  skin() {
    this.contact.fill(0);
    const m = this.mesh.skeleton.boneMatrices, bind = this.bind, bones = this.bones, w = this.weights, out = this.skinned, linear = this.linear;
    for (let n = 0, count = this.active.length; n < count; n++) {
      const x = bind[3 * n], y = bind[3 * n + 1], z = bind[3 * n + 2];
      let a0 = 0, a1 = 0, a2 = 0, a4 = 0, a5 = 0, a6 = 0, a8 = 0, a9 = 0, a10 = 0, t0 = 0, t1 = 0, t2 = 0;
      for (let k = 0; k < 4; k++) {
        const weight = w[4 * n + k];
        if (weight === 0) continue;
        const o = bones[4 * n + k] * 16;
        a0 += weight * m[o]; a1 += weight * m[o + 1]; a2 += weight * m[o + 2];
        a4 += weight * m[o + 4]; a5 += weight * m[o + 5]; a6 += weight * m[o + 6];
        a8 += weight * m[o + 8]; a9 += weight * m[o + 9]; a10 += weight * m[o + 10];
        t0 += weight * m[o + 12]; t1 += weight * m[o + 13]; t2 += weight * m[o + 14];
      }
      out[3 * n] = a0 * x + a4 * y + a8 * z + t0;
      out[3 * n + 1] = a1 * x + a5 * y + a9 * z + t1;
      out[3 * n + 2] = a2 * x + a6 * y + a10 * z + t2;
      const o = 9 * n;
      linear[o] = a0; linear[o + 1] = a1; linear[o + 2] = a2;
      linear[o + 3] = a4; linear[o + 4] = a5; linear[o + 5] = a6;
      linear[o + 6] = a8; linear[o + 7] = a9; linear[o + 8] = a10;
    }
  }

  push() {
    for (const pusher of this.pushers) {
      const bone = pusher.collider.bone;
      pusher.head.setFromMatrixPosition(bone.matrixWorld);
      pusher.axis.set(0, pusher.collider.length, 0).applyMatrix4(bone.matrixWorld).sub(pusher.head);
    }
    const p = this.skinned, out = this.contact;
    for (const pusher of this.pushers) {
      const hx = pusher.head.x, hy = pusher.head.y, hz = pusher.head.z, ax = pusher.axis.x, ay = pusher.axis.y, az = pusher.axis.z;
      const inv = 1 / (ax * ax + ay * ay + az * az), r = pusher.radius, exempt = pusher.exempt;
      for (let n = 0, count = this.active.length; n < count; n++) {
        if (exempt[n]) continue;
        const px = p[3 * n] + out[3 * n] - hx, py = p[3 * n + 1] + out[3 * n + 1] - hy, pz = p[3 * n + 2] + out[3 * n + 2] - hz;
        const t = Math.min(1, Math.max(pusher.from, (px * ax + py * ay + pz * az) * inv));
        const dx = px - ax * t, dy = py - ay * t, dz = pz - az * t;
        const d2 = dx * dx + dy * dy + dz * dz;
        if (d2 >= r * r || d2 < 1e-12) continue;
        const d = Math.sqrt(d2), s = (r - d) / d;
        out[3 * n] += dx * s; out[3 * n + 1] += dy * s; out[3 * n + 2] += dz * s;
      }
    }
  }

  write(offset) {
    const linear = this.linear, morph = this.morph.array;
    for (let n = 0, count = this.active.length; n < count; n++) {
      const dx = offset[3 * n], dy = offset[3 * n + 1], dz = offset[3 * n + 2];
      const o = 9 * n;
      const a0 = linear[o], b = linear[o + 1], c = linear[o + 2], e = linear[o + 3], f = linear[o + 4], g = linear[o + 5], i = linear[o + 6], j = linear[o + 7], k = linear[o + 8];
      const det = a0 * (f * k - g * j) - e * (b * k - c * j) + i * (b * g - c * f);
      const r = det !== 0 ? 1 / det : 0;
      const bx = ((f * k - g * j) * dx + (i * g - e * k) * dy + (e * j - i * f) * dz) * r;
      const by = ((c * j - b * k) * dx + (a0 * k - i * c) * dy + (i * b - a0 * j) * dz) * r;
      const bz = ((b * g - c * f) * dx + (e * c - a0 * g) * dy + (a0 * f - e * b) * dz) * r;
      for (const copy of this.copies[n]) { morph[3 * copy] = bx; morph[3 * copy + 1] = by; morph[3 * copy + 2] = bz; }
    }
    this.morph.needsUpdate = true;
  }
}

class HemDriver {
  constructor(thigh) {
    this.thigh = thigh;
    this.center = new THREE.Vector3();
    this.velocity = new THREE.Vector3();
    this.offset = new THREE.Vector3();
    this.display = new THREE.Vector3();
  }

  update(dt, steps, h, strength) {
    const goal = scratch.a.set(0, this.thigh.length * 0.4, 0).applyMatrix4(this.thigh.bone.matrixWorld);
    if (!dt || goal.distanceTo(this.center) > TELEPORT_DISTANCE) {
      this.velocity.set(0, 0, 0);
      this.offset.set(0, 0, 0);
    } else {
      const motion = scratch.b.subVectors(goal, this.center).divideScalar(dt).clampLength(0, 8);
      for (let i = 0; i < steps; i++) {
        this.velocity.addScaledVector(this.offset, -380 * h).addScaledVector(motion, 5.2 * h).multiplyScalar(1 / (1 + 20 * h));
        this.offset.addScaledVector(this.velocity, h).addScaledVector(motion, -0.37 * h);
      }
    }
    this.center.copy(goal);
    const height = this.thigh.bone.matrixWorld.elements[13] - goal.y;
    this.lift = strength * (1 - THREE.MathUtils.smoothstep(height / this.thigh.length, 0, 0.34));
    this.display.copy(this.offset).multiplyScalar(strength);
    this.display.y *= 0.3;
    saturate(this.display, 0.038);
  }
}

class Contact extends Deformer {
  constructor(mesh, colliders, hem) {
    super(mesh, colliders, () => true, { torso: false, scale: 1, margin: hem ? 0.017 : PUSH_MARGIN });
    this.hem = hem;
    if (hem) {
      for (const pusher of this.pushers) pusher.exempt.fill(0);
      this.side = Float32Array.from(this.active, (_, n) => THREE.MathUtils.smoothstep(this.bind[3 * n], -0.15, 0.15));
      this.flex = Float32Array.from(this.active, (_, n) => THREE.MathUtils.smoothstep(hem.top - this.bind[3 * n + 1], 0.075, 0.335));
      this.flank = Float32Array.from(this.active, (_, n) => THREE.MathUtils.smoothstep(Math.abs(this.bind[3 * n]), 0.1, 0.21));
      const indices = mesh.geometry.index.array;
      this.start = Int32Array.from(indices, i => 3 * this.slot[this.master[i]]);
      this.end = Int32Array.from(this.start, (_, i) => this.start[i % 3 === 2 ? i - 2 : i + 1]);
      this.limit = Float32Array.from(this.start, (a, i) => 1.32 * scratch.a.fromArray(this.bind, a).distanceTo(scratch.b.fromArray(this.bind, this.end[i])));
    }
  }

  tension() {
    const base = this.skinned, d = this.contact;
    for (let i = 0; i < this.start.length; i++) {
      const a = this.start[i], b = this.end[i], limit = this.limit[i];
      const x = base[b] + d[b] - base[a] - d[a];
      const y = base[b + 1] + d[b + 1] - base[a + 1] - d[a + 1];
      const z = base[b + 2] + d[b + 2] - base[a + 2] - d[a + 2];
      const squared = x * x + y * y + z * z;
      if (squared <= limit * limit) continue;
      const correction = 0.5 * (1 - limit / Math.sqrt(squared));
      d[a] += x * correction; d[a + 1] += y * correction; d[a + 2] += z * correction;
      d[b] -= x * correction; d[b + 1] -= y * correction; d[b + 2] -= z * correction;
    }
  }

  drape() {
    const { left, right } = this.hem;
    for (let n = 0; n < this.active.length; n++) {
      if (!this.flex[n]) continue;
      const center = scratch.a.lerpVectors(right.center, left.center, this.side[n]);
      const radial = scratch.b.fromArray(this.skinned, 3 * n).sub(center).normalize();
      const delta = scratch.c.lerpVectors(right.display, left.display, this.side[n]);
      const lift = this.flank[n] * THREE.MathUtils.lerp(right.lift, left.lift, this.side[n]);
      delta.y -= 0.039 * lift;
      delta.addScaledVector(radial, Math.max(0, -delta.dot(radial) - 0.004));
      delta.multiplyScalar(this.flex[n]).toArray(this.contact, 3 * n);
    }
  }

  update() {
    if (!this.mesh.visible) return;
    this.mesh.skeleton.update();
    this.skin();
    if (this.hem) this.drape();
    this.push();
    if (this.hem) for (let pass = 0; pass < 2; pass++) this.tension();
    this.write(this.contact);
  }
}

const TENDON = { radius: 0.011, depth: 0.0045, rest: 0.25, turn: 0.8, flex: 0.5 };

function tendons(mesh) {
  const bones = mesh.skeleton.bones, bind = (name) => new THREE.Vector3().setFromMatrixPosition(mesh.skeleton.boneInverses[bones.findIndex((b) => b.name === name)].clone().invert());
  const skull = bind("head"), sternum = bind("clavicle_l").add(bind("clavicle_r")).multiplyScalar(0.5);
  const position = mesh.geometry.attributes.position, normal = mesh.geometry.attributes.normal;
  return [1, -1].map((side) => {
    const top = skull.clone().add(new THREE.Vector3(0.045 * side, -0.005, -0.012)), bottom = sternum.clone().add(new THREE.Vector3(0.016 * side, 0.0, 0.03));
    const axis = bottom.clone().sub(top), outward = new THREE.Vector3(side, 0, 1).normalize(), p = new THREE.Vector3(), n = new THREE.Vector3();
    return Float32Array.from({ length: position.count }, (_, i) => {
      p.fromBufferAttribute(position, i).sub(top);
      const t = THREE.MathUtils.clamp(p.dot(axis) / axis.lengthSq(), 0, 1);
      const distance = p.addScaledVector(axis, -t).length();
      const facing = n.fromBufferAttribute(normal, i).dot(outward);
      return facing > 0 ? Math.exp(-((distance / TENDON.radius) ** 2)) * Math.sin(Math.PI * t) ** 0.5 * facing : 0;
    });
  });
}

class Flesh extends Deformer {
  constructor(mesh, colliders, springs, settings) {
    const geometry = mesh.geometry;
    const skinIndex = geometry.attributes.skinIndex, skinWeight = geometry.attributes.skinWeight;
    const region = new Map(springs.filter((s) => s.region !== "braid").map((s) => [s.bone, s.region]));
    const soft = mesh.skeleton.bones.map((bone) => region.get(bone));
    const softness = new Float32Array(geometry.attributes.position.count);
    const regions = new Array(softness.length);
    for (let i = 0; i < softness.length; i++) {
      let s = 0, strongest = 0;
      for (let k = 0; k < 4; k++) {
        const area = soft[skinIndex.getComponent(i, k)];
        if (!area) continue;
        const weight = skinWeight.getComponent(i, k);
        s += weight;
        if (weight > strongest) {
          regions[i] = area;
          strongest = weight;
        }
      }
      softness[i] = Math.min(1, s * 1.6);
    }
    const neck = tendons(mesh);
    super(mesh, colliders, (i) => softness[i] > 0.02 || neck[0][i] > 0.02 || neck[1][i] > 0.02, { torso: true, scale: 0.85, margin: 0 });
    this.settings = settings;
    this.regions = Array.from(this.active, (v) => regions[v]);
    this.neck = neck.map((mask) => Float32Array.from(this.active, (v) => mask[v]));
    this.normals = Float32Array.from([...this.active].flatMap((v) => [0, 1, 2].map((k) => geometry.attributes.normal.array[3 * v + k])));
    this.chest = mesh.skeleton.bones.find((b) => b.name === "spine_03");
    this.head = mesh.skeleton.bones.find((b) => b.name === "head");
    const master = this.master, slot = this.slot;
    const links = Array.from(this.active, () => new Set());
    const index = geometry.index.array;
    for (let t = 0; t < index.length; t += 3) {
      for (let e = 0; e < 3; e++) {
        const a = slot[master[index[t + e]]], b = slot[master[index[t + ((e + 1) % 3)]]];
        if (a >= 0 && b >= 0 && a !== b) { links[a].add(b); links[b].add(a); }
      }
    }
    this.start = new Int32Array(this.active.length + 1);
    this.active.forEach((_, n) => (this.start[n + 1] = this.start[n] + links[n].size));
    this.neighbors = new Int32Array(this.start[this.active.length]);
    links.forEach((set, n) => this.neighbors.set([...set], this.start[n]));
    const n = this.active.length;
    this.softness = Float32Array.from(this.active, (v) => softness[v]);
    this.previous = new Float32Array(n * 3);
    this.motion = new Float32Array(n * 3);
    this.accel = new Float32Array(n * 3);
    this.velocity = new Float32Array(n * 3);
    this.offset = new Float32Array(n * 3);
    this.shown = new Float32Array(n * 3);
    this.covered = new Int32Array(n);
    this.masks = new Map();
  }

  reset() {
    this.mesh.skeleton.update();
    this.skin();
    this.previous.set(this.skinned);
    this.motion.fill(0);
    this.accel.fill(0);
    this.offset.fill(0);
    this.velocity.fill(0);
    this.previousDt = 0;
  }

  cover(meshes, on) {
    for (const mesh of meshes) {
      const mask = this.masks.get(mesh) || this.measure(mesh);
      for (let n = 0; n < mask.length; n++) this.covered[n] += on ? mask[n] : -mask[n];
    }
  }

  measure(mesh) {
    const position = mesh.geometry.attributes.position, cell = 0.045, grid = new Map();
    for (let i = 0; i < position.count; i++) {
      const key = `${Math.floor(position.getX(i) / cell)},${Math.floor(position.getY(i) / cell)},${Math.floor(position.getZ(i) / cell)}`;
      (grid.get(key) || grid.set(key, []).get(key)).push(i);
    }
    const mask = new Uint8Array(this.active.length);
    for (let n = 0; n < this.active.length; n++) {
      const x = this.bind[3 * n], y = this.bind[3 * n + 1], z = this.bind[3 * n + 2];
      const cx = Math.floor(x / cell), cy = Math.floor(y / cell), cz = Math.floor(z / cell);
      let distance = cell * cell;
      search: for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
        for (const i of grid.get(`${cx + dx},${cy + dy},${cz + dz}`) || []) {
          distance = Math.min(distance, (position.getX(i) - x) ** 2 + (position.getY(i) - y) ** 2 + (position.getZ(i) - z) ** 2);
          if (distance <= 0.025 ** 2) break search;
        }
      }
      mask[n] = Math.round(255 * (1 - THREE.MathUtils.smoothstep(Math.sqrt(distance), 0.025, cell)));
    }
    this.masks.set(mesh, mask);
    return mask;
  }

  poke(point, direction, strength) {
    for (let n = 0, count = this.active.length; n < count; n++) {
      const dx = this.skinned[3 * n] - point.x, dy = this.skinned[3 * n + 1] - point.y, dz = this.skinned[3 * n + 2] - point.z;
      const falloff = Math.exp(-(dx * dx + dy * dy + dz * dz) / (0.06 * 0.06)) * strength;
      this.velocity[3 * n] += direction.x * falloff; this.velocity[3 * n + 1] += direction.y * falloff; this.velocity[3 * n + 2] += direction.z * falloff;
    }
  }

  step(h) {
    const settings = this.settings;
    const count = this.active.length, d = this.offset, v = this.velocity, soft = this.softness, start = this.start, nb = this.neighbors, a = this.accel;
    const frequency = settings.fleshFrequency / settings.softness, zeta = 0.22 / settings.bounce, couple = settings.fleshCoupling;
    for (let n = 0; n < count; n++) {
      const omega = 2 * Math.PI * frequency * (1.35 - 0.45 * soft[n]);
      const kick = omega * omega * h, drag = 1 / (1 + 2 * zeta * omega * h);
      let sx = 0, sy = 0, sz = 0;
      const from = start[n], to = start[n + 1];
      for (let e = from; e < to; e++) { const j = 3 * nb[e]; sx += d[j]; sy += d[j + 1]; sz += d[j + 2]; }
      const spread = to > from ? couple * kick / (to - from) : 0;
      const pull = kick + (to - from) * spread, i = 3 * n;
      v[i] = (v[i] + sx * spread - pull * d[i] - 0.5 * a[i] * h) * drag;
      v[i + 1] = (v[i + 1] + sy * spread - pull * d[i + 1] - 0.5 * a[i + 1] * h) * drag;
      v[i + 2] = (v[i + 2] + sz * spread - pull * d[i + 2] - 0.5 * a[i + 2] * h) * drag;
    }
    for (let i = 0; i < d.length; i++) d[i] += v[i] * h;
  }

  update(dt, steps, h) {
    const settings = this.settings;
    this.mesh.skeleton.update();
    this.skin();
    const p = this.skinned, previous = this.previous, motion = this.motion, a = this.accel;
    if (dt > 0) {
      const interval = (dt + this.previousDt) / 2;
      for (let i = 0; i < p.length; i++) {
        const velocity = (p[i] - previous[i]) / dt;
        a[i] = THREE.MathUtils.clamp((velocity - motion[i]) / interval, -MAX_ACCELERATION, MAX_ACCELERATION);
        motion[i] = velocity;
      }
      this.previousDt = dt;
    }
    previous.set(p);
    for (let s = 0; s < steps; s++) this.step(h);
    this.push();
    const relative = this.chest.getWorldQuaternion(scratch.q).invert().multiply(this.head.getWorldQuaternion(scratch.q2));
    const forward = scratch.a.set(0, 0, 1).applyQuaternion(relative);
    const yaw = Math.atan2(forward.x, forward.z), flex = Math.max(0, -Math.asin(THREE.MathUtils.clamp(forward.y, -1, 1)));
    const effort = TENDON.rest + 0.5 * Math.min(1, flex / TENDON.flex);
    const tension = [effort + Math.min(1, Math.max(0, -yaw) / TENDON.turn), effort + Math.min(1, Math.max(0, yaw) / TENDON.turn)];
    const linear = this.linear, normals = this.normals;
    const d = this.offset, soft = this.softness, shown = this.shown, contact = this.contact, limit = 0.012;
    for (let n = 0, count = this.active.length; n < count; n++) {
      const length = Math.hypot(d[3 * n], d[3 * n + 1], d[3 * n + 2]);
      const amount = settings.regions[this.regions[n]] ? settings.flesh * settings.strength * soft[n] : 0;
      const free = Math.max(0, 1 - this.covered[n] / 255);
      const scale = length > 1e-9 ? free * limit * Math.tanh(length * amount / limit) / length : 0;
      const bulge = TENDON.depth * (tension[0] * this.neck[0][n] + tension[1] * this.neck[1][n]);
      const nx = normals[3 * n], ny = normals[3 * n + 1], nz = normals[3 * n + 2], o = 9 * n;
      const wx = linear[o] * nx + linear[o + 3] * ny + linear[o + 6] * nz, wy = linear[o + 1] * nx + linear[o + 4] * ny + linear[o + 7] * nz, wz = linear[o + 2] * nx + linear[o + 5] * ny + linear[o + 8] * nz;
      const i = 3 * n;
      const radial = d[i] * wx + d[i + 1] * wy + d[i + 2] * wz;
      const normal = bulge - 0.65 * radial * scale;
      shown[i] = d[i] * scale + contact[i] + normal * wx;
      shown[i + 1] = d[i + 1] * scale + contact[i + 1] + normal * wy;
      shown[i + 2] = d[i + 2] * scale + contact[i + 2] + normal * wz;
    }
    this.write(shown);
  }
}

export function createDynamics({ model, scene, settings, body, garments }) {
  const springs = [];
  model.traverse((o) => {
    if (o.isBone && o.userData.jiggle) springs.push(new Spring(o, scene, settings));
  });
  const skeleton = model.getObjectByName("Armature");
  const colliders = JSON.parse(skeleton.userData.colliders).map((c) => ({ ...c, bone: skeleton.getObjectByName(c.bone) }));
  const depth = (o) => (o.parent ? depth(o.parent) + 1 : 0);
  springs.sort((a, b) => depth(a.bone) - depth(b.bone));
  const byName = Object.fromEntries(springs.map((s) => [s.bone.name, s]));
  const flesh = new Flesh(body, colliders, springs, settings);
  const hem = {
    left: new HemDriver(colliders.find((c) => c.bone.name === "thigh_l")),
    right: new HemDriver(colliders.find((c) => c.bone.name === "thigh_r")),
    top: Math.max(...garments.Skirt.map((mesh) => mesh.geometry.boundingBox.max.y)),
  };
  const contacts = Object.entries(garments).filter(([name]) => /(Belt|Skirt|Mantle)$/.test(name))
    .flatMap(([name, meshes]) => meshes.map(mesh => new Contact(mesh, colliders, name.endsWith("Skirt") ? hem : null)));
  model.updateMatrixWorld(true);
  for (const spring of springs) {
    spring.chained = Boolean(byName[spring.bone.parent.name]);
    const tip = spring.bone.localToWorld(spring.tail.clone());
    spring.obstacles = spring.region === "braid" ? colliders.filter((c) => !c.bone.name.includes("arm") && capsuleGap(c, tip, new THREE.Vector3()) > 0) : [];
    if (spring.params.follow) spring.leader = byName[spring.params.follow];
  }
  for (const [a, b, strength] of COUPLING) {
    if (!byName[a] || !byName[b]) continue;
    byName[a].coupled.push([byName[b], strength]);
    byName[b].coupled.push([byName[a], strength]);
  }
  for (const spring of springs) spring.capture();
  const roots = springs.filter((s) => !s.chained && !s.leader);
  const followers = springs.filter((s) => s.leader);
  const chains = springs.filter((s) => s.chained);
  const lastPosition = new THREE.Vector3();
  let first = true;
  function update(dt, inhale) {
    const reset = first || lastPosition.distanceTo(model.position) > TELEPORT_DISTANCE;
    if (reset) {
      for (const spring of springs) spring.reset();
      flesh.reset();
      first = false;
    }
    lastPosition.copy(model.position);
    const steps = Math.ceil(dt / STEP);
    const h = dt / Math.max(steps, 1);
    for (const spring of roots) {
      spring.aim();
      spring.track(dt);
    }
    for (let i = 0; i < steps; i++) {
      for (const spring of roots) spring.force();
      for (const spring of roots) spring.integrate(h);
    }
    for (const spring of roots) spring.apply(dt, inhale);
    for (const spring of followers) {
      spring.aim();
      spring.apply(dt, inhale);
    }
    for (const spring of chains) {
      spring.aim();
      spring.track(dt);
      for (let i = 0; i < steps; i++) {
        spring.force();
        spring.integrate(h);
      }
      spring.apply(dt, inhale);
    }
    flesh.update(dt, steps, h);
    hem.left.update(reset ? 0 : dt, steps, h, settings.strength);
    hem.right.update(reset ? 0 : dt, steps, h, settings.strength);
    for (const contact of contacts) contact.update();
  }
  return { springs, contacts, flesh, update };
}
