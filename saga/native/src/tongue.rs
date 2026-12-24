use crate::{contact::smoothstep, face::Marks, mimic::Sides, net::{Engine, Image, Net}, steady::{Noise, Steady}};
use anyhow::Result;
use glam::DVec2;
use ort::value::TensorRef;

const SIDE: usize = 64;
const EYES: [usize; 4] = [171, 178, 542, 549];
const NOSE: usize = 147;
const BELOW: f64 = 0.8;
const SEEN: Noise = Noise { floor: 4.0, size: 1.0 };
const SURE: [f32; 2] = [0.93, 0.965];
const STILL: [f32; 2] = [0.35, 0.65];
const SHOWN: [f32; 2] = [0.3, 0.7];

const HUSHED: [&str; 11] = ["close", "press", "pucker", "roll", "rollUp", "chin", "shrug", "puff", "stretch", "funnel", "shift"];
const LIPS: [(&str, f32, f32); 7] = [("smileL", -1.8, 0.67), ("smileR", -2.0, 0.72), ("sneer", 1.5, 0.38), ("frown", 0.8, -0.29), ("dimple", -1.8, 0.43), ("upperUp", 2.3, 0.21), ("lowerDown", 5.8, -1.2)];
const HINGE: (f32, f32) = (31.9, -2.52);
const GAP: f32 = 15.0;
const AJAR: f32 = 0.42;
const WIDEST: f32 = 0.6;
const DROOP: f32 = 0.35;

pub struct Watcher {
    net: Net,
    pixels: Vec<f32>,
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.small("tongue.onnx", &["tongue"])?, pixels: vec![0.0; 3 * SIDE * SIDE] })
    }

    pub fn see(&mut self, image: &Image, marks: &Marks) -> Result<[f32; 2]> {
        let eyes = EYES.iter().map(|&k| marks.at[k]).sum::<DVec2>() / EYES.len() as f64;
        let down = marks.at[NOSE] - eyes;
        let across = DVec2::new(down.y, -down.x);
        let corner = marks.at[NOSE] + down * (BELOW - 1.0) - across;
        for k in 0..SIDE * SIDE {
            let at = |v: usize| (v as f64 + 0.5) * 2.0 / SIDE as f64;
            let tone = image.tone(corner + across * at(k % SIDE) + down * at(k / SIDE));
            (0..3).for_each(|c| self.pixels[c * SIDE * SIDE + k] = tone[c]);
        }
        let found = self.net.run(&[("mouth", TensorRef::from_array_view(([1, 3, SIDE, SIDE], &self.pixels[..]))?.upcast_ref())])?;
        Ok([found[0][0], found[0][1]])
    }
}

pub struct Tongue {
    hushed: Vec<usize>,
    lips: Vec<(usize, f32, f32)>,
    own: [usize; 4],
    jaw: usize,
    frown: usize,
    steady: [Steady; 2],
    pub at: [f32; 2],
}

impl Tongue {
    pub fn new(id: impl Fn(&str) -> usize) -> Self {
        Self { hushed: HUSHED.iter().map(|name| id(name)).collect(), lips: LIPS.iter().map(|&(name, gap, lift)| (id(name), gap, lift)).collect(), own: ["tongue", "tongueLift", "tongueFall", "tongueSide"].map(&id), jaw: id("jaw"), frown: id("frown"), steady: Default::default(), at: [0.0; 2] }
    }

    pub fn follow(&mut self, [out, aside]: [f32; 2], dt: f32) {
        let shown = smoothstep(self.at[0], SHOWN[0], SHOWN[1]);
        let [low, high] = [0, 1].map(|k| SURE[k] + (STILL[k] - SURE[k]) * shown);
        let out = smoothstep(out, low, high);
        self.at = [self.steady[0].next(out, SEEN, dt), self.steady[1].next(aside.clamp(-1.0, 1.0), SEEN, dt)];
    }

    pub fn pose(&self, sides: &mut [Sides]) {
        let [out, aside] = self.at;
        let clear = smoothstep(out, 0.0, 0.15);
        if clear == 0.0 {
            return;
        }
        for &shape in &self.hushed {
            sides[shape].iter_mut().for_each(|v| *v *= 1.0 - clear);
        }
        sides[self.frown].iter_mut().for_each(|v| *v *= 1.0 - clear * (1.0 - DROOP));
        let sum = |pick: fn(&(usize, f32, f32)) -> f32| self.lips.iter().map(|lip| sides[lip.0][0].midpoint(sides[lip.0][1]) * pick(lip)).sum::<f32>();
        let (parted, raised) = (sum(|lip| lip.1), sum(|lip| lip.2));
        let jaw = sides[self.jaw][0] * (1.0 - clear) + clear * sides[self.jaw][0].min(WIDEST).max((GAP - parted) / HINGE.0);
        let lift = clear * (0.85 - 0.55 * smoothstep(out, 0.6, 1.0) + 0.9 * (raised + HINGE.1 * (jaw - AJAR)));
        sides[self.jaw] = [jaw; 2];
        for (shape, value) in self.own.into_iter().zip([out, lift, smoothstep(out, 0.72, 1.0), aside * 0.75 * smoothstep(out, 0.65, 1.0)]) {
            sides[shape] = [value; 2];
        }
    }
}
