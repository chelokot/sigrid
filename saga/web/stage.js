import * as THREE from "three";
import { load } from "./asset.js";
import { Sigrid } from "./sigrid.js";
import { View } from "./view.js";
import { furnish, World } from "./world.js";
import { wind } from "./physics.js";

export async function stage(canvas, base = "../assets") {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance", preserveDrawingBuffer: true });
  const vec = () => ({ value: new THREE.Vector3() }), num = (value = 0) => ({ value });
  const shared = { sunDirection: vec(), sunColor: vec(), skyDirection: vec(), skyColor: vec(), ambientUp: vec(), ambientSide: vec(), ambientDown: vec(), fogColor: vec(), glowColor: vec(), firePosition: vec(), fireColor: vec(),
    fogDensity: num(), aurora: num(), night: num(), time: num(), snowed: num(0), screen: { value: new THREE.Vector2(1280, 720) } };
  const scene = new THREE.Scene();
  const [asset, pack] = await Promise.all([load(base), furnish(base)]);
  const { maps } = pack;
  Object.assign(shared, { photo: num(), skyImage: { value: maps.sky }, plankImage: { value: maps.planks_diffuse }, barkImage: { value: maps.bark_diffuse }, boughImage: { value: maps.boughs }, snowRelief: { value: maps.snow_nor }, driftRelief: { value: maps.drift_nor }, rockImage: { value: maps.rock_diffuse }, cliffImage: { value: maps.cliff_diffuse } });
  const world = new World(scene, shared, renderer, pack);
  const view = new View(renderer, scene, shared, world);
  const around = new Set(scene.children), sigrid = new Sigrid(asset, scene, shared, renderer, world);
  view.cast = scene.children.filter((o) => !around.has(o)); view.set = [...around].filter((o) => !o.isLight);
  world.mood("gold");
  scene.environmentIntensity = 0.62;
  const tick = (dt) => { sigrid.update(dt); world.update(dt, sigrid.position, view.camera, wind.base); view.focus.copy(sigrid.position).setY(sigrid.lift + 0.95); };
  return { renderer, scene, shared, asset, world, view, sigrid, tick, wind, THREE };
}
