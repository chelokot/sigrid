use anyhow::{Context, Result};
use glam::{Mat3, Mat4, Quat, Vec3};
use memmap2::Mmap;
use serde::Deserialize;
use std::{collections::HashMap, fs::File, path::Path};

pub const SLOTS: usize = 4;
pub const FIRST: usize = 96;
pub const SURFACES: &str = include_str!("loot.glsl");

#[derive(Clone, Deserialize)]
pub struct Piece {
    pub first: i32,
    pub count: i32,
    pub feel: Vec<Vec3>,
    pub mouth: Vec3,
}

#[derive(Clone, Deserialize)]
pub struct Grip {
    pub centre: Vec3,
    pub axis: Vec3,
    pub turns: HashMap<String, Vec3>,
}

#[derive(Deserialize)]
struct Manifest {
    arrays: HashMap<String, [usize; 2]>,
    pieces: HashMap<String, Piece>,
    grip: Grip,
}

pub struct Loot {
    manifest: Manifest,
    bytes: Mmap,
}

impl Loot {
    pub fn load(folder: &Path) -> Result<Self> {
        let manifest = serde_json::from_reader(std::io::BufReader::new(File::open(folder.join("loot.json"))?))?;
        Ok(Self { manifest, bytes: unsafe { Mmap::map(&File::open(folder.join("loot.bin"))?)? } })
    }

    pub fn array(&self, name: &str) -> Result<&[u8]> {
        let [at, size] = *self.manifest.arrays.get(name).with_context(|| format!("no loot array {name}"))?;
        Ok(&self.bytes[at..at + size])
    }

    pub fn pieces(&self) -> &HashMap<String, Piece> {
        &self.manifest.pieces
    }

    pub fn grasp(&self) -> Grasp {
        Grasp { grip: self.manifest.grip.clone(), pieces: THINGS.iter().map(|name| self.manifest.pieces[*name].clone()).collect() }
    }
}

pub const TANKARD: usize = 0;
pub const THINGS: [&str; 6] = ["tankard", "horn", "leg0", "apple0", "loaf0", "fish0"];

pub struct Grasp {
    pub grip: Grip,
    pub pieces: Vec<Piece>,
}

impl Grasp {
    pub fn turn(&self, piece: usize, side: usize) -> Mat3 {
        Mat3::from_diagonal(if side == 0 && piece != TANKARD { Vec3::new(-1.0, 1.0, -1.0) } else { Vec3::ONE })
    }

    pub fn turned(&self, piece: usize, side: usize, point: Vec3) -> Vec3 {
        if side == 0 && piece == TANKARD { point * Vec3::new(1.0, 1.0, -1.0) } else { self.turn(piece, side) * point }
    }
}

#[derive(Clone)]
pub struct Held {
    pub name: String,
    pub at: Mat4,
}

pub fn mirror(point: Vec3) -> Vec3 {
    point * Vec3::new(-1.0, 1.0, 1.0)
}

impl Grip {
    pub fn seat(&self, side: usize, palm: Vec3) -> Mat4 {
        let (centre, axis) = if side == 1 { (self.centre, self.axis) } else { (mirror(self.centre), mirror(self.axis)) };
        let axis = axis.normalize();
        let out = (centre - palm).reject_from_normalized(axis).normalize();
        Mat4::from_rotation_translation(Quat::from_mat3(&Mat3::from_cols(out, axis, out.cross(axis))), centre)
    }

    pub fn turn(&self, side: usize, finger: &str) -> Quat {
        let turn = self.turns[finger];
        Quat::from_scaled_axis(if side == 1 { turn } else { turn * Vec3::new(1.0, -1.0, -1.0) })
    }
}
