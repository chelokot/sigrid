use anyhow::{Result, anyhow};
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, stage::{HIGH, WIDE}, take};
use std::{io::Write, path::Path};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new(&args[2]))?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3])?);
    let mut last = f64::MIN;
    for moment in take::moments(Path::new(&args[1]))? {
        let picture = moment.picture()?;
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&picture)).decode().map_err(|e| anyhow!("{e:?}"))?, wide: WIDE as usize, high: HIGH as usize };
        let step = ((moment.at - last) as f32).clamp(0.005, 0.1);
        last = moment.at;
        double.follow(&moment.sight, &image, step)?;
        let mut row = vec![moment.at as f32, f32::from(u8::from(moment.sight.marks.is_some()))];
        let turn = double.reader.facing();
        row.extend(turn.to_cols_array().map(|v| v as f32));
        row.extend(double.reader.eyes(&double.person).unwrap_or_default().to_array().map(|v| v as f32));
        row.extend(double.reader.place.unwrap_or_default().to_array().map(|v| v as f32));
        row.extend(double.reader.gaze.as_flattened().iter().map(|&g| g as f32));
        row.extend(double.puppet.opened);
        row.extend(double.reader.weights.map(|w| w as f32));
        match &moment.sight.marks {
            Some(marks) => {
                row.extend(marks.at.iter().flat_map(|p| [p.x as f32, p.y as f32]));
                row.extend(marks.blur.iter().map(|&b| b as f32));
            }
            None => row.extend([0.0; 729 * 3]),
        }
        for hand in &moment.sight.hands {
            match hand {
                Some(hand) => {
                    row.extend([hand.sure, hand.depth]);
                    row.extend(hand.flat.iter().flat_map(|p| p.to_array()));
                    row.extend(hand.solid.iter().flat_map(|p| p.to_array()));
                }
                None => row.extend([0.0; 2 + 21 * 5]),
            }
        }
        for value in row {
            out.write_all(&value.to_le_bytes())?;
        }
    }
    Ok(())
}
