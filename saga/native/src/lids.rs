use crate::{face::{FOCAL, CENTRE, Person, Reader}, net::{Engine, Image, Net}};
use anyhow::Result;
use glam::DVec2;
use ort::value::TensorRef;

const WIDE: usize = 48;
const HIGH: usize = 32;
const SPAN: f64 = 0.046;

pub struct Lids {
    net: Option<Net>,
    pixels: Vec<f32>,
}

impl Lids {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.personal("eyes.onnx", &["open"])?, pixels: vec![0.0; 2 * WIDE * HIGH] })
    }

    pub fn open(&mut self, image: &Image, reader: &Reader, person: &Person) -> Result<Option<[f32; 2]>> {
        let (Some(net), Some(sockets)) = (&mut self.net, reader.sockets(person)) else { return Ok(None) };
        for (side, (socket, pixels)) in sockets.into_iter().zip(self.pixels.chunks_exact_mut(WIDE * HIGH)).enumerate() {
            let step = FOCAL / socket.z * SPAN / WIDE as f64;
            let across = reader.turn.x_axis.truncate() * step * if side == 1 { -1.0 } else { 1.0 };
            let down = -reader.turn.y_axis.truncate() * step;
            let corner = socket.truncate() * FOCAL / socket.z + CENTRE - across * (WIDE / 2) as f64 - down * (HIGH / 2) as f64;
            for (k, pixel) in pixels.iter_mut().enumerate() {
                let at = corner + across * (k % WIDE) as f64 + down * (k / WIDE) as f64;
                *pixel = grey(image, at);
            }
        }
        let found = net.run(&[("eye", TensorRef::from_array_view(([2, 1, HIGH, WIDE], &self.pixels[..]))?.upcast_ref())])?;
        Ok(Some([found[0][0].max(0.0), found[0][1].max(0.0)]))
    }
}

fn grey(image: &Image, at: DVec2) -> f32 {
    let at = at.clamp(DVec2::ZERO, DVec2::new(image.wide as f64 - 1.001, image.high as f64 - 1.001));
    let (x, y, part) = (at.x as usize, at.y as usize, at.fract().as_vec2());
    let tone = |x: usize, y: usize| {
        let k = (y * image.wide + x) * 3;
        let [r, g, b] = [image.pixels[k], image.pixels[k + 1], image.pixels[k + 2]].map(f32::from);
        0.299 * r + 0.587 * g + 0.114 * b
    };
    let (above, below) = (tone(x, y) * (1.0 - part.x) + tone(x + 1, y) * part.x, tone(x, y + 1) * (1.0 - part.x) + tone(x + 1, y + 1) * part.x);
    above * (1.0 - part.y) + below * part.y
}
