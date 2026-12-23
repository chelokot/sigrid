import * as THREE from "three";

const UP = new THREE.Vector3(0, 1, 0);
const clamp = THREE.MathUtils.clamp;
const GAITS = { Walk: 1.3, Run: 4.8, Sneak: 0.8 };

export class Player {
  constructor(saga) {
    this.saga = saga;
    this.keys = new Set();
    this.yaw = 2.6; this.pitch = 0.12; this.distance = 3.5; this.front = false; this.speed = 0; this.busy = 0; this.combo = 0;
    this.camera = new THREE.Vector3(); this.target = new THREE.Vector3(); this.fresh = true; this.shake = 0;
  }

  get wish() {
    const k = this.keys, x = (k.has("KeyD") || k.has("ArrowRight")) - (k.has("KeyA") || k.has("ArrowLeft")), z = (k.has("KeyW") || k.has("ArrowUp")) - (k.has("KeyS") || k.has("ArrowDown"));
    return new THREE.Vector3(-x, 0, z).normalize();
  }

  jump() {
    if (this.busy > 0) return;
    const { sigrid } = this.saga, { animator } = sigrid;
    if (this.speed > 2.2) {
      const { leap } = sigrid.asset, period = animator.clips.Run.duration, late = (animator.current.time / period - leap.phase + 1.5) % 1 - 0.5;
      animator.play("Leap", 0.16, { loop: false, time: clamp(late * period, 0, leap.launch) });
      this.busy = animator.clips.Leap.duration - animator.current.time - 0.03; this.leaping = true;
    } else { animator.play("Jump", 0.12, { loop: false, rate: 1.12 }); this.busy = animator.clips.Jump.duration / 1.12 - 0.15; }
  }

  strike() {
    const { animator } = this.saga.sigrid;
    if (animator.action || this.busy > 0) return;
    animator.strike(1.15);
    this.hit = 0.44;
  }

  flurry() {
    const { animator } = this.saga.sigrid;
    if (animator.action || this.busy > 0) return;
    animator.play("Combo", 0.14, { loop: false });
    this.busy = animator.clips.Combo.duration - 0.2; this.speed = 0;
  }

  get feelings() {
    const { sigrid, world } = this.saga, { current, action } = sigrid.animator;
    if (action || ["Swing", "Combo", "Smash"].includes(current.name)) return ["fury"];
    if (current.name === "Cheer") return ["joy"];
    if (this.leaping || current.name === "Jump") return ["effort"];
    if (this.speed > 2.35) return ["run"];
    if (this.speed > 0.4) return [["resolve", 0.4], ["calm", 0.6]];
    if (this.front) return ["warm"];
    return world.name === "night" ? [["wonder", 0.7]] : ["calm", ["wistful", 0.25]];
  }

  update(dt) {
    const { sigrid, world } = this.saga, { animator } = sigrid;
    const wish = this.wish.applyAxisAngle(UP, this.yaw), moving = wish.lengthSq() > 0.01, sneaking = this.keys.has("KeyC") || this.keys.has("ControlLeft");
    this.busy = Math.max(0, this.busy - dt);
    sigrid.actor.feel(...this.feelings);
    const striking = Boolean(animator.action);
    const goal = moving ? (sneaking ? GAITS.Sneak : this.keys.has("ShiftLeft") ? GAITS.Run : GAITS.Walk) * (striking ? 0.45 : 1) : 0;
    if (this.leaping && this.busy > 0) this.speed = GAITS.Run;
    else { this.leaping = false; this.speed += clamp(goal - this.speed, -dt * 7.5, dt * 5.5); }
    if (this.busy > 0 && !this.leaping) this.speed *= Math.exp(-dt * 6);
    if (moving && !(this.busy > 0 && this.leaping)) {
      const want = Math.atan2(wish.x, wish.z), turn = Math.atan2(Math.sin(want - sigrid.heading), Math.cos(want - sigrid.heading));
      const step = clamp(turn * (1 - Math.exp(-dt * 9)), -dt * 6.5, dt * 6.5);
      sigrid.heading += step;
      if (Math.abs(turn) > 1.2) this.speed = Math.min(this.speed, 1.6);
    }
    sigrid.position.x += Math.sin(sigrid.heading) * this.speed * dt;
    sigrid.position.z += Math.cos(sigrid.heading) * this.speed * dt;
    for (const [x, z, r] of world.solids) { const dx = sigrid.position.x - x, dz = sigrid.position.z - z, d = Math.hypot(dx, dz), min = r + 0.3; if (d < min && d > 1e-4) { sigrid.position.x = x + (dx / d) * min; sigrid.position.z = z + (dz / d) * min; } }
    const bank = world.heightAt(sigrid.position.x, sigrid.position.z);
    if (bank < -1.25 || Math.hypot(sigrid.position.x, sigrid.position.z) > 42) { sigrid.position.x -= Math.sin(sigrid.heading) * this.speed * dt; sigrid.position.z -= Math.cos(sigrid.heading) * this.speed * dt; this.speed *= 0.8; }
    if (this.busy === 0) {
      const gait = this.speed < 0.12 ? (sneaking ? "Crouch" : "Stand") : sneaking ? "Sneak" : this.speed > 2.35 ? "Run" : "Walk";
      if (animator.current.name !== gait) {
        const before = animator.current, share = GAITS[before.name] && GAITS[gait] ? (before.time / animator.clips[before.name].duration) % 1 : 0;
        animator.play(gait, gait === "Stand" ? 0.30 : 0.22, { time: (before.name === "Leap" && gait === "Run" ? sigrid.asset.leap.resume : share) * animator.clips[gait].duration });
      }
      if (GAITS[gait]) animator.current.rate = clamp(this.speed / animator.clips[gait].speed, 0.55, 1.35);
    }
    if (this.hit > 0 && (this.hit -= dt) <= 0) {
      this.shake = 1;
      const tip = this.blade(new THREE.Vector3()), ground = world.heightAt(tip.x, tip.z);
      for (let i = 0; i < 46; i++) { const a = Math.random() * 6.28, f = Math.random(); world.puff.emit(new THREE.Vector3(tip.x, ground + 0.06, tip.z), new THREE.Vector3(Math.cos(a) * f * 1.7, 0.8 + 2.1 * Math.random(), Math.sin(a) * f * 1.7), 0.5 + Math.random() * 0.5, 0.014 + Math.random() * 0.026, [1, 1, 0.85]); }
    }
    this.shake *= Math.exp(-dt * 7);
  }

  blade(out) {
    const { asset, sigrid } = this.saga, hand = sigrid.body.bone("hand_r");
    return out.set(...asset.axe.blade).applyMatrix4(hand.rest.world.clone().invert()).applyMatrix4(hand.matrixWorld);
  }

  follow(dt) {
    const { sigrid, world, view } = this.saga, camera = view.camera;
    const target = new THREE.Vector3(sigrid.position.x, sigrid.lift + 1.32, sigrid.position.z);
    this.target = this.fresh ? target.clone() : this.target.lerp(target, 1 - Math.exp(-dt * 12));
    const yaw = this.yaw + (this.front ? Math.PI : 0), side = this.front ? 0 : -0.36;
    const back = new THREE.Vector3(-Math.sin(yaw) * Math.cos(this.pitch), Math.sin(this.pitch), -Math.cos(yaw) * Math.cos(this.pitch)), right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
    const goal = this.target.clone().addScaledVector(back, this.distance).addScaledVector(right, side);
    goal.y = Math.max(goal.y, world.heightAt(goal.x, goal.z) + 0.25);
    this.camera = this.fresh ? goal : this.camera.lerp(goal, 1 - Math.exp(-dt * 18));
    this.fresh = false;
    camera.position.copy(this.camera).add({ x: 0, y: 0.022 * this.shake * Math.sin(world.shared.time.value * 70), z: 0 });
    camera.lookAt(this.target.clone().addScaledVector(right, side * 0.85));
    const fov = 38 + 5 * clamp((this.speed - 1.4) / 2.5, 0, 1);
    camera.fov += (fov - camera.fov) * (1 - Math.exp(-dt * 4)); camera.updateProjectionMatrix();
    sigrid.gazeAt = this.front ? camera.position.clone() : camera.position.clone().addScaledVector(camera.getWorldDirection(new THREE.Vector3()), 14);
  }
}
