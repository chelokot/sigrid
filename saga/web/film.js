import * as THREE from "three";
import { Player } from "./player.js";
import { BENCH } from "./world.js";

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const ease = (t) => { t = THREE.MathUtils.clamp(t, 0, 1); return t * t * (3 - 2 * t); };
const mix = THREE.MathUtils.lerp;

export function script(saga) {
  const { sigrid, world, view, wind } = saga, { camera } = view, { animator } = sigrid;
  const shoot = (from, to, fov, focus = null, aperture = 0, reach = 3) => { camera.position.copy(from); camera.lookAt(to); camera.fov = fov; camera.updateProjectionMatrix(); view.focusPoint = focus; view.aperture = aperture; view.reach = reach; };
  const settle = (seconds) => { for (let i = 0; i < seconds * 120; i++) saga.tick(1 / 120); };
  const advance = (speed, dt) => { sigrid.position.x += Math.sin(sigrid.heading) * speed * dt; sigrid.position.z += Math.cos(sigrid.heading) * speed * dt; };
  const around = (angle, distance, height) => { const a = sigrid.heading + angle; return V(sigrid.position.x + Math.sin(a) * distance, sigrid.lift + height, sigrid.position.z + Math.cos(a) * distance); };
  const body = (height) => V(sigrid.position.x, sigrid.lift + height, sigrid.position.z);
  const breeze = (x, z, gust) => { wind.base.set(x, 0, z); wind.gust = gust; };
  const { actor } = sigrid, feel = (...mix) => actor.feel(...mix), begin = (...mix) => { actor.release(); feel(...mix); actor.settle(); };
  const act = (t, ...beats) => { const now = beats.filter(([from]) => t >= from).at(-1); feel(...now.slice(1)); };
  const player = new Player(saga), { clips } = animator;
  const gait = (name, speed, seconds, time = 0) => { animator.play(name, 0, { rate: speed / clips[name].speed, time }); for (let i = 0; i < seconds * 80; i++) { advance(speed, 1 / 80); saga.tick(1 / 80); } };
  const WALK = 1.28, RUN = clips.Run.speed;
  let drift = null;
  return [
    { name: "eyes", length: 5.6,
      start() { world.clearTracks(); breeze(1.1, -0.5, 0.6); sigrid.outfit(); sigrid.teleport(1.5, -3, 0.62); animator.play("Stand", 0); begin("calm", ["wistful", 0.5]); sigrid.headShare = 0.5; settle(1.2); drift = sigrid.point("head"); },
      update(t) { drift.lerp(sigrid.point("head"), 0.1); const k = ease(t / 5.6), p = around(-0.40 + 0.12 * k, mix(1.56, 1.20, k), 0).setY(drift.y + 0.02); sigrid.gazeAt = t < 1.8 ? around(0.55, 40, 5) : p; sigrid.hold = 1 - ease((t - 0.8) / 0.45); if (t >= 1.8 && !actor.playing) actor.perform("soft"); act(t, [0, "calm", ["wistful", 0.5]], [0.8, ["wonder", 0.45]], [1.8, "calm"]); shoot(p, drift.clone().add(V(0, -0.018, 0)), 12, drift.clone().add(around(-0.40, 0.06, 0).sub(body(0))), 0.0060, 1.2); } },
    { name: "craft", length: 3.2,
      start() { sigrid.hold = 0; begin("calm", ["warm", 0.5]); },
      update(t) { const k = ease(t / 3.2), look = body(mix(1.08, 1.555, k)).add(around(mix(0.5, 0.2, k), 0.10, 0).sub(body(0))); shoot(around(0.75 - 0.75 * k, 1.35, mix(1.10, 1.54, k)), look, 21, look, 0.0034, 1.6); sigrid.gazeAt = around(0.35, 5, 1.55); } },
    { name: "boots", length: 2.6, lift: 1.12,
      start() { breeze(0.9, 0.7, 0.5); sigrid.teleport(-1.5, -4.2, 0.62); begin("resolve"); gait("Walk", WALK, 1.0); drift = around(0.13, 4.6, 0.20); },
      update(t, dt) { advance(WALK, dt); sigrid.gazeAt = around(0, 8, 1.6); shoot(drift, body(0.34), 24, body(0.25), 0.008, 2.4); } },
    { name: "walk", length: 5.2, lift: 1.14,
      start() { breeze(1.2, 0.9, 0.6); sigrid.teleport(2.6, -10.4, -0.42); begin(["resolve", 0.8]); gait("Walk", WALK, 1.15); },
      update(t, dt) { advance(WALK, dt); const k = ease(t / 5.2), eye = around(0.34 - 0.46 * k, mix(6.2, 3.3, k), mix(0.70, 1.28, k)); sigrid.gazeAt = t > 2.4 ? eye : around(0.1, 9, 1.6); act(t, [0, ["resolve", 0.8]], [1.6, "calm"], [2.8, "warm"]); shoot(eye, body(mix(0.90, 1.18, k)), 21, body(1.2), 0.016, 3.5); } },
    { name: "run", length: 4.2, lift: 1.10,
      start() { breeze(-0.6, 0.5, 0.4); sigrid.teleport(-11.6, -3.5, 1.5); begin("run"); gait("Run", RUN, 1.1); },
      pace: (t) => mix(1, 0.32, ease((t - 1.25) / 0.3)),
      update(t, dt) { advance(RUN, dt); sigrid.gazeAt = around(0, 12, 1.45); const k = t / 4.2; shoot(around(-0.30 - 0.95 * k, mix(5.4, 4.3, k), mix(0.60, 1.0, k)), body(0.90), 25, body(1), 0.010, 3.2); } },
    { name: "leap", length: 3.8, lift: 1.04,
      start() { breeze(0.5, 0.6, 0.4); sigrid.teleport(12.74, 12.69, 3.742); begin("run"); gait("Run", RUN, 0.78, sigrid.asset.leap.phase * clips.Run.duration + 0.1 - 0.78); animator.play("Leap", 0.2, { loop: false, time: 0.1 }); drift = around(0.36, 8.2, 0.42); },
      pace: (t) => (t < 0.22 ? 1 : t < 2.7 ? 0.27 : mix(0.27, 1, ease((t - 2.7) / 0.4))),
      update(t, dt) { advance(RUN, dt); if (animator.current.name === "Leap" && animator.current.time > clips.Leap.duration - 0.03) animator.play("Run", 0.22, { time: sigrid.asset.leap.resume * clips.Run.duration }); sigrid.gazeAt = around(0, 12, 1.2); act(t, [0, "effort"], [1.3, ["wonder", 0.9]], [2.5, "joy"]); shoot(drift, body(1.05), 27, body(1.1), 0.010, 3.4); } },
    { name: "axe", length: 4.6,
      start() { breeze(-0.7, 0.5, 0.6); sigrid.teleport(-1.2, -2.6, 1.15); begin("resolve"); animator.play("Ready", 0); settle(0.7); player.keys.clear(); this.struck = 0; drift = body(1.0); animator.play("Combo", 0.24, { loop: false, time: 0.30 }); },
      pace: (t) => (t < 0.98 ? 1 : t < 2.35 ? 0.34 : mix(0.34, 1, ease((t - 2.35) / 0.3))),
      update(t) { const { time } = animator.current, k = t / 4.6; if (!this.struck && time > 1.56) { this.struck = 1; Object.assign(player, { hit: 1e-6, busy: 9, speed: 0 }); player.update(1e-5); }
        if (this.struck === 1 && time > 2.85) { this.struck = 2; animator.play("Stand", 0.45); }
        drift.lerp(body(1.0), 0.06); const a = sigrid.heading + 0.62 - 0.95 * ease(k), eye = drift.clone().add(V(Math.sin(a) * mix(5.2, 4.0, ease(k)), mix(-0.35, 0.2, ease(k)), Math.cos(a) * mix(5.2, 4.0, ease(k)))); sigrid.gazeAt = t > 2.6 ? eye : null; act(t, [0, "effort"], [0.8, "fury"], [2.3, "effort"], [3.3, "resolve"], [4.2, ["resolve", 0.4], ["warm", 0.5]]); shoot(eye, drift.clone().add(V(0, -0.12, 0)), 25, drift, 0.007, 3.4); } },
    { name: "orbit", length: 5.0, lift: 0.88,
      start() { breeze(0.8, -0.3, 0.6); sigrid.teleport(1.6, -1.0, 2.35); animator.play("Stand", 0); begin("calm"); settle(1.0); },
      update(t) { const k = ease(t / 5) * 0.55 + (t / 5) * 0.45, a = -0.15 + k * 5.0; sigrid.gazeAt = t < 1.1 ? around(a, 3, 1.5) : t < 3.6 ? around(1.0, 30, 4) : around(-0.5, 30, 2); act(t, [0, "warm"], [1.1, "wonder"], [3.4, "calm"]); shoot(around(a, 4.7, mix(0.65, 1.15, k)), body(0.90), 24, body(1.1), 0.006, 2.8); } },
    { name: "play", length: 7.0,
      start() { breeze(0.7, 0.4, 0.5); sigrid.teleport(-0.6, 6.0, 2.9); animator.play("Stand", 0); begin("calm"); sigrid.headShare = 0.5; Object.assign(player, { yaw: 2.9, pitch: 0.16, fresh: true, speed: 0, busy: 0 }); player.keys.clear(); settle(0.5); },
      update(t, dt) { const k = player.keys; k.clear(); if (t > 0.3 && t < 5.1) { k.add("KeyW"); if (t > 1.0) k.add("ShiftLeft"); if (t > 1.9 && t < 2.6) k.add("KeyD"); if (t > 4.0 && t < 4.7) k.add("KeyA"); } player.yaw += dt * (t > 1.7 && t < 2.9 ? -0.55 : t > 3.8 && t < 5.2 ? 0.75 : 0); if (t > 3.0 && !this.up) { this.up = true; player.jump(); } if (t > 5.75 && !this.hit) { this.hit = true; player.strike(); }
        player.update(dt); player.follow(dt); view.aperture = 0; view.reach = 5; } },
    { name: "fire", length: 5.4, light: "night", lift: 1.50,
      start() { breeze(0.4, 0.2, 0.4); sigrid.outfit(); sigrid.teleport(BENCH.x, BENCH.z + 0.06, 3.10); animator.play("Rest", 0); sigrid.headShare = 0.62; begin("wistful"); sigrid.gazeAt = V(-3.4, 0.45, 1.2); settle(1.6); drift = sigrid.point("head"); },
      update(t) { drift.lerp(sigrid.point("head"), 0.06); const k = ease(t / 5.4), eye = drift.clone().add(V(mix(1.05, 0.44, k), mix(0.05, 0.06, k), mix(-3.0, -1.02, k))); sigrid.gazeAt = t < 2.0 ? V(-3.4, 0.5, 1.2) : eye; if (t >= 0.9 && !actor.playing) actor.perform("thaw"); act(t, [0, "wistful"], [1.9, "calm"]); shoot(eye, drift.clone().add(V(0, mix(-0.24, -0.02, k), 0)), mix(25, 19, k), drift.clone(), 0.006, 1.8); } },
    { name: "aurora", length: 7.6, light: "night", lift: 1.60,
      start() { breeze(2.0, 0.6, 0.9); sigrid.outfit(); sigrid.teleport(0.2, -4.4, 2.75); begin("joy"); sigrid.gazeAt = null; animator.play("Cheer", 0, { loop: false, rate: 0 }); settle(1.0); animator.current.rate = 0.50; },
      update(t) { const k = ease(t / 7.6); sigrid.gazeAt = around(0, 20, 9); shoot(around(Math.PI + 0.55 - 0.5 * k, mix(3.6, 7.4, k), mix(0.95, 0.62, k)), body(mix(1.30, 2.30, k)), mix(40, 46, k), body(1.2), 0.002, 4); view.fade = 1 - ease((t - 6.5) / 1.0); } },
  ];
}

export class Film {
  constructor(saga) {
    this.saga = saga; this.shots = script(saga); this.fps = 30; this.frames = this.shots.flatMap((shot, s) => Array.from({ length: Math.round(shot.length * 30) }, (_, f) => [s, f]));
    this.active = -1; this.events = [];
  }

  cue(s) { if (this.active === s) return; const shot = this.shots[s]; this.active = s; this.saga.view.fade = 1; this.saga.view.lift = shot.lift ?? 1; for (const key of ["up", "hit", "struck"]) shot[key] = 0; const light = shot.light ?? "gold"; if (this.saga.world.name !== light) this.saga.world.mood(light); shot.start(); shot.update(0, 1e-5); this.saga.view.sample(false); this.saga.view.gain = null; this.clock = 0; }

  frame(s, f, samples) {
    this.cue(s);
    const { saga } = this, { view } = saga, shot = this.shots[s], dt = 1 / this.fps, steps = samples ? 8 : 3, open = 4;
    view.begin();
    for (let i = 0; i < steps; i++) {
      const t = (f + (i + 1) / steps) * dt, pace = shot.pace ? shot.pace(t) : 1, h = (dt / steps) * pace;
      saga.tick(h);
      for (const foot of saga.sigrid.feet) if (foot.landed) this.events.push([shot.name, "step", t]);
      const { camera } = view, from = camera.position.clone(), facing = camera.quaternion.clone();
      shot.update(t, h);
      const to = camera.position.clone(), turned = camera.quaternion.clone(), share = samples / open;
      if (i >= steps - open) for (let k = 0; k < share; k++) { camera.position.lerpVectors(from, to, (k + 1) / share); camera.quaternion.slerpQuaternions(facing, turned, (k + 1) / share); view.sample(true); view.gather(); }
    }
    if (samples) view.show(null, f === 0 ? 1 : 0.12);
  }
}
