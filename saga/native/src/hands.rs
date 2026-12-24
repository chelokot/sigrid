use crate::{body::Aim, face::{CENTRE, FOCAL}, net::{Crop, Engine, Image, Net}};
use anyhow::Result;
use glam::{Vec2, Vec3};
use ort::value::TensorRef;
use serde::{Deserialize, Serialize};

pub const JOINTS: usize = 21;
const SIDE: usize = 320;
const WIDE: usize = 640;
const HIGH: usize = 384;
const BAR: f32 = 12.0;
const SURE: f32 = 0.35;
const VISIBLE: [usize; 2] = [7, 4];
const APART: f32 = 0.5;
const STRAY: f32 = 130.0;
const ASTRAY: f32 = 1.0;
const TINY: f32 = 0.2;
const TAKEN: f32 = 0.5;
const KEPT: f32 = 0.2;
const SAME: f32 = 0.25;
const ATOP: f32 = 0.18;
const FAMILIAR: f32 = 0.5;
const PATIENCE: usize = 4;
const GROWTH: f32 = 1.15;
const FORESIGHT: f32 = 0.7;

#[derive(Clone, Serialize, Deserialize)]
pub struct Hand {
    pub flat: [Vec2; JOINTS],
    pub solid: [Vec3; JOINTS],
    pub seen: [f32; JOINTS],
    pub depth: f32,
    pub sure: f32,
}

const FLESH: f32 = 0.2;
const BACK: [usize; 9] = [0, 1, 2, 5, 7, 11, 15, 19, 17];

impl Hand {
    pub fn covers(&self, at: Vec2, border: f32) -> f32 {
        let ends = || BACK.into_iter().zip(BACK.into_iter().cycle().skip(1)).map(|(a, b)| (self.flat[a] - at, self.flat[b] - at));
        let inside = ends().filter(|(a, b)| (a.y > 0.0) != (b.y > 0.0) && a.x + (b.x - a.x) * a.y / (a.y - b.y) > 0.0).count() % 2 == 1;
        let edge = ends().map(|(a, b)| a.lerp(b, (-a.dot(b - a) / (b - a).length_squared()).clamp(0.0, 1.0)).length()).fold(f32::MAX, f32::min);
        let flesh = self.flat[5].distance(self.flat[17]) * FLESH;
        ((if inside { edge } else { -edge } + flesh) / border).clamp(0.0, 1.0)
    }
}

#[derive(Clone, Copy)]
pub struct Area {
    pub centre: Vec2,
    pub extent: f32,
}

impl Area {
    pub fn of(points: impl Iterator<Item = Vec2> + Clone, room: f32) -> Self {
        let (low, high) = points.fold((Vec2::MAX, Vec2::MIN), |(l, h), p| (l.min(p), h.max(p)));
        Self { centre: (low + high) / 2.0, extent: (high - low).max_element().max(32.0) * room }
    }

    fn overlap(&self, other: &Area) -> f32 {
        let both = ((self.extent + other.extent) / 2.0 - (self.centre - other.centre).abs()).clamp(Vec2::ZERO, Vec2::splat(self.extent.min(other.extent)));
        both.x * both.y / self.extent.min(other.extent).powi(2)
    }
}

pub struct Finder {
    net: Net,
    pixels: Vec<u8>,
}

impl Finder {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.open("palms16.onnx", &["boxes"])?, pixels: vec![0; WIDE * HIGH * 3] })
    }

    pub fn see(&mut self, image: &Image) -> Result<[Option<Area>; 2]> {
        let scale = WIDE as f32 / image.wide as f32;
        let crop = Crop { scale, shift: [0.0, -BAR / scale], mirrored: false };
        crop.cut(image, [WIDE, HIGH], 114, &mut self.pixels);
        let found = self.net.run(&[("image", TensorRef::from_array_view(([1, HIGH, WIDE, 3], &self.pixels[..]))?.upcast_ref())])?;
        Ok([0, 1].map(|side| {
            let best = found[0].chunks_exact(6).max_by(|a, b| a[4 + side].total_cmp(&b[4 + side]))?;
            (best[4 + side] > SURE && best[4 + side] > best[5 - side]).then(|| Area { centre: Vec2::from(crop.back(best[0], best[1])), extent: best[2].max(best[3]) / scale * 1.25 })
        }))
    }
}

pub struct Watcher {
    net: Net,
    pixels: Vec<u8>,
    areas: [Option<Area>; 2],
    pace: [Vec2; 2],
    missed: [usize; 2],
    seen: [bool; 2],
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.open("hands16.onnx", &["pt_uv", "pt_xyz", "pt_vis", "pt_depth", "verify_logits"])?, pixels: vec![0; 2 * SIDE * SIDE * 3], areas: [None; 2], pace: [Vec2::ZERO; 2], missed: [0; 2], seen: [false; 2] })
    }

    pub fn missing(&self) -> bool {
        (0..2).any(|side| self.lost(side))
    }

    fn lost(&self, side: usize) -> bool {
        self.areas[side].is_none() || self.missed[side] > 0
    }

    pub fn offer(&mut self, mut found: [Option<Area>; 2], aim: Option<&Aim>) {
        if let Some(Aim { wrists, .. }) = aim {
            let foreign = [0, 1].map(|side| found[side].is_some_and(|area| {
                let [own, other] = [side, 1 - side].map(|k| area.centre.distance(wrists[k]));
                own > STRAY && own > other * 1.7
            }));
            for side in (0..2).filter(|&side| foreign[side]) {
                let area = found[side].take();
                if found[1 - side].is_none() && !foreign[1 - side] {
                    found[1 - side] = area;
                }
            }
        }
        for side in 0..2 {
            let taken = |area: &Area| !self.lost(1 - side) && self.areas[1 - side].is_some_and(|other| other.overlap(area) > APART);
            if self.lost(side) && let Some(area) = found[side].filter(|area| !taken(area)) {
                (self.areas[side], self.pace[side], self.missed[side]) = (Some(area), Vec2::ZERO, 1);
            }
        }
    }

    pub fn warm(&mut self, image: &Image) -> Result<()> {
        self.areas = [Some(Area { centre: CENTRE.as_vec2(), extent: SIDE as f32 }); 2];
        self.see(image, None)?;
        self.areas = [None; 2];
        Ok(())
    }

    pub fn see(&mut self, image: &Image, aim: Option<&Aim>) -> Result<[Option<Hand>; 2]> {
        let mut hands = [None, None];
        if self.areas.iter().all(Option::is_none) {
            return Ok(hands);
        }
        let (focal, middle, last) = (FOCAL as f32, CENTRE.as_vec2(), image.wide as f32 - 1.0);
        let (mut rays, mut conditions) = ([[0.0f32; 4]; 2], [[0.0f32; 3]; 2]);
        let mut crops = [None, None];
        for side in 0..2 {
            let Some(Area { centre, extent }) = self.areas[side] else { continue };
            let mirrored = side == 0;
            let x = if mirrored { last - centre.x } else { centre.x };
            let mut crop = Crop::around([x, centre.y], extent, SIDE);
            crop.mirrored = mirrored;
            crop.cut(image, [SIDE, SIDE], 0, &mut self.pixels[side * SIDE * SIDE * 3..(side + 1) * SIDE * SIDE * 3]);
            let step = 1.0 / crop.scale / focal;
            rays[side] = [step, (crop.shift[0] - middle.x) / focal, step, (crop.shift[1] - middle.y) / focal];
            conditions[side] = [(x - middle.x) / focal, (centre.y - middle.y) / focal, extent / focal];
            crops[side] = Some(crop);
        }
        let found = self.net.run(&[
            ("image", TensorRef::from_array_view(([2, SIDE, SIDE, 3], &self.pixels[..]))?.upcast_ref()),
            ("ray", TensorRef::from_array_view(([2, 4], rays.as_flattened()))?.upcast_ref()),
            ("cond", TensorRef::from_array_view(([2, 3], conditions.as_flattened()))?.upcast_ref()),
        ])?;
        let [flat, solid, seen, depth, checks] = &found[..] else { unreachable!() };
        let share = |x: f32| 1.0 / (1.0 + (-x).exp());
        for (side, crop) in crops.iter().enumerate() {
            let Some(crop) = crop else { continue };
            let sure = share(checks[side * 2]).min(share(checks[side * 2 + 1]));
            let hand = Hand {
                flat: std::array::from_fn(|j| {
                    let at = (side * JOINTS + j) * 2;
                    let [x, y] = crop.back(flat[at] * SIDE as f32, flat[at + 1] * SIDE as f32);
                    Vec2::new(if crop.mirrored { last - x } else { x }, y)
                }),
                solid: std::array::from_fn(|j| Vec3::from_slice(&solid[(side * JOINTS + j) * 3..]) * if crop.mirrored { Vec3::new(-1.0, 1.0, 1.0) } else { Vec3::ONE }),
                seen: std::array::from_fn(|j| share(seen[side * JOINTS + j])),
                depth: depth[side].exp() * focal * crop.scale / SIDE as f32,
                sure,
            };
            let edge = Vec2::new(image.wide as f32, image.high as f32);
            let inside = hand.flat.iter().filter(|p| p.cmpgt(Vec2::ZERO).all() && p.cmplt(edge).all()).count();
            let real = aim.is_none_or(|aim| hand.flat[0].distance(aim.wrists[side]) < aim.face * ASTRAY && Area::of(hand.flat.iter().copied(), 1.0).extent > aim.face * TINY);
            let known = self.seen[side];
            hands[side] = (sure > if known { KEPT } else { TAKEN } && inside >= VISIBLE[usize::from(known)] && real).then_some(hand);
        }
        if let [Some(left), Some(right)] = &hands {
            let areas = [left, right].map(|h| Area::of(h.flat.iter().copied(), 1.0));
            let size = areas[0].extent.min(areas[1].extent);
            let near = left.flat.iter().zip(&right.flat).map(|(a, b)| a.distance(*b)).sum::<f32>() / JOINTS as f32;
            if near < size * SAME || areas[0].centre.distance(areas[1].centre) < size * ATOP {
                let trust = |hand: &Hand, side: usize| hand.sure + if self.seen[side] { FAMILIAR } else { 0.0 };
                let worse = usize::from(trust(left, 0) > trust(right, 1));
                (hands[worse], self.areas[worse]) = (None, None);
            }
        }
        for (side, hand) in hands.iter().enumerate() {
            if let Some(hand) = hand {
                let area = Area::of(hand.flat.iter().copied(), 1.25);
                let step = self.areas[side].filter(|_| self.seen[side]).map_or(Vec2::ZERO, |last| area.centre - (last.centre - self.pace[side]));
                (self.pace[side], self.missed[side], self.seen[side]) = (step * FORESIGHT, 0, true);
                self.areas[side] = Some(Area { centre: area.centre + self.pace[side], extent: area.extent });
            } else {
                self.missed[side] += 1;
                self.pace[side] = Vec2::ZERO;
                self.seen[side] &= self.missed[side] <= PATIENCE;
                self.areas[side] = self.areas[side].filter(|_| self.missed[side] <= PATIENCE).map(|area| Area { extent: area.extent * GROWTH, ..area });
            }
        }
        Ok(hands)
    }
}
