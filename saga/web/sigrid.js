import * as THREE from "three";
import { Actor } from "./acting.js";
import { Arm, Hull, LIMBS, REGION, Veil, Weapon, elbow, fold } from "./contact.js";
import { geometry, skeleton } from "./asset.js";
import { Animator, turn } from "./motion.js";
import { tailored } from "./fabric.js";
import { Cape } from "./cape.js";
import { Chain, Cloth, Flesh, Overlay, approach, quality, wind } from "./physics.js";
import { bakeSkin, morphing, skinDepth, skinMaterial } from "./skin.js";
import { Strands } from "./strands.js";
import { eyeMaterial, gearMaterial } from "./gear.js";

const SOLE = 0.012, SINK = 0.070;
const RAD = Math.PI / 180, KAPPA = 4.5 * RAD, TIP = 9 * RAD, FAINT = 0.008;
const UP = new THREE.Vector3(0, 1, 0), X = new THREE.Vector3(1, 0, 0);
const v = new THREE.Vector3(), w = new THREE.Vector3(), q = new THREE.Quaternion();
const step = THREE.MathUtils.smoothstep, clamp = THREE.MathUtils.clamp;

export class Sigrid {
  constructor(asset, scene, shared, renderer, world) {
    this.world = world; this.asset = asset; this.shared = shared;
    const body = (this.body = skeleton(asset));
    body.rig.computeBoneTexture();
    shared.boneTexture = { value: body.rig.boneTexture };
    scene.add(body.root);
    const skin = geometry(asset, "skin", { scalp: "scalp" });
    this.maps = bakeSkin(renderer, skin, asset);
    const face = { eyeRest: { value: asset.eyes.map((e) => new THREE.Vector3(...e)) }, eyeSize: { value: asset.eyes[0][3] }, wrapScale: { value: 1 } };
    this.shapes = morphing(asset, face);
    this.morphs = face.morphs.value; this.sides = face.sides.value;
    const mesh = (g, m) => { const o = new THREE.SkinnedMesh(g, m); o.bind(body.rig, new THREE.Matrix4()); o.castShadow = o.receiveShadow = true; o.frustumCulled = false; scene.add(o); return o; };
    this.skin = mesh(skin, skinMaterial(this.maps, face, asset, asset.eyes));
    this.skin.customDepthMaterial = skinDepth(face, asset);
    this.gear = mesh(geometry(asset, "gear", { edge: "edge", material: "material" }), gearMaterial(shared));
    this.axe = mesh(geometry(asset, "axe", { edge: "edge", material: "material" }), gearMaterial(shared, { side: THREE.DoubleSide }));
    shared.pupil = { value: 0.36 };
    const headRest = body.bone("head").rest.world.clone().invert();
    this.eyes = asset.eyes.map((e) => {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(e[3] * 0.985, 64, 48), eyeMaterial(shared));
      const socket = new THREE.Group();
      new THREE.Matrix4().multiplyMatrices(headRest, new THREE.Matrix4().makeTranslation(e[0], e[1], e[2])).decompose(socket.position, socket.quaternion, socket.scale);
      socket.add(eye); body.bone("head").add(socket);
      eye.receiveShadow = true;
      return { socket, eye, x: 0, y: 0, axis: Math.sign(e[0]) * KAPPA };
    });
    shared.windDirection = { value: new THREE.Vector3() };
    const strands = { ...shared, morphs: face.morphs, sides: face.sides };
    this.hair = new Strands(asset, "hair", body, strands, { kind: "HAIR", thickness: 0.00024, sway: 0.009, gloss: 0.85, extinction: 26, colors: [[0.075, 0.024, 0.011], [0.215, 0.076, 0.031], [0.42, 0.200, 0.098]] });
    this.fur = new Strands(asset, "fur", body, strands, { kind: "FUR", thickness: 0.00042, sway: 0.006, gloss: 0.32, extinction: 40, colors: [[0.030, 0.022, 0.018], [0.115, 0.080, 0.056], [0.33, 0.275, 0.22]] });
    this.fine = new Strands(asset, "face", body, strands, { kind: "FACE", thickness: 0.0001, sway: 0, gloss: 0.5, extinction: 12 });
    for (const s of [this.hair, this.fur, this.fine]) { s.mesh.layers.set(1); scene.add(s.mesh); }
    this.flesh = new Flesh(asset, body);
    this.hull = new Hull(asset, body);
    const core = REGION.trunk | REGION.head | REGION.leg_l | REGION.leg_r;
    this.arms = [new Arm(this.hull, body, "r", core, quality.patience), new Arm(this.hull, body, "l", core | REGION.arm_r | REGION.hand_r, quality.patience)];
    this.weapon = new Weapon(this.hull, body, quality.patience);
    this.limbs = this.hull.probes(LIMBS);
    this.chains = [new Chain(body, this.hull, "braid", 10, { pull: [22, 8], damping: 0.7, air: 0.55, margin: 0.025, reach: 0.26, lay: 1 }),
      ...["lockl", "lockr"].map((name) => new Chain(body, this.hull, name, 5, { pull: [20, 11], damping: 0.7, air: 0.8, margin: 0.012, reach: 0.11 }))];
    this.cloths = [
      new Cloth(asset, body, "skirt", { cuts: [27, 45, 66, 84, 111], slack: (r) => 0.001 + 0.075 * r ** 1.5, bend: (r) => 0.10 + 0.5 * (1 - step(r, 0.22, 0.5)), mass: 1.9, windy: 0.7, layer: 1, berth: 0.004 }),
      new Cape(asset, body, "cloak")];
    this.cloths.splice(1, 0, new Overlay(asset, "strips", this.cloths[0], { cuts: [13, 27, 36, 45, 55, 66, 75, 84, 97, 111], lift: 0.006 }));
    [{ kind: 0, thick: 0.0028, pile: 0.0022 }, { kind: 13, thick: 0.0026 }, { kind: 12, thick: 0.0042, pile: 0.0034 }].forEach((look, i) => scene.add(this.cloths[i].mesh = tailored(this.cloths[i], shared, look)));
    this.veil = new Veil(this.hull, this.cloths.slice(0, 2), 4);
    this.animator = new Animator(asset, body);
    this.position = new THREE.Vector3(); this.heading = 0; this.gazeAt = null; this.headShare = 0.55; this.gaze = Object.fromEntries(["yaw", "pitch", "heed"].map((key) => [key, { at: 0, speed: 0 }]));
    this.actor = new Actor(asset.shapes, asset.faces); this.actor.settle();
    this.breath = 0; this.effort = 0; this.hold = 0; this.lift = 0; this.time = 0;
    this.feet = ["l", "r"].map((s) => {
      const leg = ["thigh", "calf", "foot"].map((name) => body.bone(`${name}_${s}`));
      return { side: s, leg, knee: elbow(leg), foot: leg[2], ball: body.bone(`ball_${s}`), last: null, down: false };
    });
    this.planted = { at: 1, speed: 0 };
  }

  teleport(x, z, heading) {
    this.position.set(x, 0, z); this.heading = heading;
    for (const c of this.cloths) c.fresh = true;
    for (const c of this.chains) c.fresh = true;
    this.flesh.reset();
    for (const arm of this.arms) arm.offset.set(0, 0, 0);
    this.weapon.swing.identity();
    for (const f of this.feet) f.last = null;
  }

  outfit({ cloak = true, axe = true, skirt = true } = {}) { this.cloths.forEach((c, i) => { c.mesh.visible = i < 2 ? skirt : cloak; }); this.axe.visible = axe; }

  update(dt) {
    const { body, world, shared } = this;
    this.time += dt; wind.time += dt;
    this.animator.update(dt);
    const [side, back] = this.animator.step, sin = Math.sin(this.heading), cos = Math.cos(this.heading);
    this.position.x += side * cos - back * sin; this.position.z += -side * sin - back * cos;
    const ground = world.heightAt(this.position.x, this.position.z);
    this.lift += (ground - this.lift) * (Math.abs(ground - this.lift) > 0.5 ? 1 : 1 - Math.exp(-dt * 14));
    body.root.position.set(this.position.x, this.lift + SOLE - SINK * this.depthOfSnow(), this.position.z);
    body.root.rotation.y = this.heading;
    body.root.updateMatrixWorld(true);
    this.plant(dt);
    this.look(dt);
    this.guard();
    body.root.updateMatrixWorld(true);
    this.flesh.update(dt);
    this.untangle(dt);
    const heightAt = (x, z) => world.heightAt(x, z);
    for (const chain of this.chains) chain.update(dt, this.hull);
    const [skirt, strips, cloak] = this.cloths;
    if (skirt.mesh.visible) { skirt.update(dt, this.hull); strips.update(); }
    if (cloak.mesh.visible) {
      const [chest, hips] = ["spine_03", "pelvis"].map((name) => new THREE.Vector3(0, 0, -1).transformDirection(body.rig.boneInverses[body.index[name]]).transformDirection(body.bones[body.index[name]].matrixWorld));
      const back = v.copy(chest).add(hips).setY(0).normalize();
      if (cloak.fresh) this.veil.kept.fill(NaN);
      this.veil.sort(Math.atan2(back.x, back.z), body.root.position, dt);
      cloak.update(dt, heightAt, this.veil, back, Math.max(chest.y, 0));
    }
    body.root.updateMatrixWorld(true);
    body.rig.update();
    this.express(dt);
    this.tread(dt);
    shared.windDirection.value.copy(wind.base).normalize();
  }

  depthOfSnow() { return step(this.lift, -1.0, -0.4); }

  plant(dt) {
    const { body, world } = this, share = approach(this.planted, ["Leap", "Jump"].includes(this.animator.current.name) ? 0 : 1, 16, dt);
    for (const { leg, knee, foot } of this.feet) {
      const goal = new THREE.Vector3().setFromMatrixPosition(foot.matrixWorld), shift = clamp(world.heightAt(goal.x, goal.z) - this.lift, -0.16, 0.16);
      goal.y += shift * share * (1 - step(goal.y - body.root.position.y, 0.14, 0.42));
      fold(leg, knee, goal);
    }
  }

  guard() {
    const hand = this.body.bone("hand_r"), { grip, axis } = this.asset.axe, back = hand.rest.world.clone().invert();
    hand.updateWorldMatrix(true, false);
    const at = new THREE.Vector3(...grip).applyMatrix4(back).applyMatrix4(hand.matrixWorld), along = new THREE.Vector3(...axis).transformDirection(back).transformDirection(hand.matrixWorld);
    const skull = this.point("head").add(v.set(0, 0.02, 0)).sub(at), angle = along.angleTo(skull), near = 1 - step(skull.length(), 0.62, 0.95), short = 1.25 - angle;
    const soft = short > 0.12 ? short : short > -0.12 ? (short + 0.12) ** 2 / 0.48 : 0;
    if (soft * near > 0.001) turn(hand, w.crossVectors(skull, along).normalize().clone(), soft * near);
  }

  untangle(dt) {
    const { hull } = this;
    hull.update();
    for (const arm of this.arms) { arm.free(dt, this.heading, 0.014); hull.sort(); }
    if (this.axe.visible) this.weapon.free(dt, this.animator.current.name === "Rest" ? 0.014 : 0.060);
    hull.update(this.limbs);
  }

  look(dt) {
    const { body } = this, head = body.bone("head"), neck = body.bone("neck_01");
    let yaw = 0, pitch = 0;
    if (this.gazeAt) {
      const origin = this.eyes[0].socket.getWorldPosition(v).add(this.eyes[1].socket.getWorldPosition(w)).multiplyScalar(0.5);
      const d = w.copy(this.gazeAt).sub(origin).applyAxisAngle(UP, -this.heading);
      yaw = Math.atan2(d.x, d.z); pitch = Math.atan2(d.y, Math.hypot(d.x, d.z));
    }
    const reach = Math.abs(yaw) > 1.75 ? 0 : 1;
    const [lookYaw, lookPitch, heed] = [clamp(yaw, -1.05, 1.05) * reach * this.headShare, clamp(pitch, -0.6, 0.6) * reach * this.headShare, this.gazeAt ? this.headShare : 0].map((goal, i) => approach(Object.values(this.gaze)[i], goal, 9, dt));
    const side = v.copy(X).applyAxisAngle(UP, this.heading).clone();
    if (heed > 0.001) {
      const forward = new THREE.Vector3(0, 0, 1).applyQuaternion(head.getWorldQuaternion(new THREE.Quaternion()).multiply(new THREE.Quaternion().setFromRotationMatrix(head.rest.world).invert()));
      forward.applyAxisAngle(UP, -this.heading);
      const own = Math.atan2(forward.x, forward.z), tilt = Math.asin(clamp(forward.y, -1, 1));
      turn(neck, UP, (lookYaw - own * heed) * 0.4); turn(neck, side, -(lookPitch - tilt * heed) * 0.4); neck.updateMatrixWorld(true);
      turn(head, UP, (lookYaw - own * heed) * 0.6); turn(head, side, -(lookPitch - tilt * heed) * 0.6); head.updateMatrixWorld(true);
    }
    const ahead = new THREE.Vector3(Math.sin(this.heading + lookYaw), 0, Math.cos(this.heading + lookYaw)), { nod, sway, lean, gazeX, gazeY } = this.actor.face;
    const chest = body.bone("spine_03"), trunk = this.actor.live ? 0.22 * this.actor.share : 0, tip = this.actor.lean("aside") * TIP, bow = this.actor.lean("ahead") * TIP;
    for (const [bone, way] of [[chest, 1], [neck, -1]]) { turn(bone, ahead, tip * way); turn(bone, side, bow * way); bone.updateMatrixWorld(true); }
    for (const [bone, share] of [[chest, trunk], [neck, 0.4 * (1 - trunk)], [head, 0.6 * (1 - trunk)]]) { turn(bone, UP, sway * share * RAD); turn(bone, side, nod * share * RAD); turn(bone, ahead, lean * share * RAD); bone.updateMatrixWorld(true); }
    for (const e of this.eyes) {
      let gx = 0, gy = 0;
      if (this.gazeAt) { const l = e.socket.worldToLocal(v.copy(this.gazeAt)); gx = Math.atan2(l.x, l.z); gy = Math.atan2(l.y, Math.hypot(l.x, l.z)); if (l.z < 0) gx = gy = 0; }
      const snap = 1 - Math.exp(-dt * 26);
      e.x += (clamp(gx, -0.52, 0.52) + gazeX - e.x) * snap; e.y += (clamp(gy, -0.34, 0.30) + gazeY - e.y) * snap;
      e.eye.rotation.set(-e.y, e.x + e.axis, 0, "YXZ");
    }
  }

  express(dt) {
    this.actor.update(dt);
    this.effort += ((["Run", "Leap", "Swing"].includes(this.animator.action?.name ?? this.animator.current.name) ? 1 : 0) - this.effort) * (1 - Math.exp(-dt * 0.9));
    this.breath += dt * (1.5 + 3.2 * this.effort);
    const act = this.actor.face, shut = ["lidL", "lidR"].map((key) => clamp(Math.max(act.blink, this.hold, this.actor.lean(key)), 0, 1)), lid = Math.min(...shut);
    this.eyes.forEach((e, i) => e.eye.scale.setScalar(1 - 0.09 * step(shut[i], 0.55, 0.95)));
    const drawn = (lid) => Math.max(lid, (0.085 - 0.16 * act.wide) * (1 - lid) + Math.max(0, -this.eyes[0].y) * 0.95);
    const inhale = Math.sin(this.breath), t = this.time;
    this.shapes.forEach((name, i) => { this.morphs[i] = name === "blink" ? Math.max(...shut.map(drawn)) : name === "squint" ? clamp(0.8 * act.squint + 0.7 * act.cheek + 0.22 * (act.smileL + act.smileR), 0, 0.85) * (1 - lid) : name === "shift" ? act.shift : Math.max(0, act[name]); });
    const jaw = this.shapes.indexOf("jaw");
    this.morphs[jaw] += this.effort * 0.10 * (0.5 - 0.5 * inhale);
    this.morphs[this.shapes.indexOf("close")] += 0.10 * (1 - step(this.morphs[jaw] + 0.5 * act.lowerDown + act.upperUp + act.funnel, 0.01, 0.16));
    this.morphs[this.shapes.indexOf("sneer")] += 0.10 * Math.max(0, inhale) * (0.3 + this.effort);
    this.morphs.forEach((share, i) => { this.morphs[i] = Math.sign(share) * Math.max(0, Math.abs(share) - FAINT); });
    this.morphs.forEach((share, i) => { this.sides[i * 2] = this.sides[i * 2 + 1] = share; });
    this.sides.set(shut.map(drawn));
    this.shared.pupil.value = 0.27 + 0.012 * Math.sin(t * 0.9) + 0.09 * this.shared.night.value;
    if (inhale < -0.2 && Math.random() < dt * (9 + 22 * this.effort)) {
      const head = this.body.bone("head"), mouth = v.set(this.asset.eyes[0][0] * 0, this.asset.eyes[0][1] - 0.074, this.asset.eyes[0][2] + 0.052).applyMatrix4(head.rest.world.clone().invert()).applyMatrix4(head.matrixWorld);
      const ahead = w.set(0, 0, 1).applyAxisAngle(UP, this.heading + this.gaze.yaw.at);
      this.world.puff.emit(mouth, ahead.multiplyScalar(0.42 + Math.random() * 0.2).add({ x: (Math.random() - 0.5) * 0.12, y: -0.04, z: (Math.random() - 0.5) * 0.12 }), 0.9 + Math.random() * 0.8, 0.020 + Math.random() * 0.012, [1, 1, 0.26]);
    }
  }

  tread(dt) {
    for (const f of this.feet) {
      const ball = new THREE.Vector3().setFromMatrixPosition(f.ball.matrixWorld), heel = v.setFromMatrixPosition(f.foot.matrixWorld);
      const ground = this.world.heightAt(ball.x, ball.z), low = ball.y - ground;
      const speed = f.last ? w.copy(ball).sub(f.last).divideScalar(dt) : w.set(0, 0, 0);
      const angle = Math.atan2(ball.x - heel.x, ball.z - heel.z);
      if (low < -0.005 && ground > -1.1) {
        const cx = heel.x * 0.42 + ball.x * 0.58, cz = heel.z * 0.42 + ball.z * 0.58;
        if (!f.down || !f.spot || Math.hypot(cx - f.spot.x, cz - f.spot.z) > 0.03) { this.world.stamp(cx, cz, angle); f.spot = { x: cx, z: cz }; }
      }
      const down = low < 0.0;
      if (down !== f.down && f.last && ground > -1.1) {
        const force = Math.min(1, Math.hypot(speed.x, speed.y, speed.z) / 3);
        for (let i = 0; i < 26 * force; i++) { const a = Math.random() * 6.28; this.world.puff.emit(new THREE.Vector3(ball.x + Math.cos(a) * 0.05, ground + 0.02, ball.z + Math.sin(a) * 0.05), new THREE.Vector3(speed.x * 0.22 + Math.cos(a) * 0.55 * force, 0.35 + Math.random() * 1.1 * force, speed.z * 0.22 + Math.sin(a) * 0.55 * force), 0.35 + Math.random() * 0.45, 0.010 + Math.random() * 0.022, [1, 1, 0.75]); }
        f.landed = down && force > 0.25;
      } else f.landed = false;
      f.down = down; f.last = ball;
    }
  }

  point(name, out = new THREE.Vector3()) {
    const b = this.body.bone(name);
    if (name === "head") return this.eyes[0].socket.getWorldPosition(out).add(this.eyes[1].socket.getWorldPosition(new THREE.Vector3())).multiplyScalar(0.5);
    return out.setFromMatrixPosition(b.matrixWorld);
  }
}
