import { through } from "./motion.js";

const both = (name, value) => ({ [`${name}L`]: value, [`${name}R`]: value });

const smile = (s, tilt = 0.01) => ({
  smileL: s + tilt, smileR: s - tilt, cheek: 0.45 * s ** 1.3, squint: 0.16 * s, sneer: 0.12 * s ** 1.5, upperUp: 0.06 * s ** 1.7, lowerDown: 0.24 * s ** 1.7,
  dimple: 0.16 * s ** 1.4, shrug: 0.16 * s, press: 0.06 * s, ...both("browDown", 0.30 * s ** 1.5),
});

export const EMOTIONS = {
  calm: { ...smile(0.12) },
  warm: { ...smile(0.42), nod: -1 },
  joy: { ...smile(0.70), jaw: 0.04, nod: -3 },
  smirk: { ...smile(0.34, 0.03), browOuterR: 0.12, lean: -3 },
  resolve: { ...both("browDown", 0.42), squint: 0.22, press: 0.26, nod: 4 },
  fury: { ...both("browDown", 0.92), squint: 0.30, sneer: 0.75, jaw: 0.52, upperUp: 0.62, lowerDown: 0.55, stretch: 0.40, nod: 3 },
  effort: { ...both("browDown", 0.48), squint: 0.30, sneer: 0.30, jaw: 0.24, stretch: 0.30, lowerDown: 0.30, upperUp: 0.16 },
  run: { ...both("browDown", 0.22), squint: 0.14, jaw: 0.16, funnel: 0.12, upperUp: 0.10 },
  wonder: { browInner: 0.34, ...both("browOuter", 0.26), wide: 0.40, ...both("smile", 0.10), nod: -5 },
  wistful: { browInner: 0.24, wide: 0.06, press: 0.06, nod: 5, lean: -2 },
};

const PACE = { brow: 9, squi: 8, wide: 9, chee: 6, snee: 9, jaw: 7, smil: 4.6, nod: 2.6, lean: 2.2 };
const POSE = ["nod", "sway", "lean", "gazeX", "gazeY"];

export class Actor {
  constructor(shapes, { rate, takes }) {
    this.rate = rate; this.takes = takes;
    this.keys = [...shapes, "wide", ...POSE];
    this.middle = Object.fromEntries(this.keys.map((key) => [key, takes.idle[key].reduce((sum, x) => sum + x, 0) / takes.idle[key].length]));
    this.value = Object.fromEntries(this.keys.map((key) => [key, 0]));
    this.speed = { ...this.value }; this.face = { ...this.value };
    this.mix = [["calm", 1]];
    this.time = 0; this.scene = null; this.playing = false; this.share = 0; this.live = null;
  }

  feel(...mix) { this.mix = mix.map((m) => (Array.isArray(m) ? m : [m, 1])); }

  perform(name, at = 0) { const from = this.time - at; this.scene = (key) => this.read(this.takes[name], key, this.time - from, false); this.live = null; this.playing = true; }

  follow(live) { this.scene = (key) => live[key]; this.live = live; this.playing = true; }

  release() { this.playing = false; }

  settle() { for (const key of this.keys) { this.value[key] = this.wanted(key); this.speed[key] = 0; } this.share = this.playing ? 1 : 0; this.compose(1); }

  wanted(key) { return this.mix.reduce((sum, [name, share]) => sum + (EMOTIONS[name][key] ?? 0) * share, 0); }

  read(take, key, time, loop) {
    const track = take[key], last = track.length - 1, at = loop ? (time * this.rate) % track.length : Math.min(Math.max(time * this.rate, 0), last), i = Math.floor(at);
    const point = (k) => track[loop ? (k + track.length) % track.length : Math.min(Math.max(k, 0), last)];
    return through(at - i).reduce((sum, share, k) => sum + share * point(i - 1 + k), 0);
  }

  compose(liveliness) {
    for (const key of this.keys) {
      const life = this.read(this.takes.idle, key, this.time, true) - (key === "blink" ? 0 : this.middle[key]);
      const free = this.value[key] + (key === "blink" ? life : liveliness * life);
      this.face[key] = this.share > 0.001 ? free + (this.scene(key) - free) * this.share : free;
    }
  }

  lean(key) { return this.live ? this.live[key] * this.share : 0; }

  update(dt, liveliness = 1) {
    this.time += dt;
    const towards = this.playing ? 1 : 0;
    this.share += Math.sign(towards - this.share) * Math.min(Math.abs(towards - this.share), dt / 0.6);
    for (const key of this.keys) {
      const pace = PACE[key] ?? PACE[key.slice(0, 4)] ?? 6;
      this.speed[key] += (pace * pace * (this.wanted(key) - this.value[key]) - 1.7 * pace * this.speed[key]) * dt;
      this.value[key] += this.speed[key] * dt;
    }
    this.compose(liveliness);
  }
}
