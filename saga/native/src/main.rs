use anyhow::{Context, Result};
use sigrid::{asset::Asset, camera::{Virtual, Webcam}, keys::Keys, show::{Order, Report, run}, stage::{HIGH, WIDE}, take::Recorder, verdict::Signs};
use std::{io::Write, path::PathBuf, time::{Duration, Instant}};

const HELP: &str = "B фон · G зелёный · C запомнить спокойное лицо · L выучить лицо заново · Q выход\nшлем надевается вместе с наушниками или клавишей: 1 берсерк · 2 валькирия · 3 Хугин и Мунин · 4 вендель · 0 без шлема";

fn stamp() -> String {
    let mut now: libc::tm = unsafe { std::mem::zeroed() };
    unsafe { libc::localtime_r(&libc::time(std::ptr::null_mut()), &mut now) };
    format!("{:04}{:02}{:02}-{:02}{:02}{:02}", now.tm_year + 1900, now.tm_mon + 1, now.tm_mday, now.tm_hour, now.tm_min, now.tm_sec)
}

fn main() -> Result<()> {
    let folder = PathBuf::from(std::env::args().nth(1).context("использование: sigrid <папка saga> [--private]")?);
    let store = PathBuf::from(std::env::var("HOME")?).join(".local/share/sigrid");
    std::fs::create_dir_all(&store)?;
    let mut webcam = Webcam::open(WIDE as u32, HIGH as u32)?;
    let mut camera = Virtual::open(WIDE as u32, HIGH as u32)?;
    println!("{} → {} «Sigrid»\n{HELP}", webcam.path.display(), camera.path.display());
    let (recorder, take) = if std::env::args().any(|a| a == "--private") {
        println!("без записи");
        (Recorder::silent(), None)
    } else {
        let (recorder, take) = Recorder::start(&store.join("takes"), &stamp(), &Asset::load(&folder.join("assets"))?.shapes)?;
        println!("запись только на этом компьютере: {}", take.folder.display());
        (recorder, Some(take))
    };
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
            b'0' => Some(Order::Helm(None)),
            key @ b'1'..=b'4' => Some(Order::Helm(Some(usize::from(key - b'1')))),
            b'q' | 3 => Some(Order::Quit),
            _ => None,
        }
    };
    let outcome = run(&folder, &store.join("person.bin"), true, Box::new(move |frame| webcam.next(frame).map(|()| true)), recorder, order, |frame| camera.show(frame));
    drop(keys);
    println!();
    if let Some(take) = take {
        let folder = take.finish()?;
        let report = Signs::load(&folder)?.report();
        std::fs::write(folder.join("report.txt"), &report)?;
        println!("{report}{}", folder.join("report.txt").display());
    }
    outcome
}
