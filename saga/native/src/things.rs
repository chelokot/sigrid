use crate::net::{Crop, Engine, Image, Net};
use anyhow::Result;
use glam::Vec2;
use ort::value::TensorRef;
use serde::{Deserialize, Serialize};

const SIDE: usize = 640;
const CLASSES: usize = 366;
const SURE: f32 = 0.22;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Serialize, Deserialize)]
pub enum Kind {
    Cup,
    Bottle,
    Meat,
    Fruit,
    Stick,
    Bread,
    Headphones,
}

const NAMES: [(Kind, &[usize]); 7] = [
    (Kind::Cup, &[11, 141, 210, 123, 27]),
    (Kind::Bottle, &[9, 36, 65, 291]),
    (Kind::Meat, &[222, 183, 235, 305, 314, 201, 279, 359]),
    (Kind::Fruit, &[83, 105, 237, 199, 272, 108, 251, 310, 136, 275, 156, 186]),
    (Kind::Stick, &[113, 196, 153, 104, 280, 260, 337, 228, 188]),
    (Kind::Bread, &[63, 266, 98, 151, 175, 172, 338, 129, 330, 144, 281, 304]),
    (Kind::Headphones, &[126, 208]),
];

#[derive(Clone, Serialize, Deserialize)]
pub struct Thing {
    pub kind: Kind,
    pub sure: f32,
    pub centre: Vec2,
    pub size: Vec2,
}

impl Thing {
    pub fn away(&self, point: Vec2) -> f32 {
        ((point - self.centre).abs() - self.size / 2.0).max(Vec2::ZERO).length()
    }

    pub fn same(&self, other: &Thing) -> f32 {
        let both = ((self.size + other.size) / 2.0 - (self.centre - other.centre).abs()).clamp(Vec2::ZERO, self.size.min(other.size));
        let shared = both.x * both.y;
        shared / (self.size.element_product() + other.size.element_product() - shared)
    }
}

pub struct Watcher {
    net: Net,
    bytes: Vec<u8>,
    pixels: Vec<f32>,
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.mixed("things.onnx", &["logits", "pred_boxes"])?, bytes: vec![0; 3 * SIDE * SIDE], pixels: vec![0.0; 3 * SIDE * SIDE] })
    }

    pub fn see(&mut self, image: &Image) -> Result<Vec<Thing>> {
        let crop = Crop::around([image.wide as f32 / 2.0, image.high as f32 / 2.0], image.wide as f32, SIDE);
        crop.cut(image, [SIDE, SIDE], 114, &mut self.bytes);
        for (k, pixel) in self.bytes.chunks_exact(3).enumerate() {
            (0..3).for_each(|c| self.pixels[c * SIDE * SIDE + k] = f32::from(pixel[c]) / 255.0);
        }
        let found = self.net.run(&[("pixel_values", TensorRef::from_array_view(([1, 3, SIDE, SIDE], &self.pixels[..]))?.upcast_ref())])?;
        let mut things: Vec<Thing> = found[0].chunks_exact(CLASSES).zip(found[1].chunks_exact(4)).flat_map(|(scores, area)| {
            NAMES.iter().filter_map(|&(kind, classes)| {
                let sure = 1.0 / (1.0 + (-classes.iter().map(|&c| scores[c]).fold(f32::MIN, f32::max)).exp());
                let [x, y] = crop.back(area[0] * SIDE as f32, area[1] * SIDE as f32);
                (sure > SURE).then(|| Thing { kind, sure, centre: Vec2::new(x, y), size: Vec2::new(area[2], area[3]) * SIDE as f32 / crop.scale })
            }).collect::<Vec<_>>()
        }).collect();
        things.sort_by(|a, b| b.sure.total_cmp(&a.sure));
        let mut kept: Vec<Thing> = vec![];
        for thing in things {
            if kept.iter().all(|other| other.kind != thing.kind || other.same(&thing) < 0.5) {
                kept.push(thing);
            }
        }
        Ok(kept)
    }
}
