use crate::{asset::Asset, double::Double, face::{Anatomy, Person}, net::{Engine, Image}, screen, stage::{HIGH, Look, Stage, WIDE, gust}, watch::{Sight, Watch}};
use anyhow::Result;
use std::{path::{Path, PathBuf}, sync::{Arc, Condvar, Mutex, mpsc::{Receiver, RecvTimeoutError, SyncSender, channel, sync_channel}}, thread, time::{Duration, Instant}};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

const LATE: Duration = Duration::from_millis(50);
const LONGEST: f32 = 0.1;

pub type Source = Box<dyn FnMut(&mut Vec<u8>) -> Result<bool> + Send>;

pub enum Order {
    Mood,
    Green,
    Calm,
    Study,
    Quit,
}

#[derive(Clone, Copy, Default)]
pub struct Report {
    pub rate: f32,
    pub delay: f32,
    pub spent: [f32; 4],
    pub note: Option<&'static str>,
}

struct Shot {
    bytes: Vec<u8>,
    taken: Instant,
}

#[derive(Default)]
struct Latest {
    shot: Mutex<(Option<Shot>, bool)>,
    news: Condvar,
}

impl Latest {
    fn put(&self, shot: Shot) -> bool {
        let mut slot = self.shot.lock().unwrap();
        slot.0 = Some(shot);
        self.news.notify_one();
        !slot.1
    }

    fn take(&self) -> Option<Shot> {
        self.news.wait_while(self.shot.lock().unwrap(), |slot| slot.0.is_none() && !slot.1).unwrap().0.take()
    }

    fn close(&self) {
        self.shot.lock().unwrap().1 = true;
        self.news.notify_one();
    }
}

struct Seen {
    image: Arc<Image>,
    sight: Sight,
    taken: Instant,
    spent: f32,
}

fn capture(mut source: Source, out: &Latest) -> Result<()> {
    let mut bytes = vec![];
    while source(&mut bytes)? && out.put(Shot { bytes: std::mem::take(&mut bytes), taken: Instant::now() }) {}
    Ok(())
}

fn watch(engine: &Engine, shots: &Latest, out: SyncSender<Seen>) -> Result<()> {
    let mut watch = Watch::new(engine)?;
    while let Some(Shot { bytes, taken }) = shots.take() {
        let start = Instant::now();
        let Ok(pixels) = JpegDecoder::new(ZCursor::new(&bytes)).decode() else { continue };
        let image = Arc::new(Image { pixels, wide: WIDE as usize, high: HIGH as usize });
        let sight = watch.see(&image)?;
        if out.send(Seen { image, sight, taken, spent: since(start) }).is_err() {
            break;
        }
    }
    Ok(())
}

struct Scene {
    look: Look,
    taken: Option<Instant>,
    spent: [f32; 3],
    note: Option<&'static str>,
}

fn since(start: Instant) -> f32 {
    start.elapsed().as_secs_f32() * 1000.0
}

fn ease(slot: &mut f32, now: f32) {
    *slot += (now - *slot) * 0.1;
}

fn think(mut double: Double, profile: &Path, seen: Receiver<Seen>, wishes: Receiver<Order>, out: SyncSender<Scene>) -> Result<()> {
    let (mut last, mut mood, mut watched) = (Instant::now(), 0, 0.0);
    loop {
        let news = match seen.recv_timeout(LATE) {
            Ok(news) => Some(news),
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        };
        for wanted in wishes.try_iter() {
            match wanted {
                Order::Mood => mood += 1,
                Order::Calm => double.puppet.calm(),
                Order::Study => double.study(),
                Order::Green | Order::Quit => {}
            }
        }
        let dt = last.elapsed().as_secs_f32().clamp(0.005, LONGEST);
        last = Instant::now();
        if let Some(news) = &news {
            watched = news.spent;
            double.follow(&news.sight, &news.image, dt)?;
        }
        if let Some(person) = double.learned() {
            person.save(profile)?;
        }
        let followed = since(last);
        double.sigrid.wind.gust = gust(mood);
        let mime = double.live(dt);
        let scene = Scene { look: Look::new(&double.sigrid, mime, double.framing(), dt), taken: news.map(|n| n.taken), spent: [watched, followed, since(last) - followed], note: double.lesson() };
        if out.send(scene).is_err() {
            return Ok(());
        }
    }
}

pub fn run(folder: &Path, profile: &PathBuf, fast: bool, source: Source, mut order: impl FnMut(&Report) -> Option<Order>, mut show: impl FnMut(&[u8]) -> Result<()>) -> Result<()> {
    let assets = folder.join("assets");
    let engine = Engine::new(&folder.join("work/models/weights"), fast)?;
    let asset = Asset::load(&assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let known = profile.exists();
    let person = if known { Person::load(&anatomy, profile)? } else { Person::stranger(&anatomy) };
    let mut double = Double::new(&asset, anatomy, person, &engine)?;
    let mut stage = Stage::new(screen::open()?, &asset, &assets.join("mask"))?;
    if !known {
        double.study();
    }
    let shots = Arc::new(Latest::default());
    let (sights, seen) = sync_channel(0);
    let (scenes, scene) = sync_channel(0);
    let (wishes, wish) = channel();
    let camera = thread::spawn({
        let shots = shots.clone();
        move || { let end = capture(source, &shots); shots.close(); end }
    });
    let eyes = thread::spawn(move || { let end = watch(&engine, &shots, sights); shots.close(); end });
    let store = profile.clone();
    let mind = thread::spawn(move || think(double, &store, seen, wish, scenes));
    let mut packed = vec![0; (WIDE * HIGH * 2) as usize];
    let (mut told, mut count, mut report) = (Instant::now(), 0, Report::default());
    while let Ok(Scene { look, taken, spent, note }) = scene.recv() {
        let start = Instant::now();
        stage.draw(&look);
        stage.packed(&mut packed);
        let drawn = since(start);
        show(&packed)?;
        count += 1;
        for (slot, now) in report.spent.iter_mut().zip([spent[0], spent[1], spent[2], drawn]) {
            ease(slot, now);
        }
        if let Some(taken) = taken {
            ease(&mut report.delay, since(taken));
        }
        if told.elapsed() > Duration::from_secs(1) {
            report.rate = count as f32 / told.elapsed().as_secs_f32();
            (told, count) = (Instant::now(), 0);
        }
        report.note = note;
        match order(&report) {
            Some(Order::Quit) => return Ok(()),
            Some(Order::Green) => stage.green = !stage.green,
            Some(wanted) => {
                if let Order::Mood = wanted {
                    (stage.mood, stage.green) = ((stage.mood + 1) % stage.moods().count(), false);
                }
                let _ = wishes.send(wanted);
            }
            None => {}
        }
    }
    mind.join().unwrap()?;
    eyes.join().unwrap()?;
    camera.join().unwrap()
}
