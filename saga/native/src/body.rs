use crate::{face::{CENTRE, FOCAL, Marks}, net::{Crop, Engine, Image, Net}};
use anyhow::Result;
use glam::{Vec2, Vec3};
use ort::value::TensorRef;
use serde::{Deserialize, Serialize};

const SIDE: usize = 288;
const AREA: ([f32; 2], f32) = ([650.0, 650.0], 970.0);
const JOINTS: usize = 70;
const FACE: f32 = 0.34;
const NECK: f32 = 0.22;
const CLOSE: f32 = 0.25;

#[derive(Serialize, Deserialize)]
pub struct Body {
    pub yaw: f32,
    pub elbows: [Vec3; 2],
    pub wrists: [Vec3; 2],
    pub shoulders: [Vec3; 2],
}

pub struct Aim {
    pub wrists: [Vec2; 2],
    pub face: f32,
}

impl Body {
    pub fn aim(&self, marks: &Marks) -> Aim {
        let [low, high] = marks.span().map(|p| p.as_vec2());
        let (face, scale) = ((low + high) / 2.0, (high.y - low.y) / FACE);
        let neck = (self.shoulders[0] + self.shoulders[1]) / 2.0;
        let wrists = self.wrists.map(|wrist| {
            let off = wrist - neck + Vec3::Y * NECK;
            face + off.truncate() * scale / (1.0 + off.z * scale / FOCAL as f32).max(CLOSE)
        });
        Aim { wrists, face: high.y - low.y }
    }
}

pub struct Watcher {
    pose: Net,
    joints: Net,
    pixels: Vec<u8>,
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { pose: engine.open("instanthmr-medium-fit1.onnx", &["mhr_params", "shape_params"])?, joints: engine.open("mhr-body.onnx", &["joints_3d"])?, pixels: vec![0; SIDE * SIDE * 3] })
    }

    pub fn see(&mut self, image: &Image) -> Result<Body> {
        let (centre, extent) = AREA;
        let crop = Crop::around(centre, extent, SIDE);
        crop.cut(image, [SIDE, SIDE], 0, &mut self.pixels);
        let focal = FOCAL as f32;
        let middle = CENTRE.as_vec2();
        let view = [((centre[0] - middle.x) / focal).atan(), ((centre[1] - middle.y) / focal).atan(), extent / focal];
        let area = [crop.shift[0], crop.shift[1], extent, extent];
        let lens = [focal, middle.x, middle.y];
        let found = self.pose.run(&[
            ("image", TensorRef::from_array_view(([1, SIDE, SIDE, 3], &self.pixels[..]))?.upcast_ref()),
            ("cliff_cond", TensorRef::from_array_view(([1, 3], &view[..]))?.upcast_ref()),
            ("crop_box", TensorRef::from_array_view(([1, 4], &area[..]))?.upcast_ref()),
            ("cam", TensorRef::from_array_view(([1, 3], &lens[..]))?.upcast_ref()),
        ])?;
        let solid = self.joints.run(&[
            ("mhr_params", TensorRef::from_array_view(([1, found[0].len()], &found[0][..]))?.upcast_ref()),
            ("shape_params", TensorRef::from_array_view(([1, found[1].len()], &found[1][..]))?.upcast_ref()),
        ])?;
        let points: Vec<Vec3> = solid[0].chunks_exact(3).map(Vec3::from_slice).collect();
        debug_assert_eq!(points.len(), JOINTS);
        let up = (points[5] + points[6] - points[9] - points[10]) / 2.0;
        let ahead = (points[5] - points[6]).cross(up);
        Ok(Body { yaw: ahead.x.atan2(-ahead.z), shoulders: [points[5], points[6]], elbows: [points[7], points[8]], wrists: [points[62], points[41]] })
    }
}
