use crate::{hands::Hand, net::{Crop, Engine, Image, Net}};
use anyhow::Result;
use glam::{DMat3, DVec2, DVec3};
use ort::value::TensorRef;
use serde::{Deserialize, Serialize};
use std::path::Path;

pub const POINTS: usize = 729;
pub const MUSCLES: usize = 68;
const TRAITS: usize = 126;
const RIGID: usize = 10;
const SIDE: usize = 448;
const JOINTS: usize = 4;
pub const FOCAL: f64 = 900.0;
const DOUBT: f32 = 0.05;
const FLIP: DMat3 = DMat3::from_cols(DVec3::X, DVec3::NEG_Y, DVec3::NEG_Z);
const STRAY: f64 = 0.02;
const RIDGE: f64 = 60.0;
const TETHER: f64 = 30.0;

#[derive(Clone, Serialize, Deserialize)]
pub struct Marks {
    pub at: Vec<DVec2>,
    pub blur: Vec<f64>,
}

impl Marks {
    pub fn span(&self) -> [DVec2; 2] {
        self.at.iter().fold([DVec2::MAX, DVec2::MIN], |[low, high], p| [low.min(*p), high.max(*p)])
    }

    pub fn haze(&self) -> f32 {
        let [low, high] = self.span();
        (middle(self.blur.iter().copied()) / (high.y - low.y)) as f32
    }
}

pub struct Watcher {
    net: Net,
    pixels: Vec<u8>,
    area: Option<([f32; 2], f32)>,
}

impl Watcher {
    pub fn new(engine: &Engine) -> Result<Self> {
        Ok(Self { net: engine.open("glr16.onnx", &["landmarks_pixel", "landmarks_variances"])?, pixels: vec![0; SIDE * SIDE * 3], area: None })
    }

    fn look(&mut self, image: &Image, centre: [f32; 2], extent: f32) -> Result<(Marks, f32, [f32; 2], f32)> {
        let crop = Crop::around(centre, extent, SIDE);
        crop.cut(image, [SIDE, SIDE], 0, &mut self.pixels);
        let found = self.net.run(&[("image", TensorRef::from_array_view(([1, SIDE, SIDE, 3], &self.pixels[..]))?.upcast_ref())])?;
        let (places, spreads) = (&found[0], &found[1]);
        let at: Vec<[f32; 2]> = places.chunks_exact(2).map(|p| crop.back(p[0], p[1])).collect();
        let blur: Vec<f64> = spreads.iter().map(|v| (v.sqrt() / crop.scale) as f64).collect();
        let mut doubts: Vec<f32> = spreads.iter().map(|v| v.sqrt() / SIDE as f32).collect();
        let doubt = *doubts.select_nth_unstable_by(POINTS / 2, f32::total_cmp).1;
        let (low, high) = at.iter().fold(([f32::MAX; 2], [f32::MIN; 2]), |(l, h), p| ([l[0].min(p[0]), l[1].min(p[1])], [h[0].max(p[0]), h[1].max(p[1])]));
        let extent = (high[0] - low[0]).max(high[1] - low[1]) * 1.2;
        Ok((Marks { at: at.iter().map(|p| DVec2::new(p[0] as f64, p[1] as f64)).collect(), blur }, doubt, [(low[0] + high[0]) / 2.0, (low[1] + high[1]) / 2.0], extent))
    }

    pub fn see(&mut self, image: &Image) -> Result<Option<Marks>> {
        let (wide, high) = (image.wide as f32, image.high as f32);
        let known = self.area.is_some();
        let (mut centre, mut extent) = self.area.unwrap_or(([wide / 2.0, high / 2.0], high));
        for _ in 0..if known { 0 } else { 3 } {
            let (_, _, next, size) = self.look(image, centre, extent)?;
            (centre, extent) = (next, size.clamp(60.0, high * 1.5));
        }
        let (marks, doubt, centre, extent) = self.look(image, centre, extent)?;
        let inside = marks.at.iter().filter(|p| p.x > 0.0 && p.y > 0.0 && p.x < wide as f64 && p.y < high as f64).count();
        self.area = (doubt < DOUBT && inside > POINTS / 2 && extent > 50.0).then_some((centre, extent));
        Ok(self.area.map(|_| marks))
    }
}

pub struct Anatomy {
    base: Vec<DVec3>,
    traits: Vec<DVec3>,
    muscles: Vec<[[f64; MUSCLES]; 3]>,
    joints: Vec<DVec3>,
    joint_traits: Vec<DVec3>,
    trust: Vec<f64>,
    eye: Vec<Option<usize>>,
    pub names: Vec<String>,
    stiff: [f64; MUSCLES],
    haste: [f64; MUSCLES],
    top: [f64; MUSCLES],
}

pub fn floats(bytes: &[u8]) -> Vec<f64> {
    bytes.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap()) as f64).collect()
}

impl Anatomy {
    pub fn load(folder: &Path) -> Result<Self> {
        let data = floats(&std::fs::read(folder.join("face.bin"))?);
        let names: Vec<String> = serde_json::from_slice(&std::fs::read(folder.join("muscles.json"))?)?;
        let mut rest = &data[..];
        let mut take = |count: usize| { let (now, later) = rest.split_at(count); rest = later; now };
        let vectors = |part: &[f64]| part.chunks_exact(3).map(DVec3::from_slice).collect::<Vec<_>>();
        let (base, traits) = (vectors(take(POINTS * 3)), vectors(take(TRAITS * POINTS * 3)));
        let shapes = take(MUSCLES * POINTS * 3);
        let muscles = (0..POINTS).map(|v| std::array::from_fn(|c| std::array::from_fn(|m| shapes[(m * POINTS + v) * 3 + c]))).collect();
        let (joints, joint_traits) = (vectors(take(JOINTS * 3)), vectors(take(TRAITS * JOINTS * 3)));
        let trust = take(POINTS).to_vec();
        let eye = take(POINTS).iter().map(|&e| (e > 0.0).then(|| e as usize - 1)).collect();
        let of = |f: &dyn Fn(&str) -> f64| std::array::from_fn(|m| f(&names[m]));
        let lids = |n: &str| n.contains("eyes_closed") || n.contains("lid");
        let mouth = |n: &str| ["jaw", "lip", "lower", "upper_lip", "mouth", "tongue", "dimpler"].iter().any(|p| n.starts_with(p));
        let stiff = of(&|n| if n.contains("tongue") { 1.0 } else if ["cheek_puff_l", "cheek_puff_r", "cheek_suck_l", "cheek_suck_r", "jaw_thrust", "lips_toward", "chin_raiser_t"].contains(&n) { 2.0 } else { 0.35 });
        let haste = of(&|n| if lids(n) { 0.45f64 } else if mouth(n) { 0.16 } else { 0.10 }.powi(2));
        let top = of(&|n| if n.contains("look") { 0.0 } else if n.contains("brow") { 1.7 } else { 1.3 });
        Ok(Self { base, traits, muscles, joints, joint_traits, trust, eye, stiff, haste, top, names })
    }
}

#[derive(Clone)]
pub struct Person {
    traits: Vec<f64>,
    calm: [f64; MUSCLES],
    offset: Vec<DVec2>,
    base: Vec<DVec3>,
    joints: Vec<DVec3>,
}

impl Person {
    fn new(anatomy: &Anatomy, traits: Vec<f64>, calm: [f64; MUSCLES], offset: Vec<DVec2>) -> Self {
        let shaped = |base: &[DVec3], ways: &[DVec3]| -> Vec<DVec3> {
            base.iter().enumerate().map(|(v, p)| *p + traits.iter().enumerate().map(|(k, t)| ways[k * base.len() + v] * *t).sum::<DVec3>()).collect()
        };
        let mut base = shaped(&anatomy.base, &anatomy.traits);
        for (p, ways) in base.iter_mut().zip(&anatomy.muscles) {
            *p += DVec3::from_array(ways.each_ref().map(|way| dot(way, &calm)));
        }
        let joints = shaped(&anatomy.joints, &anatomy.joint_traits);
        Self { traits, calm, offset, base, joints }
    }

    pub fn load(anatomy: &Anatomy, file: &Path) -> Result<Self> {
        let data = floats(&std::fs::read(file)?);
        let (traits, rest) = data.split_at(TRAITS);
        let (calm, offset) = rest.split_at(MUSCLES);
        Ok(Self::new(anatomy, traits.to_vec(), calm.try_into()?, offset.chunks_exact(2).map(DVec2::from_slice).collect()))
    }

    pub fn save(&self, file: &Path) -> Result<()> {
        let all = self.traits.iter().chain(&self.calm).copied().chain(self.offset.iter().flat_map(|o| o.to_array()));
        Ok(std::fs::write(file, all.flat_map(|v| (v as f32).to_le_bytes()).collect::<Vec<_>>())?)
    }

    pub fn stranger(anatomy: &Anatomy) -> Self {
        Self::new(anatomy, vec![0.0; TRAITS], [0.0; MUSCLES], vec![DVec2::ZERO; POINTS])
    }

    pub fn learn(anatomy: &Anatomy, calm: &[Marks], turned: &[Marks]) -> Self {
        let mut person = Self::stranger(anatomy);
        let views: Vec<&Marks> = calm.iter().chain(turned).collect();
        let mut reads: Vec<Reader> = views.iter().map(|_| Reader::default()).collect();
        for _ in 0..6 {
            let parts: Vec<(Vec<f64>, Vec<f64>)> = std::thread::scope(|scope| {
                let (person, size) = (&person, views.len().div_ceil(8));
                let jobs: Vec<_> = reads.chunks_mut(size).zip(views.chunks(size)).map(|(reads, views)| scope.spawn(move || {
                    let (mut left, mut right) = (vec![0.0; TRAITS * TRAITS], vec![0.0; TRAITS]);
                    for (reader, marks) in reads.iter_mut().zip(views) {
                        reader.fit(anatomy, person, marks, 3, false);
                        reader.gather(anatomy, person, marks, &mut left, &mut right);
                    }
                    (left, right)
                })).collect();
                jobs.into_iter().map(|j| j.join().unwrap()).collect()
            });
            let (mut left, mut right) = (vec![0.0; TRAITS * TRAITS], vec![0.0; TRAITS]);
            for (l, r) in &parts {
                left.iter_mut().zip(l).for_each(|(a, b)| *a += b);
                right.iter_mut().zip(r).for_each(|(a, b)| *a += b);
            }
            (0..TRAITS).for_each(|i| left[i * TRAITS + i] += 400.0);
            solve(&mut left, &mut right, TRAITS, 1);
            person = Self::new(anatomy, right, [0.0; MUSCLES], vec![DVec2::ZERO; POINTS]);
        }
        let quiet = &reads[..calm.len()];
        let rest = std::array::from_fn(|m| middle(quiet.iter().map(|r| r.weights[m])));
        let offset = (0..POINTS).map(|v| DVec2::new(middle(quiet.iter().map(|r| r.apart[v].x)), middle(quiet.iter().map(|r| r.apart[v].y)))).collect();
        Self::new(anatomy, person.traits, rest, offset)
    }
}

pub fn middle(values: impl Iterator<Item = f64>) -> f64 {
    let mut list: Vec<f64> = values.collect();
    let half = list.len() / 2;
    *list.select_nth_unstable_by(half, f64::total_cmp).1
}

fn dot<const N: usize>(a: &[f64; N], b: &[f64; N]) -> f64 {
    a.iter().zip(b).map(|(a, b)| a * b).sum()
}

pub fn solve(matrix: &mut [f64], sides: &mut [f64], size: usize, count: usize) {
    for i in 0..size {
        for j in 0..=i {
            let (above, row) = matrix.split_at_mut(i * size);
            let known: f64 = if i == j { row[..j].iter().map(|v| v * v).sum() } else { row[..j].iter().zip(&above[j * size..j * size + j]).map(|(a, b)| a * b).sum() };
            let left = row[j] - known;
            row[j] = if i == j { left.sqrt() } else { left / above[j * size + j] };
        }
    }
    for i in 0..size {
        for k in 0..count {
            let known: f64 = (0..i).map(|j| matrix[i * size + j] * sides[j * count + k]).sum();
            sides[i * count + k] = (sides[i * count + k] - known) / matrix[i * size + i];
        }
    }
    for i in (0..size).rev() {
        for k in 0..count {
            let known: f64 = (i + 1..size).map(|j| matrix[j * size + i] * sides[j * count + k]).sum();
            sides[i * count + k] = (sides[i * count + k] - known) / matrix[i * size + i];
        }
    }
}

pub struct Reader {
    pub weights: [f64; MUSCLES],
    pub gaze: [[f64; 2]; 2],
    pub turn: DMat3,
    pub place: Option<DVec3>,
    pub miss: f64,
    apart: Vec<DVec2>,
}

impl Default for Reader {
    fn default() -> Self {
        Self { weights: [0.0; MUSCLES], gaze: [[0.0; 2]; 2], turn: FLIP, place: None, miss: 0.0, apart: vec![DVec2::ZERO; POINTS] }
    }
}

const LIDS: [[[usize; 2]; 4]; 2] = [[[171, 178], [170, 179], [183, 180], [172, 178]], [[542, 549], [541, 550], [554, 551], [543, 549]]];
const LIPS: [[usize; 2]; 2] = [[226, 233], [311, 320]];

pub struct Openings {
    pub lids: [f32; 2],
    pub lips: f32,
}

const COLUMNS: usize = MUSCLES + RIGID;

fn covered(marks: &Marks, pairs: &[[usize; 2]], hands: &[Option<Hand>; 2], border: f64) -> f64 {
    let middle = pairs.iter().flatten().map(|&mark| marks.at[mark]).sum::<DVec2>() / (2 * pairs.len()) as f64;
    hands.iter().flatten().map(|hand| f64::from(hand.covers(middle.as_vec2(), border as f32))).fold(0.0, f64::max)
}

impl Reader {
    fn shape(&self, anatomy: &Anatomy, person: &Person) -> Vec<DVec3> {
        let looks = self.gaze.map(|[yaw, pitch]| DMat3::from_rotation_y(yaw) * DMat3::from_rotation_x(pitch));
        (0..POINTS)
            .map(|v| {
                let p = person.base[v] + DVec3::from_array(anatomy.muscles[v].each_ref().map(|way| dot(way, &self.weights)));
                let p = anatomy.eye[v].map_or(p, |e| looks[e] * (p - person.joints[2 + e]) + person.joints[2 + e]);
                p - person.joints[1]
            })
            .collect()
    }

    fn start(&self, anatomy: &Anatomy, shape: &[DVec3], marks: &Marks) -> DVec3 {
        let solid = || (0..POINTS).filter(|&v| anatomy.trust[v] > 0.3);
        let span = |f: &dyn Fn(usize) -> f64| solid().map(f).fold(f64::MIN, f64::max) - solid().map(f).fold(f64::MAX, f64::min);
        let scale = span(&|v| marks.at[v].y) / span(&|v| shape[v].y);
        let count = solid().count() as f64;
        let centre = solid().map(|v| marks.at[v]).sum::<DVec2>() / count - CENTRE;
        DVec3::new(centre.x / scale, centre.y / scale + shape.iter().map(|p| p.y).sum::<f64>() / POINTS as f64, FOCAL / scale)
    }

    fn rows(&self, anatomy: &Anatomy, marks: &Marks, shape: &[DVec3], place: DVec3, offset: &[DVec2], mut visit: impl FnMut(usize, DVec2, f64, [DVec3; 2], DVec3)) {
        for v in 0..POINTS {
            let arm = self.turn * shape[v];
            let p = arm + place;
            let apart = marks.at[v] - offset[v] - (FOCAL * p.truncate() / p.z + CENTRE);
            let blur = marks.blur[v].max(0.8);
            let error = apart.length() / blur;
            let weight = anatomy.trust[v] * if marks.at[v].cmpgt(DVec2::ZERO).all() && marks.at[v].cmplt(CENTRE * 2.0).all() { 1.0 } else { STRAY } * if error < 2.5 { 1.0 } else { 2.5 / error } / (blur * blur);
            let slopes = [DVec3::new(FOCAL / p.z, 0.0, -FOCAL * p.x / (p.z * p.z)), DVec3::new(0.0, FOCAL / p.z, -FOCAL * p.y / (p.z * p.z))];
            visit(v, apart, weight.sqrt(), slopes, arm);
        }
    }

    pub fn fit(&mut self, anatomy: &Anatomy, person: &Person, marks: &Marks, rounds: usize, flowing: bool) {
        let before = self.weights;
        for _ in 0..rounds {
            let shape = self.shape(anatomy, person);
            let place = *self.place.get_or_insert_with(|| Self::default().start(anatomy, &shape, marks));
            let mut normal = vec![[0.0f64; COLUMNS + 1]; COLUMNS];
            let mut apart = std::mem::take(&mut self.apart);
            self.rows(anatomy, marks, &shape, place, &person.offset, |v, gap, weight, slopes, arm| {
                apart[v] = gap;
                for (axis, slope) in slopes.into_iter().enumerate() {
                    let slope = slope * weight;
                    let own = self.turn.transpose() * slope;
                    let mut row = [0.0f64; COLUMNS + 1];
                    let ways = &anatomy.muscles[v];
                    for m in 0..MUSCLES {
                        row[m] = own.x * ways[0][m] + own.y * ways[1][m] + own.z * ways[2][m];
                    }
                    let spin = arm.cross(slope);
                    row[MUSCLES..MUSCLES + 6].copy_from_slice(&[spin.x, spin.y, spin.z, slope.x, slope.y, slope.z]);
                    if let Some(e) = anatomy.eye[v] {
                        let look = (shape[v] + person.joints[1] - person.joints[2 + e]).cross(own);
                        row[MUSCLES + 6 + 2 * e] = look.y;
                        row[MUSCLES + 7 + 2 * e] = look.x;
                    }
                    row[COLUMNS] = gap[axis] * weight;
                    for i in 0..COLUMNS {
                        let share = row[i];
                        if share != 0.0 {
                            for (sum, value) in normal[i][i..].iter_mut().zip(&row[i..]) {
                                *sum += share * value;
                            }
                        }
                    }
                }
            });
            self.apart = apart;
            let mut rigid = [0.0; RIGID * RIGID];
            let mut cross = vec![0.0; RIGID * (MUSCLES + 1)];
            for i in 0..RIGID {
                for j in 0..=i {
                    rigid[i * RIGID + j] = normal[MUSCLES + j][MUSCLES + i];
                }
                rigid[i * RIGID + i] += if i < 6 { 1e-6 } else { TETHER };
                for m in 0..MUSCLES {
                    cross[i * (MUSCLES + 1) + m] = normal[m][MUSCLES + i];
                }
                cross[i * (MUSCLES + 1) + MUSCLES] = normal[MUSCLES + i][COLUMNS] - if i < 6 { 0.0 } else { TETHER * self.gaze[(i - 6) / 2][i % 2] };
            }
            solve(&mut rigid, &mut cross, RIGID, MUSCLES + 1);
            let mut own = vec![[0.0f64; MUSCLES]; MUSCLES];
            let mut goal = [0.0f64; MUSCLES];
            for m in 0..MUSCLES {
                for n in m..MUSCLES {
                    let held: f64 = (0..RIGID).map(|i| normal[m][MUSCLES + i] * cross[i * (MUSCLES + 1) + n]).sum();
                    own[m][n] = normal[m][n] - held;
                    own[n][m] = own[m][n];
                }
                goal[m] = normal[m][COLUMNS] - (0..RIGID).map(|i| normal[m][MUSCLES + i] * cross[i * (MUSCLES + 1) + MUSCLES]).sum::<f64>();
            }
            for m in 0..MUSCLES {
                goal[m] -= anatomy.stiff[m] * RIDGE * self.weights[m];
                own[m][m] += anatomy.stiff[m] * RIDGE;
                if flowing {
                    goal[m] += (before[m] - self.weights[m]) / anatomy.haste[m];
                    own[m][m] += 1.0 / anatomy.haste[m];
                }
            }
            let mut moved = [0.0; MUSCLES];
            for _ in 0..40 {
                let mut most = 0.0f64;
                for m in 0..MUSCLES {
                    let least = -person.calm[m].clamp(0.0, 0.25);
                    let step = (self.weights[m] + moved[m] + goal[m] / own[m][m]).clamp(least, anatomy.top[m]) - self.weights[m] - moved[m];
                    if step != 0.0 {
                        goal.iter_mut().zip(&own[m]).for_each(|(g, a)| *g -= a * step);
                        moved[m] += step;
                        most = most.max(step.abs());
                    }
                }
                if most < 1e-4 {
                    break;
                }
            }
            let shift: [f64; RIGID] = std::array::from_fn(|i| cross[i * (MUSCLES + 1) + MUSCLES] - (0..MUSCLES).map(|m| cross[i * (MUSCLES + 1) + m] * moved[m]).sum::<f64>());
            self.weights.iter_mut().zip(moved).for_each(|(w, d)| *w += d);
            let spin = DVec3::from_slice(&shift[..3]);
            self.turn = DMat3::from_quat(glam::DQuat::from_scaled_axis(spin)) * self.turn;
            self.place = Some(place + DVec3::from_slice(&shift[3..6]));
            for (i, change) in shift[6..].iter().enumerate() {
                let gaze = &mut self.gaze[i / 2][i % 2];
                *gaze = (*gaze + change).clamp(-0.8, 0.8);
            }
        }
        self.miss = middle((0..POINTS).filter(|&v| anatomy.trust[v] > 0.3).map(|v| self.apart[v].length()));
    }

    fn gather(&self, anatomy: &Anatomy, person: &Person, marks: &Marks, left: &mut [f64], right: &mut [f64]) {
        let shape = self.shape(anatomy, person);
        self.rows(anatomy, marks, &shape, self.place.unwrap(), &vec![DVec2::ZERO; POINTS], |v, gap, weight, slopes, _| {
            for (axis, slope) in slopes.into_iter().enumerate() {
                let own = self.turn.transpose() * slope * weight;
                let row: Vec<f64> = (0..TRAITS).map(|k| own.dot(anatomy.traits[k * POINTS + v] - anatomy.joint_traits[k * JOINTS + 1])).collect();
                let goal = gap[axis] * weight + row.iter().zip(&person.traits).map(|(a, b)| a * b).sum::<f64>();
                for (i, share) in row.iter().enumerate() {
                    left[i * TRAITS..(i + 1) * TRAITS].iter_mut().zip(&row).for_each(|(sum, value)| *sum += share * value);
                    right[i] += share * goal;
                }
            }
        });
    }

    pub fn drift(&self, person: &Person, marks: &Marks, mark: usize) -> (DVec2, [DVec3; 2], f64) {
        let at = self.turn * (person.base[mark] - person.joints[1]) + self.place.unwrap();
        let scale = at.z / FOCAL * 1000.0;
        let gap = (marks.at[mark] - person.offset[mark] - (FOCAL * at.truncate() / at.z + CENTRE)) * scale;
        (gap, [DVec3::new(1.0, 0.0, -at.x / at.z), DVec3::new(0.0, 1.0, -at.y / at.z)].map(|axis| self.turn.transpose() * axis), scale)
    }

    pub fn openings(&self, person: &Person, marks: &Marks) -> Openings {
        let depth = self.place.map_or(1.0, |p| p.z) / FOCAL;
        let up = self.turn.y_axis.truncate();
        let gap = |pairs: &[[usize; 2]]| pairs.iter().map(|&[above, below]| (marks.at[above] - marks.at[below]).dot(up)).sum::<f64>() * depth / up.length_squared() / pairs.len() as f64;
        let calm = |pairs: &[[usize; 2]]| pairs.iter().map(|&[above, below]| person.base[above].y - person.base[below].y).sum::<f64>() / pairs.len() as f64;
        Openings { lids: LIDS.map(|pairs| (gap(&pairs) / calm(&pairs)) as f32), lips: ((gap(&LIPS) - calm(&LIPS)) * 1000.0) as f32 }
    }

    pub fn shown(&self, marks: &Marks, hands: &[Option<Hand>; 2], size: DVec2, border: f64) -> f64 {
        let lips = || LIPS.iter().flatten().map(|&mark| marks.at[mark]);
        lips().map(|at| at.min(size - at).min_element() / border).fold(1.0 - covered(marks, &LIPS, hands, border), f64::min).max(0.0)
    }

    pub fn veiled(&self, marks: &Marks, hands: &[Option<Hand>; 2], border: f64) -> [f32; 2] {
        LIDS.map(|lids| covered(marks, &lids, hands, border) as f32)
    }

    pub fn eyes(&self, person: &Person) -> Option<DVec3> {
        self.sockets(person).map(|[left, right]| (left + right) / 2.0)
    }

    pub fn sockets(&self, person: &Person) -> Option<[DVec3; 2]> {
        self.place.map(|place| [2, 3].map(|joint| place + self.turn * (person.joints[joint] - person.joints[1])))
    }

    pub fn sway(&self) -> f32 {
        let ahead = self.facing().z_axis;
        ahead.x.atan2(ahead.z) as f32
    }

    pub fn facing(&self) -> DMat3 {
        FLIP * self.turn
    }
}

pub const CENTRE: DVec2 = DVec2::new(640.0, 360.0);
