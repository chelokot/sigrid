use anyhow::{Result, anyhow, bail};
use sigrid::{net::{Engine, Image}, take, watch::Watch};
use std::{io::{BufWriter, Write}, path::Path, sync::Arc, time::Instant};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let [_, folder, out, from, to] = &args[..] else { bail!("track TAKE OUT FROM TO") };
    let (from, to): (f64, f64) = (from.parse()?, to.parse()?);
    let mut watch = Watch::new(&Engine::new(Path::new("work/models/weights"), true)?)?;
    let mut sights = BufWriter::new(std::fs::File::create(out)?);
    let mut spent = vec![];
    for moment in take::moments(Path::new(folder))?.iter().filter(|m| m.at >= from && m.at < to) {
        let pixels = JpegDecoder::new(ZCursor::new(&moment.picture()?)).decode().map_err(|e| anyhow!("{e:?}"))?;
        let clock = Instant::now();
        let sight = bincode::serialize(&watch.see(&Arc::new(Image { pixels, wide: 1280, high: 720 }))?)?;
        spent.push(clock.elapsed().as_secs_f64() * 1e3);
        sights.write_all(&moment.id.to_le_bytes())?;
        sights.write_all(&moment.at.to_le_bytes())?;
        sights.write_all(&(sight.len() as u32).to_le_bytes())?;
        sights.write_all(&sight)?;
    }
    spent.sort_by(f64::total_cmp);
    println!("{} frames, p50 {:.1} p95 {:.1} ms", spent.len(), spent[spent.len() / 2], spent[spent.len() * 95 / 100]);
    Ok(())
}
