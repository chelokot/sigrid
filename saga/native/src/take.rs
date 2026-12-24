use crate::{double::Double, face::MUSCLES, puppet::Mime, watch::Sight};
use anyhow::Result;
use std::{collections::HashMap, ffi::CString, fs::{self, File}, io::{BufWriter, Write}, os::unix::fs::FileExt, path::{Path, PathBuf}, sync::mpsc::{Receiver, SyncSender, TrySendError, sync_channel}, thread::{self, JoinHandle}, time::Instant};

const QUEUE: usize = 240;
const REEL: usize = 300;
const FILM: u64 = 1_500_000_000;
const SHELF: u64 = 3_000_000_000;
const LESSON: f64 = 13.0;
const SPARE: u64 = 4_000_000_000;
const OPENING: usize = 2;
const BUSY: f32 = 4.0;

pub enum Note {
    Frame { id: u32, at: f64, bytes: Vec<u8> },
    Sight { id: u32, at: f64, sight: Vec<u8>, worth: f32 },
    Signs(Vec<f32>),
    Event { at: f64, text: String },
}

#[derive(Clone)]
pub struct Recorder {
    start: Instant,
    out: Option<SyncSender<Note>>,
}

pub struct Take {
    pub folder: PathBuf,
    writer: JoinHandle<Result<()>>,
}

fn size(folder: &Path) -> u64 {
    fs::read_dir(folder).into_iter().flatten().flatten().filter_map(|e| e.metadata().ok()).map(|m| m.len()).sum()
}

fn spare(folder: &Path) -> u64 {
    let path = CString::new(folder.as_os_str().as_encoded_bytes()).unwrap();
    let mut state: libc::statvfs = unsafe { std::mem::zeroed() };
    match unsafe { libc::statvfs(path.as_ptr(), &mut state) } { 0 => state.f_bavail * state.f_frsize, _ => 0 }
}

fn reels(folder: &Path) -> Vec<PathBuf> {
    let mut list: Vec<PathBuf> = fs::read_dir(folder).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == "mjpg")).collect();
    list.sort();
    list
}

fn tidy(shelf: &Path) -> Result<()> {
    let mut takes: Vec<PathBuf> = fs::read_dir(shelf)?.flatten().map(|e| e.path()).filter(|p| p.join("signs.txt").exists()).collect();
    takes.sort();
    let mut total: u64 = takes.iter().map(|t| size(t)).sum();
    for reel in takes.iter().flat_map(|t| reels(t)) {
        if total + FILM <= SHELF {
            break;
        }
        total -= fs::metadata(&reel)?.len();
        fs::remove_file(reel)?;
    }
    Ok(())
}

fn worth(sight: &Sight) -> f32 {
    let hands = sight.hands.iter().flatten().count() as f32;
    f32::from(u8::from(sight.marks.is_some())) + BUSY * hands * hands
}

fn write(folder: PathBuf, notes: Receiver<Note>) -> Result<()> {
    let open = |name: &str| File::create(folder.join(name)).map(BufWriter::new);
    let film = |reel: usize| format!("camera-{reel:04}.mjpg");
    let (mut frames, mut sights, mut signs, mut log) = (open("frames.bin")?, open("sights.bin")?, open("signs.bin")?, open("log.txt")?);
    let (mut reel, mut count, mut offset, mut filmed) = (None::<BufWriter<File>>, 0usize, 0u64, 0u64);
    let (mut rows, mut kept) = (0, Vec::<(usize, f32)>::new());
    for note in notes {
        match note {
            Note::Frame { id, at, bytes } => {
                if count % REEL == 0 {
                    let dullest = |kept: &[(usize, f32)]| (OPENING.min(kept.len())..kept.len()).min_by(|&a, &b| kept[a].1.total_cmp(&kept[b].1));
                    while let Some(k) = dullest(&kept).filter(|&k| filmed > FILM || kept[k].1 == 0.0) {
                        let path = folder.join(film(kept.remove(k).0));
                        filmed -= fs::metadata(&path)?.len();
                        fs::remove_file(path)?;
                    }
                    reel = if spare(&folder) > SPARE { Some(open(&film(count / REEL))?) } else { None };
                    if reel.is_some() {
                        kept.push((count / REEL, 0.0));
                    }
                    offset = 0;
                }
                if let Some(reel) = &mut reel {
                    reel.write_all(&bytes)?;
                    frames.write_all(&id.to_le_bytes())?;
                    frames.write_all(&at.to_le_bytes())?;
                    frames.write_all(&((count / REEL) as u32).to_le_bytes())?;
                    frames.write_all(&offset.to_le_bytes())?;
                    frames.write_all(&(bytes.len() as u32).to_le_bytes())?;
                    offset += bytes.len() as u64;
                    filmed += bytes.len() as u64;
                }
                count += 1;
            }
            Note::Sight { id, at, sight, worth } => {
                if let Some(last) = kept.last_mut() {
                    last.1 += worth;
                }
                sights.write_all(&id.to_le_bytes())?;
                sights.write_all(&at.to_le_bytes())?;
                sights.write_all(&(sight.len() as u32).to_le_bytes())?;
                sights.write_all(&sight)?;
            }
            Note::Signs(row) => {
                row.iter().try_for_each(|v| signs.write_all(&v.to_le_bytes()))?;
                rows += 1;
                if rows % 30 == 0 {
                    [&mut signs, &mut sights, &mut frames].into_iter().try_for_each(Write::flush)?;
                    reel.as_mut().map_or(Ok(()), Write::flush)?;
                }
            }
            Note::Event { at, text } => {
                writeln!(log, "{at:9.3} {text}")?;
                log.flush()?;
            }
        }
    }
    Ok(())
}

impl Recorder {
    pub fn silent() -> Self {
        Self { start: Instant::now(), out: None }
    }

    pub fn start(shelf: &Path, name: &str, shapes: &[String]) -> Result<(Self, Take)> {
        fs::create_dir_all(shelf)?;
        tidy(shelf)?;
        let folder = shelf.join(name);
        fs::create_dir_all(&folder)?;
        fs::write(folder.join("signs.txt"), names(shapes).join("\n"))?;
        let (out, notes) = sync_channel(QUEUE);
        let writer = thread::spawn({ let folder = folder.clone(); move || write(folder, notes) });
        Ok((Self { start: Instant::now(), out: Some(out) }, Take { folder, writer }))
    }

    pub fn now(&self) -> f64 {
        self.start.elapsed().as_secs_f64()
    }

    fn note(&self, note: Note) {
        if let Some(out) = &self.out && let Err(TrySendError::Full(Note::Event { .. })) = out.try_send(note) {
            eprintln!("запись не успевает");
        }
    }

    pub fn frame(&self, id: u32, at: Option<f64>, bytes: &[u8]) {
        if self.out.is_some() {
            self.note(Note::Frame { id, at: at.unwrap_or_else(|| self.now()), bytes: bytes.to_vec() });
        }
    }

    pub fn sight(&self, id: u32, at: Option<f64>, sight: &Sight) -> Result<()> {
        if self.out.is_some() {
            self.note(Note::Sight { id, at: at.unwrap_or_else(|| self.now()), sight: bincode::serialize(sight)?, worth: worth(sight) });
        }
        Ok(())
    }

    pub fn signs(&self, row: Vec<f32>) {
        self.note(Note::Signs(row));
    }

    pub fn event(&self, text: impl Into<String>) {
        self.note(Note::Event { at: self.now(), text: text.into() });
    }
}

impl Take {
    pub fn finish(self) -> Result<PathBuf> {
        self.writer.join().unwrap()?;
        Ok(self.folder)
    }
}

const TIMES: [&str; 10] = ["time", "frame", "step", "delay", "decode", "watch", "follow", "live", "draw", "queue"];
const POSE: [&str; 14] = ["sway", "nod", "lean", "aside", "ahead", "yaw", "placeX", "placeY", "placeZ", "zoom", "eyeX", "eyeY", "gazeX", "gazeY"];
const STATE: [&str; 20] = ["face", "haze", "handL", "handR", "touchL", "touchR", "holdL", "holdR", "sipL", "sipR", "clear", "gapThumb", "gapFingers", "miss", "aimL.X", "aimL.Y", "aimL.Z", "aimR.X", "aimR.Y", "aimR.Z"];
const BONES: [&str; 13] = ["head", "hand_l", "hand_r", "thumb_03_l", "index_03_l", "middle_03_l", "ring_03_l", "pinky_03_l", "thumb_03_r", "index_03_r", "middle_03_r", "ring_03_r", "pinky_03_r"];

pub fn names(shapes: &[String]) -> Vec<String> {
    let fixed = TIMES.iter().chain(&POSE).chain(&STATE).map(|s| s.to_string());
    let bones = BONES.iter().flat_map(|b| ["X", "Y", "Z"].map(|axis| format!("{b}.{axis}")));
    fixed.chain(bones).chain(shapes.iter().flat_map(|s| ["L", "R"].map(|side| format!("{s}.{side}")))).chain((0..MUSCLES).map(|m| format!("muscle{m}"))).collect()
}

pub fn signs(times: [f32; 10], double: &Double, mime: &Mime, sight: Option<&Sight>) -> Vec<f32> {
    let (pose, skeleton) = (&mime.pose, &double.sigrid.skeleton);
    let gaze = double.reader.gaze;
    let marks = sight.and_then(|s| s.marks.as_ref());
    let [thumb, fingers] = double.sigrid.fingers(&pose.reaches);
    let mut row = times.to_vec();
    row.extend([pose.sway, pose.nod, pose.lean, pose.aside, pose.ahead, mime.yaw, mime.place.x, mime.place.y, mime.place.z, double.framing().zoom, mime.eyes[0][0], mime.eyes[0][1], gaze[0][0].midpoint(gaze[1][0]) as f32, gaze[0][1].midpoint(gaze[1][1]) as f32]);
    row.extend([f32::from(u8::from(marks.is_some())), marks.map_or(0.0, |m| m.haze()), pose.reaches[0].share, pose.reaches[1].share, pose.reaches[0].touch, pose.reaches[1].touch, pose.reaches[0].hold.share, pose.reaches[1].hold.share, pose.reaches[0].hold.sip, pose.reaches[1].hold.sip, f32::from(u8::from(double.sigrid.clear)), thumb, fingers, double.reader.miss as f32]);
    pose.reaches.iter().for_each(|reach| row.extend(reach.palm_at.to_array()));
    let hands = ["hand_l", "hand_r"].map(|name| skeleton.bones[skeleton.id(name)].world);
    for name in BONES {
        let at = skeleton.point(skeleton.id(name));
        let own = match name { "head" => at, "hand_l" | "hand_r" => at - skeleton.point(skeleton.id("head")), _ => hands[usize::from(name.ends_with("_r"))].inverse().transform_point3(at) };
        row.extend(own.to_array());
    }
    row.extend(mime.sides.as_flattened());
    row.extend(double.reader.weights.iter().map(|&w| w as f32));
    row
}

pub struct Moment {
    pub id: u32,
    pub at: f64,
    pub sight: Sight,
    reel: PathBuf,
    offset: u64,
    length: usize,
}

impl Moment {
    pub fn picture(&self) -> Result<Vec<u8>> {
        let mut bytes = vec![0; self.length];
        File::open(&self.reel)?.read_exact_at(&mut bytes, self.offset)?;
        Ok(bytes)
    }
}

pub fn lesson(moments: &[Moment]) -> f64 {
    moments.iter().find(|m| m.sight.marks.is_some()).map_or(0.0, |m| m.at + LESSON)
}

pub fn moments(folder: &Path) -> Result<Vec<Moment>> {
    let (frames, sights) = (fs::read(folder.join("frames.bin"))?, fs::read(folder.join("sights.bin"))?);
    let places: HashMap<u32, (f64, u32, u64, u32)> = frames.chunks_exact(28).map(|r| (u32::from_le_bytes(r[..4].try_into().unwrap()), (f64::from_le_bytes(r[4..12].try_into().unwrap()), u32::from_le_bytes(r[12..16].try_into().unwrap()), u64::from_le_bytes(r[16..24].try_into().unwrap()), u32::from_le_bytes(r[24..].try_into().unwrap())))).collect();
    let (mut rest, mut list) = (&sights[..], vec![]);
    while rest.len() >= 16 {
        let (id, length) = (u32::from_le_bytes(rest[..4].try_into()?), u32::from_le_bytes(rest[12..16].try_into()?) as usize);
        if rest.len() < 16 + length {
            break;
        }
        if let Some(&(at, reel, offset, size)) = places.get(&id) {
            list.push(Moment { id, at, sight: bincode::deserialize(&rest[16..16 + length])?, reel: folder.join(format!("camera-{reel:04}.mjpg")), offset, length: size as usize });
        }
        rest = &rest[16 + length..];
    }
    list.retain(|m| m.reel.exists());
    Ok(list)
}
