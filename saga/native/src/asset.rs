use anyhow::{Context, Result};
use glam::Mat4;
use memmap2::Mmap;
use serde::Deserialize;
use std::{collections::HashMap, fs::File, path::{Path, PathBuf}};

#[derive(Deserialize)]
struct Entry {
    offset: usize,
    shape: Vec<usize>,
}

#[derive(Deserialize)]
pub struct BoneRecord {
    pub name: String,
    pub parent: Option<String>,
    pub matrix: [[f32; 4]; 4],
    pub length: f32,
}

#[derive(Deserialize)]
pub struct Clip {
    pub duration: f32,
    pub frames: usize,
}

#[derive(Deserialize)]
struct Manifest {
    arrays: HashMap<String, Entry>,
    bones: Vec<BoneRecord>,
    moving: Vec<String>,
    clips: HashMap<String, Clip>,
    shapes: Vec<String>,
    eyes: [[f32; 4]; 2],
}

#[derive(Deserialize)]
pub struct Faces {
    pub rate: f32,
    pub takes: HashMap<String, HashMap<String, Vec<f32>>>,
    pub habits: HashMap<String, HashMap<String, f32>>,
}

pub struct Asset {
    pub folder: PathBuf,
    arrays: HashMap<String, Entry>,
    bytes: Mmap,
    pub bones: Vec<BoneRecord>,
    pub moving: Vec<String>,
    pub clips: HashMap<String, Clip>,
    pub shapes: Vec<String>,
    pub eyes: [[f32; 4]; 2],
    pub faces: Faces,
}

impl Asset {
    pub fn load(folder: &Path) -> Result<Self> {
        let manifest: Manifest = serde_json::from_reader(std::io::BufReader::new(File::open(folder.join("sigrid.json"))?))?;
        let faces = serde_json::from_reader(std::io::BufReader::new(File::open(folder.join("faces.json"))?))?;
        let bytes = unsafe { Mmap::map(&File::open(folder.join("sigrid.bin"))?)? };
        let Manifest { arrays, bones, moving, clips, shapes, eyes } = manifest;
        Ok(Self { folder: folder.into(), arrays, bytes, bones, moving, clips, shapes, eyes, faces })
    }

    pub fn span(&self, name: &str, size: usize) -> Result<&[u8]> {
        let entry = self.arrays.get(name).with_context(|| format!("no array {name}"))?;
        Ok(&self.bytes[entry.offset..entry.offset + entry.shape.iter().product::<usize>() * size])
    }

    pub fn shape(&self, name: &str) -> &[usize] {
        &self.arrays[name].shape
    }

    pub fn floats(&self, name: &str) -> Result<Vec<f32>> {
        Ok(self.span(name, 4)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect())
    }

    pub fn triples(&self, name: &str) -> Result<Vec<glam::Vec3>> {
        Ok(self.floats(name)?.chunks_exact(3).map(glam::Vec3::from_slice).collect())
    }

    pub fn bytes(&self, name: &str) -> Result<&[u8]> {
        self.span(name, 1)
    }
}

pub fn upright(matrix: &[[f32; 4]; 4]) -> Mat4 {
    let [x, y, z, w] = *matrix;
    Mat4::from_cols_array_2d(&[x, z, y.map(|v| -v), w]).transpose()
}
