import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createDynamics } from "../dynamics.js";

const asset = await readFile(new URL("../../output/sigrid/sigrid.glb", import.meta.url));
const loader = new GLTFLoader().register((parser) => ({
  name: "GeometryOnly",
  beforeRoot() {
    parser.json.materials = parser.json.materials.map(() => ({}));
  },
}));

async function character() {
  const { scene: model, animations } = await loader.parseAsync(asset.buffer.slice(asset.byteOffset, asset.byteOffset + asset.byteLength), "");
  const body = model.getObjectByName("Body");
  const garments = Object.fromEntries(["Belt", "Skirt", "Mantle", "Panties", "Breastband"].map((name) => [name, [model.getObjectByName(name)]]));
  const regions = { breast: true, glute: true, thigh: true, hip: true, belly: true, arm: true, calf: true, braid: true };
  const settings = { strength: 1, softness: 1, bounce: 1, gravity: 1, flesh: 1, fleshFrequency: 4.5, fleshCoupling: 0.9, regions };
  const mixer = new THREE.AnimationMixer(model);
  const dynamics = createDynamics({ model, scene: new THREE.Scene(), settings, body, garments });
  function step(dt) {
    mixer.update(dt);
    model.updateMatrixWorld(true);
    dynamics.update(dt, 0);
  }
  function play(name) {
    mixer.clipAction(THREE.AnimationClip.findByName(animations, name)).play();
  }
  step(0);
  return { ...dynamics, settings, model, garments, mixer, step, play, animations, body };
}

function peak(values) {
  return values.reduce((m, value) => Math.max(m, Math.abs(value)), 0);
}

test("the complete exported motion library plays through on the fitted rig", async () => {
  const { animations, model, body, springs, mixer, step, play, flesh } = await character();
  const expected = ["Idle", "Sway", "Walk", "Run", "Crouch", "Sneak", "Jump", "Punch", "Squat", "Split", "Kick"];
  assert.deepEqual(new Set(animations.map(clip => clip.name)), new Set(expected));
  const travel = JSON.parse(model.getObjectByName("Armature").userData.travel);
  assert.ok(travel.Run > travel.Walk && travel.Walk > travel.Sneak && travel.Sneak > 0);
  for (const name of ["Top", "Bottom"]) flesh.cover([model.getObjectByName(name)], true);
  for (const clip of animations) {
    mixer.stopAllAction();
    play(clip.name);
    step(0);
    for (const spring of springs) spring.reset();
    flesh.reset();
    let response = 0;
    for (let frame = 0; frame < Math.round(clip.duration * 60); frame++) {
      step(1 / 60);
      body.skeleton.update();
      assert.ok(body.skeleton.boneMatrices.every(Number.isFinite), clip.name);
      assert.ok(body.morphTargetInfluences.every(Number.isFinite), clip.name);
      assert.ok(peak(flesh.morph.array) < 0.2, clip.name);
      for (const spring of springs) {
        if (spring.region === "thigh") response = Math.max(response, spring.display.length());
      }
    }
    if (["Jump", "Run"].includes(clip.name)) assert.ok(response > 0.005, clip.name);
  }
});

function poke(flesh) {
  const index = flesh.softness.indexOf(peak(flesh.softness));
  const point = new THREE.Vector3().fromArray(flesh.skinned, index * 3);
  flesh.poke(point, new THREE.Vector3(0, 0, -1), 1.6);
}

test("skin and clothing collisions and pointer impulses travel with the character", async () => {
  const { model, mixer, flesh, contacts, play, step } = await character();
  play("Squat");
  mixer.setTime(1);
  function sample(x) {
    model.position.x = x;
    step(0);
    flesh.reset();
    poke(flesh);
    return [peak(flesh.velocity), peak(flesh.contact), ...contacts.map((c) => peak(c.contact))];
  }
  const rest = sample(0);
  assert.ok(rest[0] > 1 && Math.max(...rest.slice(2)) > 0.001);
  sample(5).forEach((value, i) => assert.ok(Math.abs(value - rest[i]) < 0.00001));
});

test("a local impulse follows the same clock through slow motion and different refresh rates", async () => {
  const { flesh, step } = await character();
  const response = (fps) => {
    flesh.reset();
    poke(flesh);
    for (let i = 0; i < fps / 12; i++) step(1 / fps);
    return peak(flesh.offset);
  };
  const reference = response(60);
  assert.ok(reference > 0.01);
  for (const fps of [120, 144, 240, 600]) assert.ok(Math.abs(response(fps) - reference) < 0.003);
});

test("clothing and regional switches suppress ripples without losing the underlying response", async () => {
  const { flesh, garments, settings, step } = await character();
  const band = garments.Breastband;
  flesh.cover(band, true);
  const n = flesh.regions.findIndex((region, i) => region === "breast" && flesh.covered[i] === 255 && flesh.softness[i] > 0.5);
  assert.ok(n >= 0);
  const point = new THREE.Vector3().fromArray(flesh.skinned, 3 * n);
  const ripple = () => new THREE.Vector3().fromArray(flesh.shown, 3 * n).sub(new THREE.Vector3().fromArray(flesh.contact, 3 * n)).length();
  flesh.poke(point, new THREE.Vector3(1, 0, 0), 1.6);
  step(1 / 60);
  assert.equal(ripple(), 0);
  flesh.cover(band, false);
  settings.regions.breast = false;
  step(1 / 60);
  assert.equal(ripple(), 0);
  settings.regions.breast = true;
  step(1 / 60);
  assert.ok(ripple() > 0.001);
  for (let frame = 0; frame < 60; frame++) step(1 / 60);
  assert.ok(ripple() < 0.0005);
});

test("strong impacts stay finite at both damping extremes and preserve volume", async () => {
  const { play, step, settings, springs, flesh } = await character();
  play("Run");
  Object.assign(settings, { strength: 2, softness: 0.4, fleshFrequency: 9, fleshCoupling: 1.5 });
  for (const bounce of [0.2, 2]) {
    settings.bounce = bounce;
    for (const spring of springs) spring.kick(new THREE.Vector3(0, 0.5, 2.4));
    poke(flesh);
    for (let frame = 0; frame < 60; frame++) {
      step(1 / 60);
      assert.ok(peak(flesh.offset) < 0.1);
      assert.ok(peak(flesh.morph.array) < 0.2);
      for (const spring of springs) {
        assert.ok(spring.offset.length() < 0.15);
        const { x, y, z } = spring.bone.scale;
        assert.ok(Math.abs(x * y * z - 1) < 0.0001);
      }
    }
  }
});
