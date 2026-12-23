import { Film } from "./film.js";
import { quality } from "./physics.js";
import { stage } from "./stage.js";

const canvas = document.getElementById("view");
canvas.addEventListener("webglcontextlost", () => location.reload());
const filming = location.search.includes("capture"), masked = location.search.includes("mask");
if (!filming) Object.assign(quality, { rate: 100, fine: 2, rounds: 2, contacts: 3, patience: 5, substep: 1 / 300, thorough: false });
const saga = await stage(canvas);
if (filming) saga.film = new Film(saga);
else if (masked) (await import("./mask.js")).wear(saga, canvas);
else (await import("./game.js")).play(saga, canvas);
window.saga = saga;
