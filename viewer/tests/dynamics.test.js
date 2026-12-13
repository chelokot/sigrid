import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createDynamics } from "../dynamics.js";
import { Player } from "../player.js";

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

test("running leaps take off from either foot, carry momentum and recover the landing stride", async () => {
  const { model, mixer, animations } = await character();
  const travel = JSON.parse(model.getObjectByName("Armature").userData.travel);
  const clips = Object.fromEntries(animations.map(clip => [clip.name, clip]));
  const world = { height: () => 0, colliders: [], bounds: 100, wade() {} };
  const camera = new THREE.PerspectiveCamera();
  const player = new Player({ model, mixer, clips, travel, world, camera, controls: { target: new THREE.Vector3() }, sun: new THREE.DirectionalLight() });
  player.lens = { offset: new THREE.Vector3() };
  player.keys.add("KeyW").add("ShiftLeft");
  const joint = name => model.getObjectByName(name).getWorldPosition(new THREE.Vector3());
  const dt = 1 / 120;
  for (const [phase, side] of [[0, "l"], [0.5, "r"]]) {
    mixer.stopAllAction();
    player.current = null;
    player.setState("Run", 0, phase);
    player.velocity.set(0, 0, travel.Run);
    const z = model.position.z;
    mixer.update(0);
    player.jump();
    const action = player.current;
    const sampled = [];
    for (let i = 1; i <= 120; i++) {
      player.update(dt);
      mixer.update(dt);
      if (i === 40) player.jump();
      if (i === 56) {
        assert.equal(player.current, action);
        const trailing = joint("calf_" + side);
        const leading = joint("calf_" + (side === "l" ? "r" : "l"));
        assert.ok(leading.z - trailing.z > 0.4 && leading.y > trailing.y);
      }
      sampled.push(joint("pelvis").y);
    }
    assert.ok(Math.max(...sampled) - sampled[23] > 0.32);
    assert.ok(Math.abs(model.position.z - z - travel.Run) < 0.001);
    assert.equal(player.current, player.actions.Run);
    const expected = (1.2 - player.timing.land + (0.5 - phase) * clips.Run.duration) % clips.Run.duration;
    assert.ok(Math.abs(player.current.time - expected) < 0.001);
  }
  player.velocity.set(0, 0, 0);
  player.setState("Idle");
  player.jump();
  for (let i = 0; i < 32; ++i) {
    player.update(dt);
    mixer.update(dt);
  }
  assert.equal(player.current.getClip().name, "Leap");
  assert.ok(player.velocity.z > 3);
});

test("all field outfit vertices follow actual rig joints", async () => {
  const { model } = await character();
  for (const name of ["Mantle", "Belt", "Boots", "Bracers", "Skirt", "ClassicMantle", "ClassicBelt", "ClassicSkirt"]) {
    const { geometry, skeleton } = model.getObjectByName(name);
    const { skinIndex, skinWeight } = geometry.attributes;
    for (let i = 0; i < skinIndex.count; i++) {
      let sum = 0;
      for (let j = 0; j < 4; j++) {
        const bone = skeleton.bones[skinIndex.getComponent(i, j)];
        if (bone.name !== "neutral_bone") sum += skinWeight.getComponent(i, j);
      }
      assert.ok(Math.abs(sum - 1) < 0.0001, name + " vertex " + i);
    }
  }
});

test("the complete exported motion library plays through on the fitted rig", async () => {
  const { animations, model, body, springs, mixer, step, play, flesh } = await character();
  const expected = ["Idle", "Sway", "Walk", "Run", "Crouch", "Sneak", "Jump", "Leap", "Punch", "Squat", "Split", "Kick"];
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
    if (["Jump", "Leap", "Run"].includes(clip.name)) assert.ok(response > 0.005, clip.name);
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

test("skirt edge stretch stays bounded after skinning and leg contact", async (t) => {
  const { animations, garments, mixer, play, step } = await character();
  const [skirt] = garments.Skirt;
  const { position, deform } = skirt.geometry.attributes;
  const corners = skirt.geometry.index.array, offset = new THREE.Vector3();
  const points = Array.from({ length: position.count }, (_, i) => new THREE.Vector3().fromBufferAttribute(position, i));
  const length = i => points[corners[i]].distanceTo(points[corners[i % 3 === 2 ? i - 2 : i + 1]]);
  const rest = Float32Array.from(corners, (_, i) => length(i));
  for (const name of ["Run", "Leap"]) {
    mixer.stopAllAction();
    play(name);
    const clip = THREE.AnimationClip.findByName(animations, name);
    let stretch = 0;
    for (let frame = 0; frame < Math.round(clip.duration * 60); frame++) {
      step(frame ? 1 / 60 : 0);
      points.forEach((point, i) => skirt.applyBoneTransform(i, point.fromBufferAttribute(position, i).add(offset.fromBufferAttribute(deform, i))));
      for (let i = 0; i < corners.length; i++) stretch = Math.max(stretch, length(i) / rest[i]);
    }
    t.diagnostic(`${name} peak skirt stretch ${stretch.toFixed(2)}×`);
    assert.ok(stretch < 4, `${name} splits the hem`);
  }
});

test("the skirt trails motion consistently across frame rates while the waist stays pinned", async () => {
  const { model, garments, settings, step } = await character();
  const { position, deform } = garments.Skirt[0].geometry.attributes;
  const top = garments.Skirt[0].geometry.boundingBox.max.y;
  const response = (fps) => {
    model.position.z = 0;
    step(0);
    const samples = [];
    for (let frame = 1; frame <= fps / 2; frame++) {
      model.position.z = 0.06 * Math.sin(4 * Math.PI * frame / fps);
      step(1 / fps);
      if (frame % (fps / 30)) continue;
      let trail = 0;
      for (let i = 0; i < position.count; i++) {
        const dz = deform.getZ(i);
        if (position.getY(i) > top - 0.06) assert.ok(Math.abs(dz) < 0.0001);
        if (Math.abs(dz) > Math.abs(trail)) trail = dz;
      }
      samples.push(trail);
    }
    return samples;
  };
  const reference = response(30);
  assert.ok(reference[0] < -0.003 && Math.max(...reference) > 0.005 && peak(reference) < 0.04);
  for (const fps of [60, 120, 240]) {
    response(fps).forEach((value, i) => assert.ok(Math.abs(value - reference[i]) < 0.001));
  }
  settings.strength = 0;
  step(1 / 60);
  assert.equal(peak(deform.array), 0);
  settings.strength = 1;
  model.position.x = 2;
  step(1 / 60);
  assert.equal(peak(deform.array), 0);
});
