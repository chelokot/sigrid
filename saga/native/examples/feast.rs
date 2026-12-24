use anyhow::{Context, Result, bail};
use glam::{Mat3, Vec3};
use sigrid::{arms::{Hold, Reach}, asset::Asset, loot::{Held, THINGS}, mimic::Mimic, puppet::Puppet, screen, sigrid::Sigrid, stage::{Framing, HIGH, Look, Stage, WIDE}};
use std::{io::Write, path::Path};

const SPOT: [f32; 3] = [1.5, -3.0, 0.62];

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let [_, out, shots @ ..] = &args[..] else { bail!("feast OUT PIECE,SIDE,TILT,TURN,SIP,X,Y,Z,ZOOM[,PIECES] …") };
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let mut stage = Stage::new(screen::open()?, &asset, &assets.join("mask"))?;
    let mut file = std::fs::File::create(out)?;
    let mut pixels = vec![0; (WIDE * HIGH * 4) as usize];
    for shot in shots {
        let words: Vec<&str> = shot.split(',').collect();
        let [tilt, turn, sip, x, y, z, zoom] = std::array::from_fn(|k| words[k + 2].parse::<f32>().unwrap());
        let (piece, side) = (THINGS.iter().position(|name| name.starts_with(words[0])).context("no such piece")?, words[1].parse::<usize>()?);
        let mut puppet = Puppet::new(&asset.shapes, Mimic::load(&assets.join("mask"), &asset.shapes)?);
        let mut sigrid = Sigrid::new(&asset)?;
        sigrid.stance.soothe();
        sigrid.lift = 0.0071;
        sigrid.settle(SPOT[0], SPOT[1], SPOT[2]);
        let way = [-1.0, 1.0][side];
        let held = Mat3::from_rotation_x(-tilt) * Mat3::from_rotation_y(-way * turn) * Mat3::from_diagonal(Vec3::new(way, 1.0, way));
        for step in 0..60 {
            let mut mime = puppet.update(1.0 / 30.0);
            mime.pose.scene = SPOT[2];
            mime.pose.reaches[side] = Reach::holding(Vec3::new(x, y, z), sigrid.gripping(side, held), Hold { piece, share: 1.0, sip });
            sigrid.update(1.0 / 30.0, &mime.pose);
            if step == 59 {
                let at = sigrid.held(side, piece);
                let names = words.get(9).map_or_else(|| vec![THINGS[piece]], |names| names.split('+').collect());
                let loot = names.into_iter().map(|name| Held { name: name.into(), at }).collect();
                stage.draw(&Look::new(&sigrid, loot, mime, Framing { zoom, drop: -0.30 }, 0.033));
                stage.picture(&mut pixels);
                eprintln!("{shot}: head, trunk, hands {:.1?} mm, clear {}", sigrid.closest().map(|g| g * 1000.0), sigrid.clear);
            }
        }
        for row in (0..HIGH as usize).rev() {
            file.write_all(&pixels[row * WIDE as usize * 4..][..WIDE as usize * 4].chunks_exact(4).flat_map(|p| [p[0], p[1], p[2]]).collect::<Vec<_>>())?;
        }
    }
    Ok(())
}
