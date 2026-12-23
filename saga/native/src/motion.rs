use crate::{asset::Asset, skeleton::Skeleton};
use anyhow::Result;
use glam::{Mat4, Quat, Vec3, Vec4};

pub fn through(t: f32) -> [f32; 4] {
    [t * (t * (2.0 - t) - 1.0), t * t * (3.0 * t - 5.0) + 2.0, t * (t * (4.0 - 3.0 * t) + 1.0), t * t * (t - 1.0)].map(|w| w / 2.0)
}

pub struct Stance {
    turns: Vec<Vec4>,
    places: Vec<Vec3>,
    slots: Vec<usize>,
    frames: usize,
    duration: f32,
    pelvis: usize,
    basis: Mat4,
    pub time: f32,
}

impl Stance {
    pub fn new(asset: &Asset, skeleton: &Skeleton) -> Result<Self> {
        let clip = &asset.clips["Stand"];
        let pelvis = skeleton.id("pelvis");
        Ok(Self {
            turns: asset.floats("clip.Stand.q")?.chunks_exact(4).map(Vec4::from_slice).collect(),
            places: asset.triples("clip.Stand.p")?.into_iter().map(|p| Vec3::new(p.x, p.z, -p.y)).collect(),
            slots: asset.moving.iter().map(|name| skeleton.id(name)).collect(),
            frames: clip.frames,
            duration: clip.duration,
            pelvis,
            basis: skeleton.bones[pelvis].parent.map_or(Mat4::IDENTITY, |p| skeleton.bones[p].inverse),
            time: 0.0,
        })
    }

    pub fn update(&mut self, skeleton: &mut Skeleton, dt: f32) {
        self.time += dt;
        let span = self.frames - 1;
        let f = (self.time / self.duration).rem_euclid(1.0) * span as f32;
        let a = (f.floor() as usize).min(span - 1);
        let shares = through(f - a as f32);
        let keys = [(a + span - 1) % span, a, a + 1, if a + 2 > span { (a + 2) % span } else { a + 2 }];
        let count = self.slots.len();
        for (j, &slot) in self.slots.iter().enumerate() {
            let base = self.turns[a * count + j];
            let sum: Vec4 = keys.iter().zip(shares).map(|(k, share)| { let q = self.turns[k * count + j]; q * if q.dot(base) < 0.0 { -share } else { share } }).sum();
            let bone = &mut skeleton.bones[slot];
            bone.turn = Quat::from_vec4(sum).normalize();
            bone.at = bone.home.0;
        }
        let root = &mut skeleton.bones[self.slots[0]];
        root.turn = root.home.1;
        let at: Vec3 = keys.iter().zip(shares).map(|(k, share)| self.places[*k] * share).sum();
        skeleton.bones[self.pelvis].at = self.basis.transform_point3(at);
    }
}
