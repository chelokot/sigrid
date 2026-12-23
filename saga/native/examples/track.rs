use anyhow::{Result, anyhow};
use sigrid::{net::{Engine, Image}, watch::{Sight, Watch}};
use std::{io::BufWriter, path::Path, time::Instant};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (from, to): (usize, usize) = (args[1].parse()?, args[2].parse()?);
    let engine = Engine::new(Path::new("work/models/weights"), args.len() < 5)?;
    let mut watch = Watch::new(&engine)?;
    let mut sights: Vec<Sight> = vec![];
    let mut spent = vec![];
    for k in from..to {
        let file = std::fs::read(format!("work/me/frames/{k:05}.jpg"))?;
        let pixels = JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow!("{e:?}"))?;
        let clock = Instant::now();
        sights.push(watch.see(&std::sync::Arc::new(Image { pixels, wide: 1280, high: 720 }))?);
        spent.push(clock.elapsed().as_secs_f64() * 1e3);
    }
    spent.sort_by(f64::total_cmp);
    println!("{from}..{to} p50 {:.1} p95 {:.1} ms", spent[spent.len() / 2], spent[spent.len() * 95 / 100]);
    Ok(bincode::serialize_into(BufWriter::new(std::fs::File::create(&args[3])?), &sights)?)
}
