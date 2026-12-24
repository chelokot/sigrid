use anyhow::Result;
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, watch::Sight};
use std::{io::{BufReader, Write}, path::Path};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (base, step): (usize, f32) = (args[2].parse()?, args[3].parse()?);
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new("work/track/person.bin"))?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    let sights: Vec<Sight> = bincode::deserialize_from(BufReader::new(std::fs::File::open(&args[1])?))?;
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[4])?);
    let bones = ["head", "spine_03", "hand_l", "hand_r", "thumb_03_l", "index_03_l", "middle_03_l", "ring_03_l", "pinky_03_l", "thumb_03_r", "index_03_r", "middle_03_r", "ring_03_r", "pinky_03_r"].map(|name| double.sigrid.skeleton.id(name));
    let (skip, most): (usize, usize) = (args[5].parse()?, args[6].parse()?);
    for (k, sight) in sights.iter().enumerate().skip(skip).take(most) {
        let file = std::fs::read(format!("work/me/frames/{:05}.jpg", base + k))?;
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow::anyhow!("{e:?}"))?, wide: 1280, high: 720 };
        double.follow(sight, &image, step)?;
        let mime = double.live(step);
        let pose = &mime.pose;
        let mut row = vec![pose.sway, pose.nod, pose.lean, pose.aside, pose.ahead, mime.yaw, double.framing().zoom, mime.eyes[0][0], mime.eyes[0][1], pose.reaches[0].share, pose.reaches[1].share];
        row.extend(bones.iter().flat_map(|&b| double.sigrid.skeleton.bones[b].world.to_cols_array()));
        row.extend(double.reader.weights.iter().map(|&w| w as f32));
        row.extend(double.reader.gaze.as_flattened().iter().map(|&g| g as f32));
        row.push(sight.marks.as_ref().map_or(1.0, |marks| marks.haze()));
        row.extend(double.sigrid.closest());
        row.extend(double.sigrid.fingers());
        row.push(f32::from(u8::from(double.sigrid.clear)));
        row.extend(mime.place.to_array());
        row.extend(mime.sides.as_flattened());
        for value in row {
            out.write_all(&value.to_le_bytes())?;
        }
    }
    println!("{} {}", sights.len(), asset.shapes.join(","));
    Ok(())
}
