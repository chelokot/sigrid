import * as THREE from "three";

const { clamp, radToDeg } = THREE.MathUtils;
const LOOK = Math.PI / 4.8, SPEECH = 0.75, TURN = { nod: 24, sway: 38, lean: 22 }, LEARN = 20, RECENT = 600, CALMEST = 0.25;
const PAIRED = { squint: ["eyeSquint", 0.9], wide: ["eyeWide", 1], upperUp: ["mouthUpperUp", 0.6], lowerDown: ["mouthLowerDown", 1], press: ["mouthPress", 0.6], stretch: ["mouthStretch", 0.8], frown: ["mouthFrown", 1] };
const SINGLE = { browInner: ["browInnerUp", 0.75], jaw: ["jawOpen", 1.25], close: ["mouthClose", 1], pucker: ["mouthPucker", 1], funnel: ["mouthFunnel", 1], roll: ["mouthRollLower", 0.35], rollUp: ["mouthRollUpper", 0.35], chin: ["mouthShrugLower", 1] };
const SIDED = { smile: ["mouthSmile", 0.92], browOuter: ["browOuterUp", 0.8], browDown: ["browDown", 1.5] };
const LIDS = { slack: 0.10, least: 0.42, full: 0.86 };
const PACE = { lid: [9, 4], eye: [5, 8], head: [2.2, 0.3], face: [5.5, 8] };

const middle = (list) => list.sort((a, b) => a - b)[list.length >> 1];

class Steady {
  constructor([calm, haste]) { this.calm = calm; this.haste = haste; this.at = null; this.speed = 0; }

  next(x, dt) {
    if (this.at === null) return (this.at = x);
    const share = (cutoff) => 1 - Math.exp(-2 * Math.PI * cutoff * dt);
    this.speed += ((x - this.at) / dt - this.speed) * share(1.2);
    return (this.at += (x - this.at) * share(this.calm + this.haste * Math.abs(this.speed)));
  }
}

export class Puppet {
  constructor(shapes, habits) {
    this.habits = habits;
    this.blank = Object.fromEntries([...shapes, "wide", "nod", "sway", "lean", "gazeX", "gazeY", "lidL", "lidR", "aside", "ahead"].map((key) => [key, 0]));
    this.relearn(); this.lose();
  }

  relearn() { this.seen = []; this.age = 0; this.calm = null; this.shut = LIDS.least; }

  lose() { this.filters = {}; this.goal = { ...this.blank }; this.face = { ...this.blank }; }

  learn(weights, pose, dt) {
    this.age += dt;
    if (this.calm && this.age > LEARN) return;
    this.seen.push({ ...weights, ...pose });
    if (this.seen.length > RECENT) this.seen.shift();
    const smile = (f) => f.mouthSmileLeft + f.mouthSmileRight;
    const quiet = [...this.seen].sort((a, b) => smile(a) - smile(b)).slice(0, Math.ceil(this.seen.length * CALMEST));
    this.calm = Object.fromEntries(Object.keys(quiet[0]).map((key) => [key, middle(quiet.map((f) => f[key]))]));
  }

  pose(m) {
    const [x, y, z] = [m[12], m[13], m[14]];
    return { sway: radToDeg(Math.atan2(m[8], m[10])), nod: radToDeg(Math.asin(clamp(-m[9], -1, 1))), lean: radToDeg(Math.atan2(m[1], m[5])), x, y, z };
  }

  follow({ weights, pose: matrix }, dt) {
    const pose = this.pose(matrix), { calm } = (this.learn(weights, pose, dt), this);
    const risen = (name) => clamp((weights[name] - calm[name]) / (1 - calm[name]), 0, 1), pair = (name) => (risen(name + "Left") + risen(name + "Right")) / 2, moved = (key) => pose[key] - calm[key];
    const face = { ...this.blank };
    for (const [key, [name, gain]] of Object.entries(PAIRED)) face[key] = pair(name) * gain;
    for (const [key, [name, gain]] of Object.entries(SINGLE)) face[key] = risen(name) * gain;
    for (const [key, [name, gain]] of Object.entries(SIDED)) { face[`${key}L`] = risen(`${name}Left`) * gain; face[`${key}R`] = risen(`${name}Right`) * gain; }
    face.jaw **= SPEECH;
    const both = (key) => face[key] ?? (face[`${key}L`] + face[`${key}R`]) / 2;
    for (const [key, shares] of Object.entries(this.habits)) face[key] = Math.max(face[key], Object.entries(shares).reduce((sum, [from, share]) => sum + share * both(from), 0));
    face.shift = risen("mouthRight") - risen("mouthLeft");
    const lids = ["Left", "Right"].map((side) => weights[`eyeBlink${side}`] - calm[`eyeBlink${side}`] - LIDS.slack);
    this.shut = Math.max(LIDS.least, this.shut * Math.exp(-dt / 60), Math.min(...lids) * LIDS.full);
    [face.lidL, face.lidR] = lids.map((lid) => clamp(lid / this.shut, 0, 1));
    const glance = (name) => weights[name] - calm[name];
    if (Math.max(face.lidL, face.lidR) < 0.35) {
      face.gazeX = (glance("eyeLookOutLeft") - glance("eyeLookInLeft") + glance("eyeLookInRight") - glance("eyeLookOutRight")) / 2 * LOOK;
      face.gazeY = (glance("eyeLookUpLeft") + glance("eyeLookUpRight") - glance("eyeLookDownLeft") - glance("eyeLookDownRight")) / 2 * LOOK;
    } else [face.gazeX, face.gazeY] = [this.goal.gazeX, this.goal.gazeY];
    for (const [key, most] of Object.entries(TURN)) face[key] = most * Math.tanh(moved(key) / most);
    face.aside = clamp(moved("x") / 12, -1, 1); face.ahead = clamp(moved("z") / 14, -1, 1);
    for (const key of Object.keys(face)) {
      const pace = key.startsWith("lid") ? PACE.lid : key.startsWith("gaze") ? PACE.eye : key in TURN || key === "aside" || key === "ahead" ? PACE.head : PACE.face;
      this.goal[key] = (this.filters[key] ??= new Steady(pace)).next(face[key], dt);
    }
  }

  update(dt) {
    for (const key of Object.keys(this.face)) this.face[key] += (this.goal[key] - this.face[key]) * (1 - Math.exp(-dt * (key.startsWith("lid") ? 90 : 60)));
    this.face.blink = Math.min(this.face.lidL, this.face.lidR);
  }
}
