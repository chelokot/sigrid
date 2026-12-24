use anyhow::{Context, Result};
use glam::{Mat3, Mat4, Quat, Vec3};
use memmap2::Mmap;
use serde::Deserialize;
use std::{collections::HashMap, fs::File, path::Path};

pub const SLOTS: usize = 5;
pub const FIRST: usize = 95;
pub const SURFACES: &str = include_str!("loot.glsl");

#[derive(Clone, Deserialize)]
pub struct Piece {
    pub first: i32,
    pub count: i32,
    pub feel: Vec<Vec3>,
    pub aim: Vec<Vec3>,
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

#[derive(Clone, Deserialize)]
pub struct Laid {
    pub wrist: Vec3,
    pub across: Vec3,
    pub along: Vec3,
}

#[derive(Clone, Deserialize)]
pub struct Lace {
    pub far: f32,
    pub hands: [Laid; 2],
    pub turns: HashMap<String, Vec3>,
}

pub struct Loot {
    manifest: Manifest,
    laces: Vec<Lace>,
    bytes: Mmap,
}

impl Loot {
    pub fn load(folder: &Path) -> Result<Self> {
        let read = |name: &str| File::open(folder.join(name)).map(std::io::BufReader::new);
        Ok(Self { manifest: serde_json::from_reader(read("loot.json")?)?, laces: serde_json::from_reader(read("weave.json")?)?, bytes: unsafe { Mmap::map(&File::open(folder.join("loot.bin"))?)? } })
    }

    pub fn array(&self, name: &str) -> Result<&[u8]> {
        let [at, size] = *self.manifest.arrays.get(name).with_context(|| format!("no loot array {name}"))?;
        Ok(&self.bytes[at..at + size])
    }

    pub fn pieces(&self) -> &HashMap<String, Piece> {
        &self.manifest.pieces
    }

    pub fn grasp(&self) -> Grasp {
        Grasp { laces: self.laces.clone(), grip: self.manifest.grip.clone(), pieces: THINGS.iter().map(|name| self.manifest.pieces[*name].clone()).collect() }
    }
}

pub const TANKARD: usize = 0;
pub const THINGS: [&str; 5] = ["tankard", "horn", "leg0", "apple0", "fish0"];

pub struct Grasp {
    pub laces: Vec<Lace>,
    pub grip: Grip,
    pub pieces: Vec<Piece>,
}

impl Grasp {
    pub fn lace(&self, far: f32) -> Lace {
        let last = self.laces.len() - 1;
        let k = self.laces[1..last].iter().take_while(|lace| lace.far < far).count();
        let (near, wide) = (&self.laces[k], &self.laces[k + 1]);
        let share = ((far - near.far) / (wide.far - near.far)).clamp(0.0, 1.0);
        let between = |a: Vec3, b: Vec3| a.lerp(b, share);
        let hands = [0, 1].map(|side| {
            let (a, b) = (&near.hands[side], &wide.hands[side]);
            Laid { wrist: between(a.wrist, b.wrist), across: between(a.across, b.across).normalize(), along: between(a.along, b.along).normalize() }
        });
        Lace { far, hands, turns: near.turns.iter().map(|(name, &turn)| (name.clone(), between(turn, wide.turns[name]))).collect() }
    }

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

impl Laid {
    pub fn palm(&self) -> Mat3 {
        Mat3::from_cols(self.across, self.along, self.across.cross(self.along))
    }
}

pub fn turned(turn: Vec3, side: usize) -> Quat {
    Quat::from_scaled_axis(if side == 1 { turn } else { turn * Vec3::new(1.0, -1.0, -1.0) })
}

impl Grip {
    pub fn seat(&self, side: usize, palm: Vec3) -> Mat4 {
        let (centre, axis) = if side == 1 { (self.centre, self.axis) } else { (mirror(self.centre), mirror(self.axis)) };
        let axis = axis.normalize();
        let out = (centre - palm).reject_from_normalized(axis).normalize();
        Mat4::from_rotation_translation(Quat::from_mat3(&Mat3::from_cols(out, axis, out.cross(axis))), centre)
    }
}
