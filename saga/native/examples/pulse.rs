use anyhow::Result;
use sigrid::{body, face, hands, net::{Engine, Image}, watch::Watch};
use std::{path::Path, sync::Arc, time::Instant};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (from, count): (usize, usize) = (args[1].parse()?, args[2].parse()?);
    let engine = Engine::new(Path::new("work/models/weights"), args.len() < 4)?;
    let (mut face, mut body, mut finder, mut hand) = (face::Watcher::new(&engine)?, body::Watcher::new(&engine)?, hands::Finder::new(&engine)?, hands::Watcher::new(&engine)?);
    let mut spent: [Vec<f32>; 5] = Default::default();
    let mut last = String::new();
    for k in from..from + count {
        let file = std::fs::read(format!("work/me/frames/{k:05}.jpg"))?;
        let mut lap = Instant::now();
        let mut note = |slot: usize| {
            spent[slot].push(lap.elapsed().as_secs_f32() * 1e3);
            lap = Instant::now();
        };
        let image = Image { pixels: JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow::anyhow!("{e:?}"))?, wide: 1280, high: 720 };
        note(0);
        let marks = face.see(&image)?;
        note(1);
        let trunk = body.see(&image)?;
        note(2);
        let found = finder.see(&image)?;
        note(3);
        hand.offer(found, None);
        let both = hand.see(&image, None)?;
        note(4);
        last = format!("nose {:?}, yaw {:.4}, wrist {:.4}, palms {:?}", marks.map(|m| m.at[1]), trunk.yaw, trunk.wrists[0], both.map(|h| h.map(|h| (h.flat[0], h.depth))));
    }
    for (name, list) in ["jpeg", "face", "body", "palms", "hands"].iter().zip(&mut spent) {
        list.sort_by(f32::total_cmp);
        println!("{name}: median {:.1} ms, worst tenth {:.1} ms", list[list.len() / 2], list[list.len() * 9 / 10]);
    }
    println!("{last}");
    drop((face, body, finder, hand));
    let mut watch = Watch::new(&engine)?;
    let mut list = vec![];
    for k in from..from + count {
        let file = std::fs::read(format!("work/me/frames/{k:05}.jpg"))?;
        let image = Arc::new(Image { pixels: JpegDecoder::new(ZCursor::new(&file)).decode().map_err(|e| anyhow::anyhow!("{e:?}"))?, wide: 1280, high: 720 });
        let start = Instant::now();
        watch.see(&image)?;
        list.push(start.elapsed().as_secs_f32() * 1e3);
    }
    list.sort_by(f32::total_cmp);
    println!("together: median {:.1} ms, worst tenth {:.1} ms", list[list.len() / 2], list[list.len() * 9 / 10]);
    Ok(())
}
