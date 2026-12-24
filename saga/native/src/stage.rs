use crate::{asset::Asset, contact::smoothstep, loot::{FIRST, Held, Loot, Piece, SLOTS}, puppet::Mime, scene::{Draw, Op, Scene}, sigrid::Sigrid};
use anyhow::{Context, Result};
use glam::{EulerRot, Mat3, Mat4, Quat, Vec2, Vec3, Vec4};
use glow::HasContext;
use std::{collections::HashMap, path::Path};

pub const WIDE: i32 = 1280;
pub const HIGH: i32 = 720;
const KAPPA: f32 = 4.5 * std::f32::consts::PI / 180.0;
const GREEN: [f32; 4] = [0.0, 0.694, 0.251, 1.0];
const SPAN: f32 = 13.0;
const FALL: [(&str, f32, f32); 3] = [("gold", 0.42, 0.4), ("night", 0.22, 0.4), ("storm", 1.0, 1.0)];
const LOOT: [&str; SLOTS] = ["loot0", "loot1", "loot2", "loot3", "loot4"];
const TEXELS: i32 = 20;
const SHOWN: f32 = 0.55;
const CAST: f32 = 0.25;

#[derive(Clone, Copy, PartialEq)]
pub struct Framing {
    pub zoom: f32,
    pub drop: f32,
}

pub struct Look {
    mime: Mime,
    framing: Framing,
    dt: f32,
    wind: Vec3,
    head: Mat4,
    bones: Vec<Mat4>,
    held: Vec<Held>,
    points: Vec<Vec3>,
    normals: Vec<Vec3>,
    folds: Vec<Vec2>,
    rim: Vec<Vec3>,
    rim_normals: Vec<Vec3>,
}

impl Look {
    pub fn new(sigrid: &Sigrid, held: Vec<Held>, mime: Mime, framing: Framing, dt: f32) -> Self {
        let sheet = &sigrid.cape.sheet;
        let mut bones: Vec<Mat4> = sigrid.matrices().collect();
        bones.resize((TEXELS * TEXELS / 4) as usize, Mat4::IDENTITY);
        bones[FIRST..].iter_mut().zip(&held).for_each(|(bone, held)| *bone = held.at);
        Self { held, mime, framing, dt, wind: sigrid.wind.base, head: sigrid.head(), bones, points: sheet.points.clone(), normals: sheet.normals.clone(), folds: sheet.folds.clone(), rim: sheet.rim.clone(), rim_normals: sheet.rim_normals.clone() }
    }
}

pub fn gust(mood: usize) -> f32 {
    FALL[mood % FALL.len()].2
}

struct Snow {
    seeds: Vec<[f32; 4]>,
    at: Vec<[f32; 4]>,
    look: Vec<[f32; 4]>,
}

pub struct Stage {
    pub gl: glow::Context,
    scene: Scene,
    loot: HashMap<String, Piece>,
    eyes: [Vec4; 2],
    bones: glow::Texture,
    buffers: HashMap<(&'static str, &'static str), glow::Buffer>,
    projection: Vec<f32>,
    snow: Snow,
    camera: Vec3,
    view: Mat4,
    time: f32,
    pub mood: usize,
    pub green: bool,
}

fn bytes<T: Copy>(list: &[T]) -> &[u8] {
    unsafe { std::slice::from_raw_parts(list.as_ptr().cast(), std::mem::size_of_val(list)) }
}

fn draws(ops: &[Op]) -> impl Iterator<Item = &Draw> {
    ops.iter().filter_map(|op| match op { Op::Draw(draw) => Some(&**draw), _ => None })
}

impl Stage {
    pub fn new(gl: glow::Context, asset: &Asset, folder: &Path) -> Result<Self> {
        let loot = Loot::load(folder)?;
        let scene = Scene::load(&gl, folder, &loot)?;
        let list = || draws(&scene.moods[0].1);
        let find = |what: &str| list().filter(|d| d.what == what).last().with_context(|| format!("no draw {what}"));
        let uniform = |what: &str, name: &str| -> Result<Vec<f32>> { Ok(find(what)?.uniforms.iter().find(|u| u.name == name).with_context(|| format!("no uniform {name}"))?.value.clone()) };
        let mut buffers = HashMap::new();
        for (what, name) in [("cape0", "position"), ("cape0", "normal"), ("cape0", "fold"), ("cape2", "position"), ("cape2", "normal"), ("snow", "at"), ("snow", "look")] {
            buffers.insert((what, name), *find(what)?.buffers.get(name).with_context(|| format!("no buffer {name}"))?);
        }
        let mut luck = 0x9E37_79B9_7F4A_7C15u64;
        let mut random = || { luck ^= luck << 13; luck ^= luck >> 7; luck ^= luck << 17; (luck >> 40) as f32 / (1u64 << 24) as f32 };
        let count = find("snow")?.instances as usize;
        let snow = Snow { seeds: (0..count).map(|_| std::array::from_fn(|_| random())).collect(), at: vec![[0.0; 4]; count], look: vec![[1.0; 4]; count] };
        let mut stage = Self {
            eyes: asset.eyes.map(Vec4::from_array),
            bones: *scene.textures.get("boneTexture").context("no bone texture")?,
            projection: uniform("eye0", "projectionMatrix")?,
            camera: Vec3::from_slice(&uniform("eye0", "cameraPosition")?),
            view: Mat4::from_cols_slice(&uniform("eye0", "viewMatrix")?),
            buffers,
            snow,
            time: 0.0,
            mood: 0,
            green: false,
            scene,
            loot: loot.pieces().clone(),
            gl,
        };
        stage.detail(SHOWN, CAST);
        Ok(stage)
    }

    pub fn detail(&mut self, shown: f32, cast: f32) {
        for op in self.scene.moods.iter_mut().flat_map(|(_, ops)| ops) {
            if let Op::Draw(draw) = op && matches!(draw.what.as_str(), "hair" | "fur") {
                draw.thin(shown, cast);
            }
        }
    }

    pub fn moods(&self) -> impl Iterator<Item = &str> {
        self.scene.moods.iter().map(|(name, _)| name.as_str())
    }

    fn fill<T: Copy>(&self, what: &'static str, name: &'static str, list: &[T]) {
        unsafe {
            self.gl.bind_buffer(glow::ARRAY_BUFFER, Some(self.buffers[&(what, name)]));
            self.gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, bytes(list), glow::STREAM_DRAW);
        }
    }

    fn drift(&mut self, wind: Vec3) {
        let (t, camera) = (self.time, self.camera);
        let active = (self.snow.seeds.len() as f32 * FALL[self.mood].1) as usize;
        let wrap = |v: f32, c: f32| c + ((v - c) / SPAN + 0.5).rem_euclid(1.0) * SPAN - SPAN / 2.0;
        for (i, ((seed, at), look)) in self.snow.seeds.iter().zip(&mut self.snow.at).zip(&mut self.snow.look).enumerate() {
            let n = i as f32;
            let place = Vec3::new(
                wrap(seed[0] * SPAN + wind.x * t * 0.8 + 0.28 * (t * 1.3 + n).sin(), camera.x),
                wrap(seed[1] * SPAN - (0.65 + 0.5 * seed[3]) * t, camera.y),
                wrap(seed[2] * SPAN + wind.z * t * 0.8 + 0.28 * (t * 1.1 + n * 1.7).cos(), camera.z),
            );
            let far = place.distance(camera);
            *at = [place.x, place.y, place.z, if i < active { 0.0030 + 0.0042 * seed[3] } else { 0.0 }];
            look[3] = 0.9 * smoothstep(far, 0.55, 1.4) * (1.0 - smoothstep(far, 5.2, 6.5));
        }
    }

    pub fn draw(&mut self, look: &Look) {
        let Look { mime, framing, dt, wind, head, bones, held, .. } = look;
        self.time += dt;
        self.drift(*wind);
        self.fill("cape0", "position", &look.points);
        self.fill("cape0", "normal", &look.normals);
        self.fill("cape0", "fold", &look.folds);
        self.fill("cape2", "position", &look.rim);
        self.fill("cape2", "normal", &look.rim_normals);
        self.fill("snow", "at", &self.snow.at);
        self.fill("snow", "look", &self.snow.look);
        unsafe {
            self.gl.active_texture(glow::TEXTURE0);
            self.gl.bind_texture(glow::TEXTURE_2D, Some(self.bones));
            self.gl.tex_sub_image_2d(glow::TEXTURE_2D, 0, 0, 0, TEXELS, TEXELS, glow::RGBA, glow::FLOAT, glow::PixelUnpackData::Slice(Some(bytes(bones))));
        }
        let eyes: [Mat4; 2] = std::array::from_fn(|k| {
            let [yaw, pitch] = mime.eyes[k];
            let eye = self.eyes[k];
            let turn = Quat::from_euler(EulerRot::YXZ, yaw + eye.x.signum() * KAPPA, -pitch, 0.0);
            *head * Mat4::from_scale_rotation_translation(Vec3::splat(mime.scales[k]), turn, eye.truncate())
        });
        let mut projection = Mat4::from_cols_slice(&self.projection);
        let shift = framing.drop * (framing.zoom - 1.0);
        projection = Mat4::from_translation(Vec3::new(0.0, shift, 0.0)) * Mat4::from_scale(Vec3::new(framing.zoom, framing.zoom, 1.0)) * projection;
        let part = 1.0 / framing.zoom;
        let crop = [(1.0 - part) / 2.0, (1.0 - part - shift * part) / 2.0, part, part];
        let key = if self.green { GREEN } else { [0.0; 4] };
        for op in &mut self.scene.moods[self.mood].1 {
            let Op::Draw(draw) = op else { continue };
            if let Some(slot) = (0..SLOTS).find(|slot| draw.what == LOOT[*slot]) {
                let (first, count) = held.get(slot).map_or((0, 0), |held| (self.loot[&held.name].first, self.loot[&held.name].count));
                draw.choose(first, count);
            }
            let eye = match draw.what.as_str() { "eye0" => Some(0), "eye1" => Some(1), _ => None };
            for uniform in &mut draw.uniforms {
                let value = &mut uniform.value;
                match (uniform.name.as_str(), eye) {
                    ("morphs", _) => value.copy_from_slice(&mime.morphs),
                    ("sides", _) => value.copy_from_slice(mime.sides.as_flattened()),
                    ("time", _) => value[0] = self.time,
                    ("key", _) => value.copy_from_slice(&key),
                    ("crop", _) => value.copy_from_slice(&crop),
                    ("projectionMatrix", _) if *value == self.projection || draw.zoomed => {
                        draw.zoomed = true;
                        value.copy_from_slice(&projection.to_cols_array());
                    }
                    ("modelMatrix", Some(k)) => value.copy_from_slice(&eyes[k].to_cols_array()),
                    ("modelViewMatrix", Some(k)) => value.copy_from_slice(&(self.view * eyes[k]).to_cols_array()),
                    ("normalMatrix", Some(k)) => value.copy_from_slice(&Mat3::from_mat4(self.view * eyes[k]).inverse().transpose().to_cols_array()),
                    _ => {}
                }
            }
        }
        self.scene.draw(&self.gl, self.mood);
    }

    fn read(&self, from: glow::Framebuffer, wide: i32, pixels: &mut [u8]) {
        unsafe {
            self.gl.bind_framebuffer(glow::FRAMEBUFFER, Some(from));
            self.gl.read_pixels(0, 0, wide, HIGH, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelPackData::Slice(Some(pixels)));
        }
    }

    pub fn packed(&self, pixels: &mut [u8]) {
        self.read(self.scene.packed, WIDE / 2, pixels);
    }

    pub fn picture(&self, pixels: &mut [u8]) {
        self.read(self.scene.picture, WIDE, pixels);
    }
}
