use crate::{asset::Asset, take::{Recorder, signs}, double::Double, face::{Anatomy, Person}, helm::HELMS, net::{Engine, Image}, screen, stage::{HIGH, Look, Stage, WIDE, gust}, watch::{Sight, Watch}};
use anyhow::Result;
use std::{path::{Path, PathBuf}, sync::{Arc, Condvar, Mutex, atomic::{AtomicU32, Ordering}, mpsc::{Receiver, RecvTimeoutError, SyncSender, channel, sync_channel}}, thread, time::{Duration, Instant}};
use zune_jpeg::{JpegDecoder, zune_core::bytestream::ZCursor};

const LATE: Duration = Duration::from_millis(80);
const GAP: Duration = Duration::from_millis(70);
const LONGEST: f32 = 0.1;
const HELM: &str = "helm.txt";

pub type Source = Box<dyn FnMut(&mut Vec<u8>) -> Result<bool> + Send>;

pub enum Order {
    Mood,
    Green,
    Calm,
    Study,
    Helm(Option<usize>),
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
    id: u32,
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
    id: u32,
    decode: f32,
    image: Arc<Image>,
    sight: Sight,
    taken: Instant,
    spent: f32,
}

fn capture(mut source: Source, recorder: &Recorder, out: &Latest) -> Result<()> {
    let (mut bytes, mut last) = (vec![], Instant::now());
    for id in 0.. {
        if !source(&mut bytes)? {
            break;
        }
        let taken = Instant::now();
        if id > 0 && taken - last > GAP {
            recorder.event(format!("камера молчала {:.0} мс", (taken - last).as_secs_f32() * 1000.0));
        }
        last = taken;
        recorder.frame(id, None, &bytes);
        if !out.put(Shot { id, bytes: std::mem::take(&mut bytes), taken }) {
            break;
        }
    }
    Ok(())
}

fn watch(engine: &Engine, recorder: &Recorder, shots: &Latest, out: SyncSender<Seen>) -> Result<()> {
    let mut watch = Watch::new(engine)?;
    recorder.event("сети готовы");
    while let Some(Shot { id, bytes, taken }) = shots.take() {
        let start = Instant::now();
        let Ok(pixels) = JpegDecoder::new(ZCursor::new(&bytes)).decode() else { continue };
        let image = Arc::new(Image { pixels, wide: WIDE as usize, high: HIGH as usize });
        let decode = since(start);
        let sight = watch.see(&image)?;
        recorder.sight(id, None, &sight)?;
        if out.send(Seen { id, decode, image, sight, taken, spent: since(start) - decode }).is_err() {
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

fn tell(recorder: &Recorder, name: &str, before: &mut bool, now: bool) {
    if *before != now {
        recorder.event(format!("{name}: {}", if now { "вижу" } else { "потеряно" }));
        *before = now;
    }
}

fn think(mut double: Double, profile: &Path, recorder: &Recorder, drawn: &AtomicU32, seen: Receiver<Seen>, wishes: Receiver<Order>, out: SyncSender<Scene>) -> Result<()> {
    let (mut clock, mut mood, mut watched, mut known, mut queued) = (None::<Instant>, 0, [0.0; 2], [false; 4], 0.0);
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
                Order::Helm(choice) => {
                    double.wardrobe.pick(choice);
                    std::fs::write(profile.with_file_name(HELM), choice.map_or("", |helm| HELMS[helm]))?;
                }
                Order::Green | Order::Quit => {}
            }
        }
        let last = Instant::now();
        let before = clock.unwrap_or(last);
        let now = news.as_ref().map_or(before + LATE, |news| news.taken);
        let dt = now.saturating_duration_since(before).as_secs_f32().clamp(0.005, LONGEST);
        clock = Some(now.max(before));
        if let Some(news) = &news {
            watched = [news.decode, news.spent];
            double.follow(&news.sight, &news.image, dt)?;
            tell(recorder, "лицо", &mut known[0], news.sight.marks.is_some());
            tell(recorder, "левая рука", &mut known[1], news.sight.hands[0].is_some());
            tell(recorder, "правая рука", &mut known[2], news.sight.hands[1].is_some());
        }
        if let Some(person) = double.learned() {
            person.save(profile)?;
        }
        let followed = since(last);
        double.sigrid.wind.gust = gust(mood);
        let mime = double.live(dt);
        let lived = since(last) - followed;
        tell(recorder, "рука упёрлась", &mut known[3], !double.sigrid.clear);
        let (frame, delay) = news.as_ref().map_or((-1.0, 0.0), |n| (n.id as f32, since(n.taken)));
        recorder.signs(signs([recorder.now() as f32, frame, dt, delay, watched[0], watched[1], followed, lived, f32::from_bits(drawn.load(Ordering::Relaxed)), queued], &double, &mime, news.as_ref().map(|n| &n.sight)));
        let scene = Scene { look: Look::new(&double.sigrid, double.held(), mime, double.framing(), dt), taken: news.map(|n| n.taken), spent: [watched[0] + watched[1], followed, lived], note: double.lesson() };
        let ready = Instant::now();
        let sent = out.send(scene);
        queued = since(ready);
        if sent.is_err() {
            return Ok(());
        }
    }
}

pub fn run(folder: &Path, profile: &PathBuf, fast: bool, source: Source, recorder: Recorder, mut order: impl FnMut(&Report) -> Option<Order>, mut show: impl FnMut(&[u8]) -> Result<()>) -> Result<()> {
    let assets = folder.join("assets");
    let engine = Engine::new(&folder.join("work/models/weights"), fast)?;
    let asset = Asset::load(&assets)?;
    let anatomy = Anatomy::load(&assets.join("mask"))?;
    let known = profile.exists();
    let person = if known { Person::load(&anatomy, profile)? } else { Person::stranger(&anatomy) };
    let mut double = Double::new(&asset, anatomy, person, &engine)?;
    if let Ok(name) = std::fs::read_to_string(profile.with_file_name(HELM)) {
        double.wardrobe.choice = HELMS.iter().position(|helm| *helm == name);
    }
    let mut stage = Stage::new(screen::open()?, &asset, &assets.join("mask"))?;
    if !known {
        double.study();
    }
    let shots = Arc::new(Latest::default());
    let (sights, seen) = sync_channel(0);
    let (scenes, scene) = sync_channel(0);
    let (wishes, wish) = channel();
    let camera = thread::spawn({
        let (shots, recorder) = (shots.clone(), recorder.clone());
        move || { let end = capture(source, &recorder, &shots); shots.close(); end }
    });
    let eyes = thread::spawn({
        let (shots, recorder) = (shots.clone(), recorder.clone());
        move || { let end = watch(&engine, &recorder, &shots, sights); shots.close(); end }
    });
    let pen = Arc::new(AtomicU32::new(0));
    let store = profile.clone();
    let mind = thread::spawn({
        let (recorder, pen) = (recorder.clone(), pen.clone());
        move || think(double, &store, &recorder, &pen, seen, wish, scenes)
    });
    let mut packed = vec![0; (WIDE * HIGH * 2) as usize];
    let (mut told, mut count, mut report) = (Instant::now(), 0, Report::default());
    while let Ok(Scene { look, taken, spent, note }) = scene.recv() {
        let start = Instant::now();
        stage.draw(&look);
        stage.packed(&mut packed);
        let drawn = since(start);
        pen.store(drawn.to_bits(), Ordering::Relaxed);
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
            Some(Order::Quit) => break,
            Some(Order::Green) => stage.green = !stage.green,
            Some(wanted) => {
                recorder.event(match wanted { Order::Mood => "клавиша: фон", Order::Calm => "клавиша: спокойное лицо", Order::Helm(_) => "клавиша: шлем", _ => "клавиша: выучить лицо" });
                if let Order::Mood = wanted {
                    (stage.mood, stage.green) = ((stage.mood + 1) % stage.moods().count(), false);
                }
                let _ = wishes.send(wanted);
            }
            None => {}
        }
    }
    shots.close();
    drop(scene);
    mind.join().unwrap()?;
    eyes.join().unwrap()?;
    camera.join().unwrap()
}
