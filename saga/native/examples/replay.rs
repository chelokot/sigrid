use anyhow::{Result, anyhow};
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, take, verdict::Signs};
use std::{io::{BufWriter, Write}, path::Path, time::Instant};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (folder, person, out) = (Path::new(&args[1]), Path::new(&args[2]), Path::new(&args[3]));
    let (from, to): (f64, f64) = (args.get(4).map_or(Ok(0.0), |v| v.parse())?, args.get(5).map_or(Ok(f64::MAX), |v| v.parse())?);
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, person)?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    std::fs::create_dir_all(out)?;
    std::fs::write(out.join("signs.txt"), take::names(&asset.shapes).join("\n"))?;
    let mut signs = BufWriter::new(std::fs::File::create(out.join("signs.bin"))?);
    let mut last = None;
    let (mut touch, mut gaps) = ((0, f32::MAX), [f32::MAX; 3]);
    let moments = take::moments(folder)?;
    let lesson = take::lesson(&moments);
    for (k, moment) in moments.iter().enumerate().filter(|(_, m)| m.at < lesson || m.at >= from && m.at < to) {
        let step = last.map_or(0.033, |last| (moment.at - last) as f32).clamp(0.005, 0.1);
        last = Some(moment.at);
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&moment.picture()?)).decode().map_err(|e| anyhow!("{e:?}"))?, wide: 1280, high: 720 };
        let start = Instant::now();
        double.follow(&moment.sight, &image, step)?;
        let followed = start.elapsed().as_secs_f32() * 1000.0;
        if moment.at < from || moment.at >= to {
            continue;
        }
        let start = Instant::now();
        let mime = double.live(step);
        let lived = start.elapsed().as_secs_f32() * 1000.0;
        let near = double.sigrid.closest();
        if near.iter().any(|&g| g < -0.001) {
            eprintln!("{:.2} {near:.3?} {:.2?} laced {:.2} {}", moment.at, mime.pose.reaches.map(|r| r.share), mime.pose.reaches[0].lace, double.sigrid.clear);
        }
        gaps.iter_mut().zip(near).for_each(|(least, gap)| *least = least.min(gap));
        touch = (touch.0 + usize::from(near.iter().any(|&g| g < -0.001)), touch.1.min(near[0]));
        for value in take::signs([moment.at as f32, k as f32, step, 0.0, 0.0, 0.0, followed, lived, 0.0, 0.0], &double, &mime, Some(&moment.sight)) {
            signs.write_all(&value.to_le_bytes())?;
        }
    }
    signs.flush()?;
    println!("{}руки к голове, телу, друг к другу: {:.1?} мм, входят в {} кадрах", Signs::load(out)?.report(), gaps.map(|g| g * 1000.0), touch.0);
    Ok(())
}
