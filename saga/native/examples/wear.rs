use anyhow::{Result, bail};
use sigrid::{asset::Asset, loot::Held, mimic::Mimic, puppet::Puppet, screen, sigrid::Sigrid, stage::{Framing, HIGH, Look, Stage, WIDE}};
use std::{io::Write, path::Path};

const SPOT: [f32; 3] = [1.5, -3.0, 0.62];

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let [_, out, shelf, shots @ ..] = &args[..] else { bail!("wear OUT SHELF NAME,SWAY,NOD,ZOOM,DROP …") };
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let mut stage = Stage::new(screen::open()?, &asset, Path::new(shelf))?;
    let mut file = std::fs::File::create(out)?;
    let mut pixels = vec![0; (WIDE * HIGH * 4) as usize];
    for shot in shots {
        let (name, numbers) = shot.split_once(',').unwrap();
        let [sway, nod, zoom, drop] = numbers.split(',').map(|word| word.parse::<f32>().unwrap()).collect::<Vec<_>>().try_into().unwrap();
        let mut puppet = Puppet::new(&asset.shapes, Mimic::load(&assets.join("mask"), &asset.shapes)?);
        let mut sigrid = Sigrid::new(&asset)?;
        sigrid.stance.soothe();
        sigrid.lift = 0.0071;
        sigrid.settle(SPOT[0], SPOT[1], SPOT[2]);
        for _ in 0..40 {
            let mut mime = puppet.update(1.0 / 30.0);
            (mime.pose.scene, mime.pose.sway, mime.pose.nod) = (SPOT[2], sway, nod);
            sigrid.update(1.0 / 30.0, &mime.pose);
            let loot = vec![Held { name: name.into(), at: sigrid.head() }];
            stage.draw(&Look::new(&sigrid, loot, mime, Framing { zoom, drop }, 0.033));
        }
        stage.picture(&mut pixels);
        for row in (0..HIGH as usize).rev() {
            file.write_all(&pixels[row * WIDE as usize * 4..][..WIDE as usize * 4].chunks_exact(4).flat_map(|p| [p[0], p[1], p[2]]).collect::<Vec<_>>())?;
        }
    }
    Ok(())
}
