use anyhow::Result;
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, watch::Sight};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};
use std::{io::BufReader, path::Path, time::Instant};

fn frame(k: usize) -> Result<Image> {
    let file = std::fs::read(format!("work/me/frames/{k:05}.jpg"))?;
    Ok(Image { pixels: JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow::anyhow!("{e:?}"))?, wide: 1280, high: 720 })
}

fn main() -> Result<()> {
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let step: f32 = std::env::args().nth(1).unwrap().parse()?;
    let files: Vec<String> = std::env::args().skip(2).collect();
    std::thread::scope(|scope| {
        for job in &files {
            let asset = &asset;
            scope.spawn(move || -> Result<()> {
                let (file, base) = job.split_once(':').unwrap();
                let base: usize = base.parse()?;
                let anatomy = Anatomy::load(&assets.join("mask"))?;
                let person = Person::load(&anatomy, Path::new("work/track/person.bin"))?;
                let mut double = Double::new(asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
                let sights: Vec<Sight> = bincode::deserialize_from(BufReader::new(std::fs::File::open(file)?))?;
                let (mut worst, mut deep, start) = ([f32::MAX; 3], vec![], Instant::now());
                for (k, sight) in sights.iter().enumerate() {
                    double.follow(sight, &frame(base + k)?, step)?;
                    let mime = double.live(step);
                    let gaps = double.sigrid.closest().map(|gap| gap * 1000.0);
                    worst.iter_mut().zip(gaps).for_each(|(w, g)| *w = w.min(g));
                    if gaps.iter().any(|&gap| gap < -1.0) {
                        deep.push(format!("{k}:{:.0?} {:.1?}", gaps, mime.pose.reaches.map(|r| r.share)));
                    }
                }
                println!("{file}: {} frames, {:.1} ms each; hands to head, trunk, each other {worst:.1?} mm; {} deep {}", sights.len(), start.elapsed().as_secs_f64() * 1e3 / sights.len() as f64, deep.len(), deep.iter().step_by(deep.len() / 40 + 1).cloned().collect::<Vec<_>>().join(" | "));
                Ok(())
            });
        }
    });
    Ok(())
}
