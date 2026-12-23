import * as THREE from "three";
import { element } from "./game.js";
import { HEIGHT, Output, WIDTH } from "./output.js";
import { Puppet } from "./puppet.js";

const SCENES = [["gold", 1.0], ["night", 1.55], ["storm", 1.0]];
const GREEN = new THREE.Vector4(0, 0.694, 0.251, 1), NONE = new THREE.Vector4(0, 0, 0, 0);
const SPOT = { x: 1.5, z: -3, heading: 0.62 }, FRAME = { distance: 1.75, fov: 23.5, drop: 0.145, aperture: 0.006 };
const SLOWEST = 1 / 20, STEP = 1 / 60, PLATE = 96, PATIENCE = 0.7, IDLE = 40;
const HELP = [["B", "фон"], ["G", "зелёный фон"], ["M", "зеркало"], ["C", "запомнить спокойное лицо"], ["V", "показать камеру"], ["H", "скрыть подсказки"]];
const OWN = "Sigrid";
const TROUBLE = { NotAllowedError: "Браузер не дал доступ к камере. Разреши его и обнови страницу.", NotFoundError: "Камера не найдена. Подключи её и обнови страницу.", NotReadableError: "Камера занята другой программой. Закрой её и обнови страницу." };

async function person() {
  const { mediaDevices } = navigator, open = (which) => mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 60 }, ...which } });
  const stream = await open(), [track] = stream.getVideoTracks();
  if (!track.label.startsWith(OWN)) return stream;
  track.stop();
  const real = (await mediaDevices.enumerateDevices()).find((d) => d.kind === "videoinput" && !d.label.startsWith(OWN));
  if (!real) throw new DOMException("", "NotFoundError");
  return open({ deviceId: { exact: real.deviceId } });
}

export async function wear(saga, canvas) {
  const { sigrid, world, view, wind } = saga, { actor, animator } = sigrid, { camera } = view;
  const puppet = new Puppet(sigrid.shapes, sigrid.asset.faces.habits), output = new Output(view);
  const state = { scene: 0, green: false, met: false, lost: Infinity, fps: 0, delay: 0, frames: 0, since: 0 };
  const font = "font:0.9rem/1.7 Georgia,serif;color:#f3e6cf;text-shadow:0 0.06rem 0.4rem #000a;";
  const help = element(`position:fixed;left:1.5rem;bottom:1.5rem;${font}pointer-events:none;transition:opacity .8s;opacity:0`);
  help.innerHTML = HELP.map(([key, what]) => `<div><b style="display:inline-block;min-width:2rem;color:#ffc078;font-weight:600">${key}</b>${what}</div>`).join("");
  const title = element(`position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;padding-bottom:3rem;box-sizing:border-box;${font}cursor:pointer;transition:opacity .6s;background:linear-gradient(#0000 55%,#000a)`);
  title.innerHTML = '<div style="font-size:3rem;letter-spacing:1rem;padding-left:1rem;line-height:1.2">SIGRID</div><div data-note style="opacity:.9">нажми, чтобы включить камеру</div><div style="opacity:.6;font-size:.75rem">видео обрабатывается на этом компьютере и никуда не отправляется</div>';
  const note = title.querySelector("[data-note]");
  const video = Object.assign(document.createElement("video"), { muted: true, playsInline: true });
  video.style.cssText = "position:fixed;right:1.2rem;bottom:1.2rem;width:12rem;border-radius:.6rem;display:none";
  document.body.append(video);

  const compose = () => {
    const { x, z, heading } = SPOT, at = new THREE.Vector3(x, sigrid.lift + sigrid.asset.eyes[0][1], z), ahead = new THREE.Vector3(Math.sin(heading), 0, Math.cos(heading));
    camera.position.copy(at).addScaledVector(ahead, FRAME.distance).setY(at.y - 0.01);
    camera.lookAt(at.x, at.y - FRAME.drop, at.z);
    camera.fov = FRAME.fov; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    view.focusPoint = at; view.reach = 1.6; view.aperture = FRAME.aperture; view.focus.copy(at);
    view.finish.uniforms.key.value.copy(NONE); view.paint(PLATE); view.gain = null; view.aperture = 0;
    view.begin(); view.sample(false); view.gather(); view.show(null, 1);
    view.finish.uniforms.key.value.copy(state.green ? GREEN : NONE);
  };
  const dress = (n) => { state.scene = n; const [mood, lift] = SCENES[n]; world.mood(mood); view.lift = lift; wind.gust = mood === "storm" ? 1.0 : 0.4; compose(); };

  wind.base.set(0.7, 0, -0.35); wind.gust = 0.4;
  view.sun.shadow.mapSize.set(2048, 2048); view.sky.shadow.mapSize.set(1024, 1024);
  sigrid.outfit({ skirt: false, axe: false }); sigrid.teleport(SPOT.x, SPOT.z, SPOT.heading); animator.play("Stand", 0); actor.feel("calm"); actor.settle();
  for (let i = 0; i < 90; i++) saga.tick(STEP);
  view.size(WIDTH, HEIGHT, 4); dress(0);
  canvas.style.objectFit = "contain";

  const actions = {
    KeyB: () => { state.green = false; dress((state.scene + 1) % SCENES.length); },
    KeyG: () => { state.green = !state.green; view.finish.uniforms.key.value.copy(state.green ? GREEN : NONE); },
    KeyM: () => { for (const { style } of [canvas, video]) style.transform = style.transform ? "" : "scaleX(-1)"; },
    KeyC: () => puppet.relearn(),
    KeyV: () => { video.style.display = video.style.display === "none" ? "block" : "none"; },
    KeyH: () => { help.style.opacity = help.style.opacity === "0" ? "1" : "0"; },
  };
  actions.KeyM();
  addEventListener("keydown", (e) => { if (!e.repeat) actions[e.code]?.(); });

  const tracker = new Worker(new URL("tracker.js", import.meta.url), { type: "module" });
  const awake = new Promise((ready, failed) => { tracker.onmessage = ready; tracker.onerror = (e) => failed(new Error(e.message)); });
  let seen = 0;
  const receive = ({ data }) => {
    const dt = Math.min(0.2, (data.time - seen) / 1000);
    state.delay += (performance.timeOrigin + performance.now() - data.time - state.delay) * 0.1; seen = data.time;
    if (!data.weights) return;
    if (state.lost > PATIENCE) { puppet.lose(); actor.follow(puppet.face); }
    state.lost = 0; state.met = true; puppet.follow(data, dt);
  };
  const start = async () => {
    title.removeEventListener("click", start); note.textContent = "просыпаюсь…";
    try {
      const [stream] = await Promise.all([person(), awake]);
      video.srcObject = stream; await video.play();
      const { readable } = new MediaStreamTrackProcessor({ track: stream.getVideoTracks()[0].clone() });
      tracker.onmessage = receive; tracker.postMessage(readable, [readable]);
      title.style.opacity = "0"; title.style.pointerEvents = "none"; help.style.opacity = "1"; setTimeout(() => { help.style.opacity = "0"; }, 8000);
    } catch (error) { note.textContent = TROUBLE[error.name] ?? `Не получилось: ${error.message}`; }
  };
  title.addEventListener("click", start);
  if ((await navigator.permissions.query({ name: "camera" })).state === "granted") start();

  let last = performance.now();
  const draw = () => {
    const now = performance.now(), spent = Math.min(SLOWEST, Math.max(0.001, (now - last) / 1000));
    last = now; state.lost += spent;
    if (state.lost > PATIENCE) actor.release();
    puppet.update(spent); saga.tick(spent);
    view.focus.copy(view.focusPoint);
    view.begin(); view.sample(false); view.gather(); output.send(); output.show(state.frames % 2 === 0); output.take();
    if (++state.frames % 30 === 0) { state.fps = 30000 / (now - state.since); state.since = now; }
  };
  const idle = () => { requestAnimationFrame(idle); output.send(); if (performance.now() - last > IDLE) draw(); };
  draw(); idle();
  tracker.addEventListener("message", draw);
  Object.assign(saga, { puppet, state, output, mask: { actions, compose, receive } });
}
