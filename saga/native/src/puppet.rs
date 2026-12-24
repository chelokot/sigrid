use crate::{body::Body, contact::smoothstep, face::{Anatomy, MUSCLES, Marks, Person, Reader}, sigrid::Pose, steady::{Pace, Spring, Steady, Steady3}};
use glam::Vec3;
use std::f32::consts::{PI, TAU};

type Sides = [f32; 2];

const TABLE: [(&str, &[(&str, f32)]); 26] = [
    ("brow_lowerer", &[("browDown", 1.35)]),
    ("inner_brow_raiser", &[("browInner", 1.55)]),
    ("outer_brow_raiser", &[("browOuter", 1.15)]),
    ("cheek_raiser", &[("cheek", 0.69)]),
    ("lid_tightener", &[("squint", 0.60), ("cheek", 0.27)]),
    ("nose_wrinkler", &[("sneer", 0.69)]),
    ("lip_corner_puller", &[("smile", 0.94), ("dimple", 0.67), ("stretch", 0.20)]),
    ("dimpler", &[("dimple", 0.25), ("stretch", 0.48), ("smile", 0.12)]),
    ("lip_corner_depressor", &[("frown", 1.60), ("lowerDown", 0.25)]),
    ("lip_stretcher", &[("stretch", 0.79), ("frown", 0.34), ("lowerDown", 0.53), ("dimple", 0.10)]),
    ("upper_lip_raiser", &[("upperUp", 0.89), ("shrug", 0.25)]),
    ("lower_lip_depressor", &[("lowerDown", 0.89)]),
    ("lip_pucker", &[("pucker", 1.0)]),
    ("lip_tightener", &[("pucker", 0.30)]),
    ("lip_pressor", &[("dimple", 0.24), ("roll", 0.10), ("rollUp", 0.15)]),
    ("cheek_puff", &[("puff", 0.56), ("press", 0.16)]),
    ("lip_funneler_b", &[("funnel", 0.17), ("lowerDown", 0.16), ("pucker", 0.11)]),
    ("lip_funneler_t", &[("funnel", 0.06), ("shrug", 0.84), ("pucker", 0.27)]),
    ("lip_suck_b", &[("roll", 0.42), ("press", 0.41)]),
    ("lip_suck_t", &[("rollUp", 0.40), ("press", 0.09)]),
    ("chin_raiser_b", &[("chin", 1.0), ("frown", 0.75)]),
    ("chin_raiser_t", &[("shrug", 0.87)]),
    ("jaw_drop", &[("jaw", 0.61), ("lowerDown", 0.08), ("funnel", 0.39), ("frown", 0.25)]),
    ("mouth_right", &[("shift", 1.14)]),
    ("mouth_left", &[("shift", -1.14)]),
    ("lips_toward", &[("roll", 0.71), ("rollUp", 0.79)]),
];
const GAINS: [(&str, f32); 16] = [("pucker", 1.45), ("funnel", 1.6), ("roll", 1.9), ("rollUp", 1.5), ("smileL", 1.5), ("smileR", 1.5), ("sneer", 1.9), ("cheek", 1.4), ("squint", 1.3), ("browOuterL", 1.2), ("browOuterR", 1.2), ("upperUp", 1.6), ("frown", 1.25), ("shift", 1.6), ("puff", 4.0), ("press", 1.5)];
const GLANCE: f32 = 1.5;
const LOUD: f32 = 1.55;
const GAPS: [(&str, f32); 11] = [("jaw", 30.0), ("sneer", 7.2), ("funnel", 10.0), ("upperUp", 7.9), ("lowerDown", 6.0), ("shrug", 4.6), ("press", -2.3), ("pucker", -1.4), ("dimple", -2.0), ("roll", -1.35), ("chin", -6.8)];
const PARTED: f32 = 0.5;
const SEALED: f32 = -3.4;
const CLOSING: f32 = 39.0;
const SHUT: [f32; 2] = [0.10, 0.52];
const WIDE: [f32; 2] = [1.18, 1.75];
const WINK: [f32; 2] = [0.28, 0.60];
const APART: [f32; 2] = [0.22, 0.42];
const HAZE: [f32; 2] = [0.014, 0.022];
const SIDEWAYS: [f32; 2] = [24.0, 38.0];
const FAINT: f32 = 0.008;
const TURN: [f32; 3] = [48.0, 27.0, 24.0];
const SLACK: f32 = 0.10;
const NECK: f32 = 0.30;
const FACE: Pace = Pace { calm: 1.6, haste: 3.2, still: 0.5 };
const LID: Pace = Pace { calm: 3.0, haste: 3.0, still: 0.8 };
const EYE: Pace = Pace { calm: 1.2, haste: 5.0, still: 0.5 };
const HEAD: Pace = Pace { calm: 1.1, haste: 0.10, still: 6.0 };
const LEAN: Pace = Pace { calm: 0.9, haste: 1.2, still: 0.15 };
const TRUNK: Pace = Pace { calm: 1.0, haste: 0.6, still: 0.2 };
const ROOT: Pace = Pace { calm: 0.8, haste: 12.0, still: 0.04 };
const DRIFT: f32 = 0.09;
const STRIDE: f32 = 0.9;
const LOW: Vec3 = Vec3::new(-0.55, -0.45, -0.90);
const HIGH: Vec3 = Vec3::new(0.55, 0.40, 0.55);
const FOG: [f32; 2] = [0.012, 0.028];
const PATIENCE: f32 = 0.5;

#[derive(Clone, Copy)]
struct Link {
    shape: usize,
    side: Option<usize>,
    gain: f32,
}

pub struct Mime {
    pub morphs: Vec<f32>,
    pub sides: Vec<Sides>,
    pub eyes: [[f32; 2]; 2],
    pub scales: [f32; 2],
    pub pose: Pose,
    pub yaw: f32,
    pub place: Vec3,
}

#[derive(Default)]
struct Rest {
    seen: Vec<[f32; 8]>,
    age: f32,
    calm: Option<[f32; 8]>,
}

const LEARN: f32 = 12.0;

impl Rest {
    fn learn(&mut self, now: [f32; 8], dt: f32) -> [f32; 8] {
        self.age += dt;
        if self.age < LEARN || self.calm.is_none() {
            self.seen.push(now);
            self.calm = Some(std::array::from_fn(|i| crate::face::middle(self.seen.iter().map(|s| s[i] as f64)) as f32));
        }
        self.calm.unwrap()
    }
}

pub struct Puppet {
    links: Vec<(usize, Vec<Link>)>,
    gaps: Vec<(usize, f32)>,
    gains: Vec<(usize, f32)>,
    split: Vec<Option<usize>>,
    at: Names,
    goal: Vec<Sides>,
    face: Vec<Sides>,
    lids: Sides,
    wide: Sides,
    gaze: [f32; 2],
    head: [f32; 5],
    yaw: f32,
    turns: f32,
    absent: f32,
    rest: Rest,
    steady: Vec<[Steady; 2]>,
    steady_lids: [Steady; 2],
    steady_wide: [Steady; 2],
    steady_gaze: [Steady; 2],
    steady_head: [Steady; 5],
    steady_yaw: Steady,
    steady_place: Steady3,
    place: Vec3,
    spring: Spring,
    breath: f32,
    time: f32,
}

struct Names {
    blink: usize,
    squint: usize,
    cheek: usize,
    smile: [usize; 2],
    jaw: usize,
    close: usize,
    sneer: usize,
    shift: usize,
    lower: usize,
    upper: usize,
    funnel: usize,
}

fn wrap(angle: f32) -> f32 {
    (angle + PI).rem_euclid(TAU) - PI
}

impl Puppet {
    pub fn new(shapes: &[String], anatomy: &Anatomy) -> Self {
        let id = |name: &str| shapes.iter().position(|s| s == name).unwrap();
        let find = |name: &str, side: usize| shapes.iter().position(|s| *s == format!("{name}{}", ["L", "R"][side])).map_or_else(|| (id(name), Some(side)), |shape| (shape, None));
        let links = (0..MUSCLES)
            .filter_map(|m| {
                let name = anatomy.names[m].as_str();
                let (_, parts) = TABLE.iter().find(|(stem, _)| name == *stem || ["_l", "_r"].iter().any(|s| name.strip_suffix(s) == Some(stem)) || ["b", "t"].iter().any(|end| ["l", "r"].iter().any(|s| name == format!("{}{s}{end}", stem.strip_suffix(end).unwrap_or(".")))))?;
                let side = match name {
                    "mouth_right" | "mouth_left" | "jaw_drop" | "lips_toward" | "chin_raiser_b" | "chin_raiser_t" => None,
                    _ => Some(usize::from(name.ends_with("_r") || name.ends_with("_rb") || name.ends_with("_rt"))),
                };
                let sides = side.map_or(vec![0, 1], |s| vec![s]);
                let links = parts.iter().flat_map(|&(part, gain)| sides.iter().map(move |&s| (part, gain, s))).map(|(part, gain, s)| { let (shape, side) = find(part, s); Link { shape, side, gain } }).collect();
                Some((m, links))
            })
            .collect();
        let split = shapes.iter().map(|s| match s.as_bytes().last() { Some(b'L') => Some(0), Some(b'R') => Some(1), _ => None }).collect();
        let count = shapes.len();
        Self {
            links,
            gaps: GAPS.iter().map(|&(name, gain)| (id(name), gain)).collect(),
            gains: GAINS.iter().map(|&(name, gain)| (id(name), gain)).collect(),
            split,
            at: Names { blink: id("blink"), squint: id("squint"), cheek: id("cheek"), smile: [id("smileL"), id("smileR")], jaw: id("jaw"), close: id("close"), sneer: id("sneer"), shift: id("shift"), lower: id("lowerDown"), upper: id("upperUp"), funnel: id("funnel") },
            goal: vec![[0.0; 2]; count],
            face: vec![[0.0; 2]; count],
            lids: [0.0; 2],
            wide: [0.0; 2],
            gaze: [0.0; 2],
            head: [0.0; 5],
            yaw: 0.0,
            turns: 0.0,
            absent: f32::MAX,
            rest: Rest::default(),
            steady: vec![[Steady::default(); 2]; count],
            steady_lids: Default::default(),
            steady_wide: Default::default(),
            steady_gaze: Default::default(),
            steady_head: Default::default(),
            steady_yaw: Steady::default(),
            steady_place: Steady3::default(),
            place: Vec3::ZERO,
            spring: Spring::default(),
            breath: 0.0,
            time: 0.0,
        }
    }

    pub fn calm(&mut self) {
        self.rest = Rest::default();
    }

    pub fn trunk(&mut self, body: &Body, head: Option<f32>, dt: f32) {
        self.turns += wrap(body.yaw - self.turns);
        if let Some(head) = head {
            let near = wrap(self.turns);
            self.turns += near.clamp(head.min(0.0) - NECK, head.max(0.0) + NECK) - near;
        }
        self.yaw = self.steady_yaw.next(self.turns, TRUNK, dt);
    }

    fn turned(&self) -> f32 {
        let near = wrap(self.yaw);
        self.yaw - near + near.signum() * (near.abs() - SLACK).max(0.0)
    }

    pub fn follow(&mut self, person: &Person, seen: Option<(&Reader, &Marks)>, lids: Option<Sides>, dt: f32) {
        let Some((reader, marks)) = seen else {
            self.absent += dt;
            return;
        };
        self.absent = 0.0;
        let open = reader.openings(person, marks);
        let lids = lids.unwrap_or(open.lids.map(|lid| lid.max(0.0)));
        let turn = reader.facing();
        let ahead = turn.z_axis;
        let place = reader.eyes(person).unwrap();
        let sway = reader.sway();
        let now = [sway.to_degrees(), (-ahead.y).asin().to_degrees() as f32, turn.x_axis.y.atan2(turn.y_axis.y).to_degrees() as f32, place.x as f32, place.z as f32, reader.gaze[0][0].midpoint(reader.gaze[1][0]) as f32, reader.gaze[0][1].midpoint(reader.gaze[1][1]) as f32, place.y as f32];
        let calm = self.rest.learn(now, dt);
        let dim = 1.0 - 0.8 * smoothstep(marks.haze(), FOG[0], FOG[1]);
        let slow = |pace: Pace| pace.slow(dim);
        let moved: [f32; 8] = std::array::from_fn(|i| now[i] - calm[i]);

        let mut goal = vec![[0.0f32; 2]; self.goal.len()];
        for (muscle, links) in &self.links {
            let share = reader.weights[*muscle].max(0.0) as f32;
            for link in links {
                let value = share * link.gain;
                match link.side {
                    Some(side) => goal[link.shape][side] += value,
                    None => goal[link.shape].iter_mut().for_each(|v| *v += value),
                }
            }
        }
        for &(shape, gain) in &self.gains {
            goal[shape].iter_mut().for_each(|v| *v *= gain);
        }
        let middle = |list: &[Sides], shape: usize| list[shape][0].midpoint(list[shape][1]);
        goal[self.at.jaw] = [middle(&goal, self.at.jaw); 2];
        goal[self.at.shift] = [middle(&goal, self.at.shift); 2];
        let parted = PARTED + self.gaps.iter().map(|&(shape, gain)| middle(&goal, shape) * gain).sum::<f32>();
        let wanted = SEALED + smoothstep(open.lips, 0.3, 1.6) * (open.lips.max(0.0) * 0.95 - SEALED);
        let excess = parted - wanted;
        if excess > 0.0 {
            goal[self.at.close] = [(excess / CLOSING).min(0.9); 2];
        } else {
            let lack = -excess;
            goal[self.at.jaw].iter_mut().for_each(|v| *v += lack * 0.6 / 30.0);
            goal[self.at.lower].iter_mut().for_each(|v| *v += (lack * 0.25 / 6.0).min(0.4));
            goal[self.at.upper].iter_mut().for_each(|v| *v += (lack * 0.15 / 7.9).min(0.3));
        }
        for (shape, (goal, steady)) in goal.iter_mut().zip(&mut self.steady).enumerate() {
            let most = if shape == self.at.jaw || shape == self.at.shift { 1.2 } else { LOUD };
            for side in 0..2 {
                goal[side] = steady[side].next(goal[side].clamp(-most, most), slow(FACE), dt);
            }
        }
        self.goal = goal;

        let side_on = smoothstep(sway.abs().to_degrees(), SIDEWAYS[0], SIDEWAYS[1]);
        let near = lids[usize::from(sway > 0.0)];
        let lids = lids.map(|lid| lid * (1.0 - side_on) + near * side_on);
        let alone = smoothstep((lids[0] - lids[1]).abs(), APART[0], APART[1]) * (1.0 - smoothstep(marks.haze(), HAZE[0], HAZE[1]));
        let lids = lids.map(|lid| lid * alone + lids[0].midpoint(lids[1]) * (1.0 - alone));
        for side in 0..2 {
            let (own, other) = (lids[side], lids[1 - side]);
            let wink = |mine: f32, theirs: f32| smoothstep(theirs - mine, WINK[0], WINK[1]) * (1.0 - smoothstep(mine, 0.45, 0.7));
            let lid = (1.0 - smoothstep(own, SHUT[0], SHUT[1])).max(wink(own, other)) * (1.0 - wink(other, own));
            self.lids[side] = self.steady_lids[side].next(lid, slow(LID), dt);
            self.wide[side] = self.steady_wide[side].next(smoothstep(own, WIDE[0], WIDE[1]), slow(LID), dt);
        }
        if self.lids[0].max(self.lids[1]) < 0.4 {
            self.gaze = [self.steady_gaze[0].next((moved[5] * GLANCE).clamp(-0.6, 0.6), slow(EYE), dt), self.steady_gaze[1].next((-moved[6] * GLANCE).clamp(-0.4, 0.40), slow(EYE), dt)];
        }
        let sway = wrap(moved[0].to_radians() - self.turned()).to_degrees();
        for (i, (value, pace)) in [(sway, HEAD), (moved[1], HEAD), (moved[2], HEAD), ((moved[3] / 0.30).clamp(-1.0, 1.0), LEAN), ((-moved[4] / 0.35).clamp(-1.0, 1.0), LEAN)].into_iter().enumerate() {
            let soft = if i < 3 { TURN[i] * (value / TURN[i]).tanh() } else { value };
            self.head[i] = self.steady_head[i].next(soft, slow(pace), dt);
        }
        let place = Vec3::new(moved[3], -moved[7], -moved[4]) * STRIDE;
        self.place = self.steady_place.next(place.clamp(LOW, HIGH), slow(ROOT), dt);
    }

    pub fn update(&mut self, dt: f32) -> Mime {
        self.time += dt;
        self.breath += dt * 1.5;
        let inhale = self.breath.sin();
        if self.absent > PATIENCE {
            let ease = (-dt * 4.0).exp();
            self.goal.as_flattened_mut().iter_mut().chain(&mut self.lids).chain(&mut self.wide).chain(&mut self.gaze).chain(&mut self.head).for_each(|v| *v *= ease);
            let beat = (self.time % 3.7) / 0.18;
            if beat < 1.0 {
                self.lids = [(beat * PI).sin(); 2];
            }
        }
        let share = 1.0 - (-dt * 70.0).exp();
        for (face, goal) in self.face.as_flattened_mut().iter_mut().zip(self.goal.as_flattened()) {
            *face += (goal - *face) * share;
        }
        let at = &self.at;
        let drawn: Sides = std::array::from_fn(|s| self.lids[s].max((0.085 - 0.34 * self.wide[s]) * (1.0 - self.lids[s]) + (-self.gaze[1]).max(0.0) * 0.95));
        let mut sides = self.face.clone();
        for s in 0..2 {
            sides[at.squint][s] = (0.8 * self.face[at.squint][s] + 0.7 * self.face[at.cheek][s] + 0.44 * self.face[at.smile[s]][s]).clamp(0.0, 0.85) * (1.0 - self.lids[s]);
            let parted = self.face[at.jaw][s] + 0.5 * self.face[at.lower][s] + self.face[at.upper][s] + self.face[at.funnel][s];
            sides[at.close][s] = sides[at.close][s].max(0.10 * (1.0 - smoothstep(parted, 0.01, 0.16)));
            sides[at.sneer][s] += 0.03 * inhale.max(0.0);
        }
        sides[at.blink] = drawn;
        for (shape, pair) in sides.iter_mut().enumerate() {
            if let Some(side) = self.split[shape] {
                *pair = [pair[side]; 2];
            }
            for value in pair.iter_mut() {
                let kept = if shape == at.shift || shape == at.blink { *value } else { value.max(0.0) };
                *value = kept.signum() * (kept.abs() - FAINT).max(0.0);
            }
        }
        let morphs = sides.iter().enumerate().map(|(shape, [a, b])| if shape == at.blink { a.max(*b) } else if a.abs() > b.abs() { *a } else { *b }).collect();
        let place = self.spring.pull(self.place, DRIFT, dt);
        let [sway, nod, lean, aside, ahead] = self.head;
        Mime { morphs, sides, eyes: [self.gaze; 2], scales: self.lids.map(|lid| 1.0 - 0.09 * smoothstep(lid, 0.55, 0.95)), pose: Pose { sway, nod, lean, aside, ahead, ..Pose::default() }, yaw: self.turned(), place }
    }
}
