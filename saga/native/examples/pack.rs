use anyhow::Result;
use sigrid::{asset::Asset, take::Recorder, watch::Sight};
use std::{io::BufReader, path::Path, time::Duration};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (base, step): (usize, f64) = (args[2].parse()?, args[3].parse()?);
    let sights: Vec<Sight> = bincode::deserialize_from(BufReader::new(std::fs::File::open(&args[1])?))?;
    let (recorder, take) = Recorder::start(Path::new("work/takes"), &args[4], &Asset::load(Path::new("assets"))?.shapes)?;
    for (k, sight) in sights.iter().enumerate() {
        let at = Some(k as f64 * step);
        recorder.frame(k as u32, at, &std::fs::read(format!("work/me/frames/{:05}.jpg", base + k))?);
        recorder.sight(k as u32, at, sight)?;
        std::thread::sleep(Duration::from_millis(2));
    }
    drop(recorder);
    println!("{} {}", sights.len(), take.finish()?.display());
    Ok(())
}
