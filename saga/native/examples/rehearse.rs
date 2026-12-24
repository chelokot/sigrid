use anyhow::Result;
use sigrid::{asset::Asset, show::{Order, Report, run}, take::Recorder, verdict::Signs};
use std::{fs::File, io::Write, path::{Path, PathBuf}, time::{Duration, Instant}};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (mut at, to, pace): (usize, usize, f64) = (args[1].parse()?, args[2].parse()?, args[3].parse()?);
    let mut out = (args.len() > 4).then(|| File::create(&args[4])).transpose()?;
    let fast = args.len() < 6;
    let start = Instant::now();
    let from = at;
    let source = move |frame: &mut Vec<u8>| {
        let due = Duration::from_secs_f64((at - from) as f64 * pace);
        std::thread::sleep(due.saturating_sub(start.elapsed()));
        *frame = std::fs::read(format!("work/me/frames/{at:05}.jpg"))?;
        at += 1;
        Ok(at <= to)
    };
    let (recorder, take) = Recorder::start(Path::new("work/takes"), "rehearsal", &Asset::load(Path::new("assets"))?.shapes)?;
    let mut last = Report::default();
    let order = |report: &Report| {
        if report.rate != last.rate {
            last = *report;
            println!("{:.1} fps, delay {:.0} ms, watch {:.1}, follow {:.1}, move {:.1}, draw {:.1}", report.rate, report.delay, report.spent[0], report.spent[1], report.spent[2], report.spent[3]);
        }
        None::<Order>
    };
    run(Path::new("."), &PathBuf::from("work/track/person.bin"), fast, Box::new(source), recorder, order, |frame| Ok(out.as_mut().map_or(Ok(()), |file| file.write_all(frame))?))?;
    print!("{}", Signs::load(&take.finish()?)?.report());
    Ok(())
}
