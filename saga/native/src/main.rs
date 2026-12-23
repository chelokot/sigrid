use anyhow::{Context, Result};
use sigrid::{camera::{Virtual, Webcam}, keys::Keys, show::{Order, Report, run}, stage::{HIGH, WIDE}};
use std::{io::Write, path::PathBuf, time::{Duration, Instant}};

const HELP: &str = "B фон · G зелёный · C запомнить спокойное лицо · L выучить лицо заново · Q выход";

fn main() -> Result<()> {
    let folder = PathBuf::from(std::env::args().nth(1).context("использование: sigrid <папка saga>")?);
    let store = PathBuf::from(std::env::var("HOME")?).join(".local/share/sigrid");
    std::fs::create_dir_all(&store)?;
    let mut webcam = Webcam::open(WIDE as u32, HIGH as u32)?;
    let mut camera = Virtual::open(WIDE as u32, HIGH as u32)?;
    println!("{} → {} «Sigrid»\n{HELP}", webcam.path.display(), camera.path.display());
    let keys = Keys::open()?;
    let mut told = Instant::now();
    let order = |report: &Report| {
        if told.elapsed() > Duration::from_secs(1) {
            told = Instant::now();
            let note = report.note.map_or(String::new(), |note| format!(" · {note}"));
            print!("\r\x1b[K{:.0} к/с · задержка {:.0} мс{note}", report.rate, report.delay);
            std::io::stdout().flush().ok()?;
        }
        match keys.pressed()? {
            b'b' => Some(Order::Mood),
            b'g' => Some(Order::Green),
            b'c' => Some(Order::Calm),
            b'l' => Some(Order::Study),
            b'q' | 3 => Some(Order::Quit),
            _ => None,
        }
    };
    let outcome = run(&folder, &store.join("person.bin"), true, Box::new(move |frame| webcam.next(frame).map(|()| true)), order, |frame| camera.show(frame));
    drop(keys);
    println!();
    outcome
}
