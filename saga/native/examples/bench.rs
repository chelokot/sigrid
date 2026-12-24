use anyhow::Result;
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, take};
use std::{path::Path, time::Instant};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (from, to): (f64, f64) = (args[2].parse()?, args[3].parse()?);
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new("work/track/person.bin"))?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    let mut spent = vec![];
    for moment in take::moments(Path::new(&args[1]))?.iter().filter(|m| m.at >= from && m.at < to) {
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&moment.picture()?)).decode().unwrap(), wide: 1280, high: 720 };
        double.follow(&moment.sight, &image, 0.06)?;
        let clock = Instant::now();
        double.live(0.06);
        spent.push(clock.elapsed().as_secs_f64() * 1e3);
    }
    spent.sort_by(f64::total_cmp);
    println!("live p50 {:.2} p90 {:.2} p95 {:.2} p99 {:.2} max {:.2} ms", spent[spent.len() / 2], spent[spent.len() * 9 / 10], spent[spent.len() * 95 / 100], spent[spent.len() * 99 / 100], spent[spent.len() - 1]);
    Ok(())
}
