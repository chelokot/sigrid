use crate::{contact::smoothstep, face::Marks, mimic::Sides, net::{Engine, Image, Net}, steady::{Noise, Steady}};
use anyhow::Result;
use glam::{DVec2, Vec2};
use ort::value::TensorRef;

const SIDE: usize = 64;
const EYES: [usize; 4] = [171, 178, 542, 549];
const NOSE: usize = 147;
const BELOW: f64 = 0.8;
const SPAN: f64 = 1.25;
const SEEN: Noise = Noise { floor: 4.0, size: 1.0 };
const MOVED: Noise = Noise { floor: 1.0, size: 0.04 };
const SURE: [f32; 2] = [0.95, 0.975];
const LASTS: [f32; 2] = [0.8, 0.88];
const PATIENCE: f32 = 0.25;
const STILL: [f32; 2] = [0.35, 0.65];
const SHOWN: [f32; 2] = [0.3, 0.7];
const PEEK: f32 = 0.5;
const STRETCH: f32 = 1.4;
const SIDEWAYS: f32 = 0.55;
const AHEAD: f32 = 0.15;
const HANGING: f32 = 0.55;
const RAISED: f32 = 0.45;

const HUSHED: [&str; 11] = ["close", "press", "pucker", "roll", "rollUp", "chin", "shrug", "puff", "stretch", "funnel", "shift"];
const LIPS: [(&str, f32, f32); 7] = [("smileL", -1.8, 0.67), ("smileR", -2.0, 0.72), ("sneer", 1.5, 0.38), ("frown", 0.8, -0.29), ("dimple", -1.8, 0.43), ("upperUp", 2.3, 0.21), ("lowerDown", 5.8, -1.2)];
const HINGE: (f32, f32) = (31.9, -2.52);
const GAP: [f32; 2] = [17.0, 22.0];
const AJAR: f32 = 0.42;
const WIDEST: [f32; 2] = [0.6, 0.66];
const DROOP: f32 = 0.35;
const SOBER: f32 = 0.85;
const LIFT: [f32; 2] = [1.3, 0.3];
const LEAN: f32 = 0.6;
const LOWEST: f32 = -1.0;
const DIP: f32 = 1.1;
const SAG: f32 = 0.9;
const SWING: [f32; 2] = [1.45, 0.6];

pub struct Watcher {
    net: Net,
    pixels: Vec<f32>,
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.small("tongue.onnx", &["tongue"])?, pixels: vec![0.0; 3 * SIDE * SIDE] })
    }

    pub fn see(&mut self, image: &Image, marks: &Marks) -> Result<[f32; 5]> {
        let eyes = EYES.iter().map(|&k| marks.at[k]).sum::<DVec2>() / EYES.len() as f64;
        let down = marks.at[NOSE] - eyes;
        let across = DVec2::new(down.y, -down.x);
        let corner = marks.at[NOSE] + down * (BELOW - SPAN) - across * SPAN;
        for k in 0..SIDE * SIDE {
            let at = |v: usize| (v as f64 + 0.5) * 2.0 * SPAN / SIDE as f64;
            let tone = image.tone(corner + across * at(k % SIDE) + down * at(k / SIDE));
            (0..3).for_each(|c| self.pixels[c * SIDE * SIDE + k] = tone[c]);
        }
        let found = self.net.run(&[("mouth", TensorRef::from_array_view(([1, 3, SIDE, SIDE], &self.pixels[..]))?.upcast_ref())])?;
        Ok(std::array::from_fn(|k| found[0][k]))
    }
}

pub struct Tongue {
    hushed: Vec<usize>,
    lips: Vec<(usize, f32, f32)>,
    own: [usize; 4],
    jaw: usize,
    frown: usize,
    beams: [usize; 3],
    steady: [Steady; 3],
    sure: f32,
    pub at: [f32; 3],
}

impl Tongue {
    pub fn new(id: impl Fn(&str) -> usize) -> Self {
        Self { hushed: HUSHED.iter().map(|name| id(name)).collect(), lips: LIPS.iter().map(|&(name, gap, lift)| (id(name), gap, lift)).collect(), own: ["tongue", "tongueLift", "tongueFall", "tongueSide"].map(&id), jaw: id("jaw"), frown: id("frown"), beams: ["smileL", "smileR", "cheek"].map(&id), steady: Default::default(), sure: 0.0, at: [0.0; 3] }
    }

    pub fn follow(&mut self, [sure, tip_x, tip_y, root_x, root_y]: [f32; 5], dt: f32) {
        let [out, aside, rise] = self.at;
        let shown = smoothstep(out, SHOWN[0], SHOWN[1]);
        let [low, high] = [0, 1].map(|k| SURE[k] + (STILL[k] - SURE[k]) * shown);
        self.sure += (sure - self.sure) * (1.0 - (-dt / PATIENCE).exp());
        let seen = smoothstep(sure, low, high).max(smoothstep(self.sure, LASTS[0], LASTS[1]));
        let way = Vec2::new(tip_x - root_x, tip_y - root_y);
        let level = AHEAD - way.y;
        let aim = Vec2::new(way.x / SIDEWAYS, level / if level < 0.0 { HANGING } else { RAISED });
        let long = (aim.length() * STRETCH).min(1.0);
        let toward = |from: f32, to: f32| from + (to.clamp(-1.0, 1.0) - from) * seen;
        let [out_steady, aside_steady, rise_steady] = &mut self.steady;
        self.at = [out_steady.next(seen * (PEEK + (1.0 - PEEK) * long), SEEN, dt), aside_steady.next(toward(aside, aim.x), MOVED, dt), rise_steady.next(toward(rise, aim.y), MOVED, dt)];
    }

    pub fn pose(&self, sides: &mut [Sides]) {
        let [out, aside, rise] = self.at;
        let clear = smoothstep(out, 0.0, 0.15);
        if clear == 0.0 {
            return;
        }
        for &shape in &self.hushed {
            sides[shape].iter_mut().for_each(|v| *v *= 1.0 - clear);
        }
        for shape in self.beams {
            sides[shape].iter_mut().for_each(|v| *v *= 1.0 - clear * SOBER);
        }
        sides[self.frown].iter_mut().for_each(|v| *v *= 1.0 - clear * (1.0 - DROOP));
        let sum = |pick: fn(&(usize, f32, f32)) -> f32| self.lips.iter().map(|lip| sides[lip.0][0].midpoint(sides[lip.0][1]) * pick(lip)).sum::<f32>();
        let (parted, raised) = (sum(|lip| lip.1), sum(|lip| lip.2));
        let far = smoothstep(out, 0.72, 1.0);
        let curl = rise.max(0.0) * (1.0 - aside.abs()).powi(3) * far;
        let between = |range: [f32; 2]| range[0] + (range[1] - range[0]) * curl;
        let jaw = sides[self.jaw][0] * (1.0 - clear) + clear * sides[self.jaw][0].min(between(WIDEST)).max((between(GAP) - parted) / HINGE.0);
        let base = LIFT[0] + (LIFT[1] - LIFT[0]) * smoothstep(out, 0.55, 1.0);
        let lift = (clear * (base + LEAN * (raised + HINGE.1 * (jaw - AJAR)) - DIP * curl)).max(LOWEST);
        let fall = (-rise).max(SAG * aside.abs()) * far * (1.0 - curl) - curl;
        sides[self.jaw] = [jaw; 2];
        for (shape, value) in self.own.into_iter().zip([out, lift, fall, aside * far * far * between(SWING)]) {
            sides[shape] = [value; 2];
        }
    }
}
