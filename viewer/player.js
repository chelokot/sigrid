import * as THREE from "three";

const KEYS = {
  forward: ["KeyW", "ArrowUp"], back: ["KeyS", "ArrowDown"], left: ["KeyA", "ArrowLeft"], right: ["KeyD", "ArrowRight"],
  run: ["ShiftLeft", "ShiftRight"], crouch: ["ControlLeft", "ControlRight", "KeyC"], jump: ["Space"], punch: ["KeyF"], view: ["KeyV", "F5"], release: ["Escape"],
};
const LOOK = { sensitivity: 0.0022, pitch: [-0.3, 1.25], distance: [1.4, 7], stand: 1.15, crouch: 0.9, fov: 50, ground: 0.25 };
const MOTION = { accel: 10, turn: 11, radius: 0.3, fade: 0.22, jumpSkip: 0.22, jumpFade: 0.12, jumpExit: 0.4, punchWeight: 20, punchFade: 0.06, punchRelease: 0.42, punchOut: 0.25 };
const SHADOW = 7;
const LOCOMOTION = ["Idle", "Walk", "Run", "Crouch", "Sneak"];
const UP = new THREE.Vector3(0, 1, 0);

function oppositeLead(clip) {
  const mirrored = clip.clone();
  for (const track of mirrored.tracks) {
    if (!/^(pelvis|spine_\d+|neck_01|head|(?:thigh|calf|foot|ball|clavicle|upperarm|lowerarm|hand|(?:thumb|index|middle|ring|pinky)_\d+)_[lr])\./.test(track.name)) continue;
    track.name = track.name.replace(/_([lr])\./, (_, side) => side === "l" ? "_r." : "_l.");
    const values = track.values;
    if (track.name.endsWith(".quaternion")) {
      for (let i = 0; i < values.length; i += 4) {
        values[i + 1] *= -1;
        values[i + 2] *= -1;
      }
    } else if (track.name.endsWith(".position")) {
      for (let i = 0; i < values.length; i += 3) values[i] *= -1;
    }
  }
  return mirrored;
}

export class Player {
  constructor({ model, mixer, clips, travel, world, camera, controls, sun, canvas }) {
    Object.assign(this, { model, mixer, travel, world, camera, controls, sun, canvas });
    this.actions = Object.fromEntries(LOCOMOTION.map((name) => [name, mixer.clipAction(clips[name])]));
    this.timing = JSON.parse(model.getObjectByName("Armature").userData.leap);
    this.takeoffs = [clips.Jump.clone(), clips.Leap.clone(), oppositeLead(clips.Leap)].map(clip => {
      const action = mixer.clipAction(clip).setLoop(THREE.LoopOnce, 1);
      action.clampWhenFinished = true;
      return action;
    });
    const upper = new Set();
    model.getObjectByName("spine_01").traverse((o) => upper.add(o.name));
    this.strike = mixer.clipAction(new THREE.AnimationClip("PunchUpper", clips.Punch.duration, clips.Punch.tracks.filter((t) => upper.has(t.name.split(".")[0])))).setLoop(THREE.LoopOnce, 1);
    this.keys = new Set();
    this.velocity = new THREE.Vector3();
    this.yaw = 0;
    this.pitch = 0.17;
    this.distance = 3;
    this.facingCamera = false;
    this.eye = LOOK.stand;
    this.current = null;
    this.jumping = false;
    this.striking = false;
    this.locked = false;
    this.onKey = (e) => this.key(e);
    this.onMouse = (e) => this.look(e);
    this.onWheel = (e) => { e.preventDefault(); this.distance = THREE.MathUtils.clamp(this.distance * Math.exp(e.deltaY * 0.001), ...LOOK.distance); };
    this.onLock = () => { this.locked = document.pointerLockElement === canvas; if (!this.locked) this.keys.clear(); };
  }

  enter() {
    this.mixer.stopAllAction();
    this.current = null;
    this.jumping = this.striking = false;
    this.yaw = this.model.rotation.y;
    this.velocity.set(0, 0, 0);
    this.lens = { fov: this.camera.fov, frustum: { ...this.sun.shadow.camera }, offset: this.sun.position.clone() };
    this.camera.fov = LOOK.fov;
    this.camera.updateProjectionMatrix();
    Object.assign(this.sun.shadow.camera, { left: -SHADOW, right: SHADOW, top: SHADOW, bottom: -SHADOW, far: 30 });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.controls.enabled = false;
    addEventListener("keydown", this.onKey);
    addEventListener("keyup", this.onKey);
    document.addEventListener("mousemove", this.onMouse);
    document.addEventListener("pointerlockchange", this.onLock);
    this.canvas.addEventListener("wheel", this.onWheel, { passive: false });
    this.setState("Idle");
  }

  exit() {
    removeEventListener("keydown", this.onKey);
    removeEventListener("keyup", this.onKey);
    document.removeEventListener("mousemove", this.onMouse);
    document.removeEventListener("pointerlockchange", this.onLock);
    this.canvas.removeEventListener("wheel", this.onWheel);
    this.mixer.stopAllAction();
    this.keys.clear();
    this.model.position.set(0, 0, 0);
    this.model.rotation.set(0, 0, 0);
    this.camera.fov = this.lens.fov;
    this.camera.updateProjectionMatrix();
    const { left, right, top, bottom, far } = this.lens.frustum;
    Object.assign(this.sun.shadow.camera, { left, right, top, bottom, far });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.sun.position.copy(this.lens.offset);
    this.sun.target.position.set(0, 0, 0);
    this.controls.enabled = true;
  }

  held(action) {
    return KEYS[action].some((code) => this.keys.has(code));
  }

  key(e) {
    if (!this.locked) return;
    e.preventDefault();
    if (e.type === "keyup") return this.keys.delete(e.code);
    this.keys.add(e.code);
    if (e.repeat) return;
    const pressed = (action) => KEYS[action].includes(e.code);
    if (pressed("jump")) this.jump();
    if (pressed("punch")) this.punch();
    if (pressed("view")) this.facingCamera = !this.facingCamera;
    if (pressed("release")) document.exitPointerLock();
  }

  look(e) {
    if (!this.locked) return;
    this.yaw -= e.movementX * LOOK.sensitivity;
    this.pitch = THREE.MathUtils.clamp(this.pitch + e.movementY * LOOK.sensitivity, ...LOOK.pitch);
  }

  setState(name, fade = MOTION.fade, phase) {
    const next = this.actions[name];
    if (next === this.current) return;
    next.reset().play();
    if (this.travel[name] > 0) next.time = (phase ?? this.stridePhase()) * next.getClip().duration;
    if (this.current) next.crossFadeFrom(this.current, fade, false);
    this.current = next;
  }

  stridePhase() {
    if (!this.current || !this.travel[this.current.getClip().name]) return 0;
    return this.current.time / this.current.getClip().duration % 1;
  }

  jump() {
    if (this.jumping || this.held("crouch")) return;
    const moving = this.held("forward") !== this.held("back") || this.held("left") !== this.held("right") || this.velocity.length() > this.travel.Walk * 0.5;
    const phase = this.stridePhase();
    const left = phase < 0.25 || phase >= 0.75;
    this.leap = this.takeoffs[moving ? (left ? 2 : 1) : 0];
    this.landingPhase = left ? 0.5 : 0;
    this.runningJump = moving;
    this.jumping = true;
    this.leap.reset().play();
    const offset = phase - (left ? Math.round(phase) : 0.5);
    const match = this.current === this.actions.Run ? THREE.MathUtils.clamp(offset * this.current.getClip().duration, -0.05, 0.06) : 0;
    this.leap.time = moving ? 0.2 + match : MOTION.jumpSkip;
    this.leap.crossFadeFrom(this.current, MOTION.jumpFade, false);
    this.current = this.leap;
  }

  punch() {
    if (this.striking) return;
    this.striking = true;
    this.strike.reset().setEffectiveWeight(MOTION.punchWeight).fadeIn(MOTION.punchFade).play();
  }

  update(dt) {
    const heading = new THREE.Vector3(Math.sin(this.yaw), 0, Math.cos(this.yaw));
    const side = new THREE.Vector3(-heading.z, 0, heading.x);
    const input = heading.clone().multiplyScalar(this.held("forward") - this.held("back")).addScaledVector(side, this.held("right") - this.held("left"));
    const moving = input.lengthSq() > 0;
    const crouching = this.held("crouch");
    const gait = crouching ? (moving ? "Sneak" : "Crouch") : moving ? (this.held("run") ? "Run" : "Walk") : "Idle";
    let lift = 0;
    if (this.jumping) {
      const { launch, land, exit } = this.timing;
      const t = this.leap.time;
      if (this.runningJump && t > launch && t < land) lift = 2.4 * (t - launch) * (land - t);
      if (t >= (this.runningJump ? exit : this.leap.getClip().duration - MOTION.jumpExit)) {
        this.jumping = false;
        const phase = this.runningJump ? this.landingPhase + (t - land) / this.actions.Run.getClip().duration : 0;
        this.setState(gait, this.runningJump ? 0.16 : MOTION.fade * 1.5, phase);
      }
    }
    if (!this.jumping) this.setState(gait);
    const steering = !this.jumping || (this.runningJump && this.leap.time < this.timing.launch && moving);
    if (steering) {
      this.velocity.lerp(input.normalize().multiplyScalar(this.travel[gait]), 1 - Math.exp(-MOTION.accel * dt));
    }
    if (this.striking && this.strike.time >= MOTION.punchRelease) {
      this.striking = false;
      this.strike.fadeOut(MOTION.punchOut);
    }
    const position = this.model.position.addScaledVector(this.velocity, dt);
    this.collide(position);
    position.y = this.world.height(position.x, position.z);
    if (!lift) this.world.wade(position);
    if (moving && steering) {
      const turn = Math.atan2(input.x, input.z) - this.model.rotation.y;
      this.model.rotation.y += Math.atan2(Math.sin(turn), Math.cos(turn)) * (1 - Math.exp(-MOTION.turn * dt));
    }
    this.eye += ((crouching ? LOOK.crouch : LOOK.stand) + lift - this.eye) * (1 - Math.exp(-9 * dt));
    this.follow(heading);
  }

  collide(position) {
    for (const c of this.world.colliders) {
      if (c.r) {
        const dx = position.x - c.x, dz = position.z - c.z, distance = Math.hypot(dx, dz), reach = c.r + MOTION.radius;
        if (distance < reach && distance > 1e-6) position.set(c.x + (dx / distance) * reach, position.y, c.z + (dz / distance) * reach);
        continue;
      }
      const cos = Math.cos(c.angle), sin = Math.sin(c.angle), dx = position.x - c.x, dz = position.z - c.z;
      const lx = dx * cos - dz * sin, lz = dx * sin + dz * cos;
      const cx = THREE.MathUtils.clamp(lx, -c.hx, c.hx), cz = THREE.MathUtils.clamp(lz, -c.hz, c.hz);
      let ox = lx - cx, oz = lz - cz, distance = Math.hypot(ox, oz);
      if (distance >= MOTION.radius) continue;
      if (distance < 1e-6) {
        const escapeX = c.hx - Math.abs(lx), escapeZ = c.hz - Math.abs(lz);
        [ox, oz, distance] = escapeX < escapeZ ? [Math.sign(lx) * (escapeX + MOTION.radius), 0, 1] : [0, Math.sign(lz) * (escapeZ + MOTION.radius), 1];
      } else {
        [ox, oz] = [(ox / distance) * (MOTION.radius - distance), (oz / distance) * (MOTION.radius - distance)];
      }
      position.x += ox * cos + oz * sin;
      position.z += -ox * sin + oz * cos;
    }
    const reach = Math.hypot(position.x, position.z);
    if (reach > this.world.bounds) position.multiplyScalar(this.world.bounds / reach);
  }

  follow(heading) {
    const target = this.model.position.clone().addScaledVector(UP, this.eye);
    const away = heading.clone().multiplyScalar(this.facingCamera ? 1 : -1);
    const position = target.clone().addScaledVector(away, this.distance * Math.cos(this.pitch)).addScaledVector(UP, this.distance * Math.sin(this.pitch));
    position.y = Math.max(position.y, this.world.height(position.x, position.z) + LOOK.ground);
    this.camera.position.copy(position);
    this.camera.lookAt(target);
    this.controls.target.copy(target);
    this.sun.position.copy(this.model.position).add(this.lens.offset);
    this.sun.target.position.copy(this.model.position);
  }
}
