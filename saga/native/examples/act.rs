use anyhow::{Result, anyhow, bail};
use sigrid::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, screen, stage::{HIGH, Look, Stage, WIDE}, take};
use std::{io::Write, path::Path};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

const WARM: f64 = 6.0;

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let [_, folder, person, out, times @ ..] = &args[..] else { bail!("act TAKE PERSON OUT TIME… | FROM-TO") };
    let span = times.first().and_then(|t| t.split_once('-')).map(|(from, to)| Ok::<_, anyhow::Error>((from.parse::<f64>()?, to.parse::<f64>()?))).transpose()?;
    let times: Vec<f64> = if span.is_some() { vec![] } else { times.iter().map(|t| t.parse()).collect::<Result<_, _>>()? };
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new(person))?;
    let mut double = Double::new(&asset, anatomy, person, &Engine::new(Path::new("work/models/weights"), false)?)?;
    let mut stage = Stage::new(screen::open()?, &asset, &assets.join("mask"))?;
    let mut file = std::fs::File::create(out)?;
    let mut pixels = vec![0; (WIDE * HIGH * 4) as usize];
    let (mut last, mut shown) = (f64::MIN, 0);
    let moments = take::moments(Path::new(folder))?;
    let lesson = take::lesson(&moments);
    for moment in moments {
        let (from, to) = span.unwrap_or_else(|| times.get(shown).map_or((f64::MAX, f64::MAX), |&t| (t, t)));
        let asked = moment.at >= from - WARM && moment.at <= to + WARM;
        if !asked && moment.at > lesson {
            continue;
        }
        let picture = moment.picture()?;
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&picture)).decode().map_err(|e| anyhow!("{e:?}"))?, wide: WIDE as usize, high: HIGH as usize };
        let step = ((moment.at - last) as f32).clamp(0.005, 0.1);
        last = moment.at;
        double.follow(&moment.sight, &image, step)?;
        if !asked {
            continue;
        }
        let mime = double.live(step);
        let look = Look::new(&double.sigrid, double.held(), mime, double.framing(), step);
        if moment.at >= from && (span.is_none() || moment.at < to) {
            stage.draw(&look);
            stage.picture(&mut pixels);
            for row in 0..HIGH as usize {
                file.write_all(&image.pixels[row * WIDE as usize * 3..(row + 1) * WIDE as usize * 3])?;
                let line = &pixels[(HIGH as usize - 1 - row) * WIDE as usize * 4..][..WIDE as usize * 4];
                file.write_all(&line.chunks_exact(4).flat_map(|p| [p[0], p[1], p[2]]).collect::<Vec<_>>())?;
            }
            shown += 1;
        }
    }
    Ok(())
}
