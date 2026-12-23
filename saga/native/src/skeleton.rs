use crate::asset::{Asset, upright};
use glam::{Mat4, Quat, Vec3};
use std::collections::HashMap;

pub struct Bone {
    pub parent: Option<usize>,
    pub length: f32,
    pub rest: Mat4,
    pub inverse: Mat4,
    pub home: (Vec3, Quat),
    pub at: Vec3,
    pub turn: Quat,
    pub world: Mat4,
    pub below: Vec<usize>,
}

pub struct Skeleton {
    pub bones: Vec<Bone>,
    pub index: HashMap<String, usize>,
    pub place: Vec3,
    pub heading: f32,
}

impl Skeleton {
    pub fn new(asset: &Asset) -> Self {
        let index: HashMap<_, _> = asset.bones.iter().enumerate().map(|(i, b)| (b.name.clone(), i)).collect();
        let mut bones: Vec<Bone> = vec![];
        for record in &asset.bones {
            let (rest, parent) = (upright(&record.matrix), record.parent.as_ref().map(|name| index[name]));
            let local = parent.map_or(rest, |p| bones[p].inverse * rest);
            let (_, turn, at) = local.to_scale_rotation_translation();
            bones.push(Bone { parent, length: record.length, rest, inverse: rest.inverse(), home: (at, turn), at, turn, world: rest, below: vec![] });
        }
        for i in 0..bones.len() {
            let mut above = Some(i);
            while let Some(k) = above {
                bones[k].below.push(i);
                above = bones[k].parent;
            }
        }
        Self { bones, index, place: Vec3::ZERO, heading: 0.0 }
    }

    pub fn id(&self, name: &str) -> usize {
        self.index[name]
    }

    pub fn refresh(&mut self, from: usize) {
        for k in 0..self.bones[from].below.len() {
            let i = self.bones[from].below[k];
            let above = self.bones[i].parent.map_or_else(|| Mat4::from_rotation_translation(Quat::from_rotation_y(self.heading), self.place), |p| self.bones[p].world);
            self.bones[i].world = above * Mat4::from_rotation_translation(self.bones[i].turn, self.bones[i].at);
        }
    }

    pub fn facing(&self, bone: usize) -> Quat {
        let mut turn = self.bones[bone].turn;
        let mut above = self.bones[bone].parent;
        while let Some(i) = above {
            turn = self.bones[i].turn * turn;
            above = self.bones[i].parent;
        }
        (Quat::from_rotation_y(self.heading) * turn).normalize()
    }

    fn above(&self, bone: usize) -> Quat {
        self.bones[bone].parent.map_or(Quat::from_rotation_y(self.heading), |p| self.facing(p))
    }

    pub fn aim(&mut self, bone: usize, world: Quat) {
        self.bones[bone].turn = (self.above(bone).inverse() * world).normalize();
    }

    pub fn spin(&mut self, bone: usize, by: Quat) {
        let above = self.above(bone);
        self.bones[bone].turn = (above.inverse() * by * above * self.bones[bone].turn).normalize();
    }

    pub fn point(&self, bone: usize) -> Vec3 {
        self.bones[bone].world.w_axis.truncate()
    }
}
