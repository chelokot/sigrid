use anyhow::Result;
use sigrid::{asset::Asset, face::{Anatomy, Person, Reader}, mimic::Mimic, puppet::Puppet, take};
use std::{io::Write, path::Path};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let assets = Path::new("assets");
    let asset = Asset::load(assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let person = Person::load(&anatomy, Path::new(&args[2]))?;
    let mut puppet = Puppet::new(&asset.shapes, Mimic::load(&assets.join("mask"), &asset.shapes)?);
    std::fs::create_dir_all(&args[3])?;
    let folder = Path::new(&args[3]);
    let names: Vec<String> = asset.shapes.iter().flat_map(|s| [format!("{s}.L"), format!("{s}.R")]).collect();
    std::fs::write(folder.join("signs.txt"), format!("at\n{}", names.join("\n")))?;
    let mut out = std::io::BufWriter::new(std::fs::File::create(folder.join("signs.bin"))?);
    let (mut reader, mut last) = (Reader::default(), None);
    for moment in take::moments(Path::new(&args[1]))? {
        let step = last.map_or(0.033, |last| (moment.at - last) as f32).clamp(0.005, 0.1);
        last = Some(moment.at);
        match &moment.sight.marks {
            Some(marks) => {
                let fresh = reader.place.is_none();
                reader.fit(&anatomy, &person, marks, if fresh { 8 } else { 2 }, !fresh);
            }
            None => reader = Reader::default(),
        }
        puppet.follow(&person, moment.sight.marks.as_ref().map(|marks| (&reader, marks)), &moment.sight.hands, 0.0, None, step);
        let mime = puppet.update(step);
        out.write_all(&(moment.at as f32).to_le_bytes())?;
        for v in mime.sides.as_flattened() {
            out.write_all(&v.to_le_bytes())?;
        }
    }
    Ok(())
}
