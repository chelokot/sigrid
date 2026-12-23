import { Player } from "./player.js";

const SLOWEST = 1 / 24, WARMUP = 180, METERED = 24, SCALES = [1, 0.85, 0.7, 0.58];
const MOODS = ["gold", "night", "storm"];
const LIFT = { gold: 1.2, night: 1.75, storm: 1.05 };
const HELP = [["WASD", "идти"], ["Shift", "бежать"], ["Ctrl / C", "красться"], ["Space", "прыжок"], ["ЛКМ / F", "удар топором"], ["ПКМ / R", "серия ударов"], ["Мышь", "камера"], ["Колесо", "ближе / дальше"], ["V / F5", "вид спереди"], ["T", "закат · ночь · метель"], ["B", "плащ"], ["P", "фоторежим"], ["H", "подсказки"]];

export function element(style, parent = document.body) { const e = document.createElement("div"); e.style.cssText = style; parent.append(e); return e; }

export function play(saga, canvas) {
  const { sigrid, world, view, wind } = saga, player = new Player(saga), { keys } = player;
  const state = { photo: false, scale: 0, mood: 0, cloak: true, frames: 0, since: performance.now(), fps: 0 };
  const font = "font:0.9rem/1.7 Georgia,serif;color:#f3e6cf;text-shadow:0 0.06rem 0.4rem #000a;";
  const help = element(`position:fixed;left:2rem;bottom:2rem;${font}pointer-events:none;transition:opacity .8s`);
  help.innerHTML = HELP.map(([key, what]) => `<div><b style="display:inline-block;min-width:6.5rem;color:#ffc078;font-weight:600">${key}</b>${what}</div>`).join("");
  const title = element(`position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;${font}cursor:pointer;transition:opacity .6s;background:radial-gradient(#0000,#0008)`);
  title.innerHTML = '<div style="font-size:5rem;letter-spacing:1.6rem;padding-left:1.6rem;line-height:1.2">SIGRID</div><div style="opacity:.85;letter-spacing:.2rem">нажми, чтобы играть</div>';
  const badge = element(`position:fixed;right:1.2rem;top:1rem;${font}font-size:.75rem;opacity:.6;pointer-events:none`);

  const resize = () => view.size(Math.round(innerWidth * SCALES[state.scale]), Math.round(innerHeight * SCALES[state.scale]), 2);
  addEventListener("resize", resize);
  resize();
  wind.base.set(0.9, 0, -0.4); wind.gust = 0.6;
  view.aperture = 0; view.reach = 6;
  view.lift = LIFT.gold; view.sun.shadow.mapSize.set(2048, 2048); view.sky.shadow.mapSize.set(1024, 1024); view.sky.shadow.autoUpdate = false;
  sigrid.teleport(0.5, 3.5, 3.0); sigrid.animator.play("Stand", 0);
  player.yaw = 3.1;
  const photo = (on) => { state.photo = on; view.sky.shadow.autoUpdate = on; sigrid.hair.detail(on ? 1 : 0.30, on ? 1 : 0.07); sigrid.fur.detail(on ? 1 : 0.32, on ? 1 : 0.08); if (on) view.begin(); };
  photo(false);

  const strike = () => { if (!state.photo) player.strike(); };
  const flurry = () => { if (!state.photo) player.flurry(); };
  const actions = {
    Space: () => player.jump(), KeyF: strike, KeyR: flurry,
    KeyV: () => { player.front = !player.front; }, F5: () => { player.front = !player.front; },
    KeyT: () => { state.mood = (state.mood + 1) % MOODS.length; world.mood(MOODS[state.mood]); view.lift = LIFT[MOODS[state.mood]]; view.gain = null; wind.gust = MOODS[state.mood] === "storm" ? 1.6 : 0.6; },
    KeyB: () => { state.cloak = !state.cloak; sigrid.outfit({ cloak: state.cloak }); },
    KeyH: () => { help.style.opacity = help.style.opacity === "0" ? "1" : "0"; },
    KeyP: () => photo(!state.photo),
  };
  addEventListener("keydown", (e) => {
    if (e.code in actions || ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ControlLeft"].includes(e.code)) e.preventDefault();
    if (e.repeat) return;
    if (state.photo && e.code !== "KeyP") photo(false);
    keys.add(e.code); actions[e.code]?.();
  });
  addEventListener("keyup", (e) => keys.delete(e.code));
  addEventListener("blur", () => keys.clear());
  title.addEventListener("click", () => canvas.requestPointerLock());
  canvas.addEventListener("mousedown", (e) => { if (document.pointerLockElement !== canvas) canvas.requestPointerLock(); else if (e.button === 0) strike(); else if (e.button === 2) flurry(); });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  document.addEventListener("pointerlockchange", () => { const inside = document.pointerLockElement === canvas; title.style.opacity = inside ? "0" : "1"; title.style.pointerEvents = inside ? "none" : "auto"; if (!inside) keys.clear(); });
  addEventListener("mousemove", (e) => { if (document.pointerLockElement !== canvas || state.photo) return; player.yaw -= e.movementX * 0.0026; player.pitch = Math.min(1.1, Math.max(-0.28, player.pitch + e.movementY * 0.0021)); });
  addEventListener("wheel", (e) => { player.distance = Math.min(7, Math.max(1.0, player.distance * Math.exp(e.deltaY * 0.0011))); }, { passive: true });

  let last = performance.now();
  const frame = (now) => {
    requestAnimationFrame(frame);
    const spent = Math.min(SLOWEST, Math.max(0.001, (now - last) / 1000));
    last = now;
    if (state.photo) { if (view.taken < 160) { view.sample(true); view.gather(); view.show(null, 0); } return; }
    player.update(spent); saga.tick(spent);
    player.follow(spent);
    view.sky.shadow.needsUpdate = state.frames % 2 === 0;
    view.begin(); view.sample(false); view.gather(); view.show(null, view.gain ? 0 : 1);
    if (state.frames % METERED === 0) view.observe(0.35);
    if (++state.frames % 90 === 0) {
      state.fps = 90000 / (now - state.since); state.since = now;
      badge.textContent = `${state.fps.toFixed(0)} fps`;
      if (state.frames > WARMUP && state.fps < 45 && state.scale < SCALES.length - 1) { state.scale++; resize(); }
    }
  };
  requestAnimationFrame(frame);
  Object.assign(saga, { player, state });
}
