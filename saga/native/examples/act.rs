use anyhow::Result;
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, screen, stage::{HIGH, Look, Stage, WIDE}, watch::Sight};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};
use std::{io::{BufReader, Write}, path::Path, time::Instant};

const WARM: usize = 14;

fn frame(k: usize) -> Result<Image> {
    let file = std::fs::read(format!("work/me/frames/{k:05}.jpg"))?;
    Ok(Image { pixels: JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow::anyhow!("{e:?}"))?, wide: 1280, high: 720 })
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new("work/track/person.bin"))?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    let mut stage = Stage::new(screen::open()?, &asset, &assets.join("mask"))?;
    if std::env::var("FULL").is_ok() {
        stage.detail(1.0, 1.0);
    }
    let keep: Vec<usize> = args[4..].iter().map(|k| k.parse()).collect::<Result<_, _>>()?;
    let sights: Vec<Sight> = bincode::deserialize_from(BufReader::new(std::fs::File::open(&args[1])?))?;
    let base: usize = args[3].parse()?;
    let mut out = std::fs::File::create(&args[2])?;
    let mut pixels = vec![0; (WIDE * HIGH * 4) as usize];
    let mut spent = [0.0; 3];
    for (k, sight) in sights.iter().enumerate() {
        let start = Instant::now();
        double.follow(sight, &frame(base + k)?, 0.06)?;
        let mid = Instant::now();
        if !keep.is_empty() && !keep.iter().any(|&n| n >= k && n < k + WARM) {
            continue;
        }
        let mime = double.live(0.06);
        spent[0] += (mid - start).as_secs_f64();
        spent[1] += mid.elapsed().as_secs_f64();
        if keep.contains(&k) || keep.is_empty() {
            let start = Instant::now();
            stage.draw(&Look::new(&double.sigrid, mime, double.framing(), 0.06));
            stage.picture(&mut pixels);
            spent[2] += start.elapsed().as_secs_f64();
            out.write_all(&pixels)?;
        }
    }
    println!("{} frames; fit {:.2} ms, live {:.2} ms, draw {:.2} ms", sights.len(), spent[0] * 1e3 / sights.len() as f64, spent[1] * 1e3 / sights.len() as f64, spent[2] * 1e3 / keep.len().max(1) as f64);
    Ok(())
}
