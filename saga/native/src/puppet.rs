use crate::{body::Body, contact::smoothstep, face::{Marks, Person, Reader}, hands::Hand, mimic::{MOUTH as LIPS, Mimic, Sides}, sigrid::Pose, stage::{HIGH as TALL, WIDE as BROAD}, steady::{Flow, Noise, Steady, Steady3, Spring}, tongue::Tongue};
use glam::{DVec2, Vec2, Vec3};
use std::f32::consts::{PI, TAU};

const GLANCE: f32 = 1.5;
const LOUD: f32 = 1.25;
const MOST: f32 = 1.4;
const GAPS: [(&str, f32); 11] = [("jaw", 30.0), ("sneer", 7.2), ("funnel", 10.0), ("upperUp", 7.9), ("lowerDown", 6.0), ("shrug", 4.6), ("press", -2.3), ("pucker", -1.4), ("dimple", -2.0), ("roll", -1.35), ("chin", -6.8)];
const PARTED: f32 = 0.5;
const SEALED: f32 = -3.4;
const CLOSING: f32 = 39.0;
const OPEN: [f32; 2] = [0.13, 1.15];
const SLIT: f32 = 0.75;
const BLINK: [f32; 2] = [0.28, 0.48];
const DROWSY: [f32; 2] = [0.40, 0.60];
const WAKING: f32 = 4.0;
const GAINS: [(&str, f32, f32); 7] = [("frown", 1.45, MOST), ("browDownL", 5.0, 2.8), ("browDownR", 5.0, 2.8), ("browInner", 1.4, 1.5), ("sneer", 1.2, MOST), ("shift", 1.0, 1.0), ("pucker", 1.0, 1.15)];
const SIDELONG: [(&str, f32); 4] = [("pucker", 0.45), ("funnel", 0.45), ("roll", 0.85), ("rollUp", 0.85)];
const ASKEW: [f32; 2] = [0.15, 0.80];
const MOUTH: [&str; 18] = ["jaw", "close", "press", "pucker", "funnel", "stretch", "frown", "dimple", "upperUp", "lowerDown", "roll", "rollUp", "shrug", "chin", "shift", "puff", "smileL", "smileR"];
const BORDER: f64 = 14.0;
const PINCH: [f32; 3] = [0.26, 0.13, 0.12];
const WIDE: [f32; 2] = [1.18, 1.75];
const GLARING: f32 = 0.85;
const PROUD: [f32; 2] = [10.0, 18.0];
const DOWNCAST: [f32; 2] = [0.08, 0.22];
const SHUT: [f32; 2] = [0.15, 0.30];
const LOWERED: f32 = 0.4;
const WINK: [f32; 2] = [0.28, 0.60];
const APART: [f32; 2] = [0.22, 0.42];
const HAZE: [f32; 2] = [0.014, 0.022];
const SIDEWAYS: [f32; 2] = [14.0, 28.0];
const FREE: [&str; 5] = ["shift", "blink", "tongueLift", "tongueFall", "tongueSide"];
const FAINT: f32 = 0.008;
const TURN: [f32; 3] = [48.0, 27.0, 24.0];
const SLACK: f32 = 0.10;
const NECK: f32 = 0.30;
const KNEE: f32 = 0.0375;
const PAIRED: f32 = 0.5;
const LID: Noise = Noise { floor: 0.8, size: 0.06 };
const EYE: Noise = Noise { floor: 0.35, size: 0.018 };
const HEAD: [Noise; 5] = [Noise { floor: 0.5, size: 0.40 }, Noise { floor: 0.5, size: 0.40 }, Noise { floor: 0.5, size: 0.19 }, Noise { floor: 0.5, size: 0.0015 }, Noise { floor: 0.5, size: 0.006 }];
const TRUNK: Noise = Noise { floor: 0.5, size: 0.04 };
const ROOT: [Noise; 3] = [Noise { floor: 0.4, size: 0.0004 }, Noise { floor: 0.4, size: 0.0007 }, Noise { floor: 0.4, size: 0.002 }];
const DRIFT: f32 = 0.09;
const STRIDE: f32 = 0.9;
const LOW: Vec3 = Vec3::new(-0.55, -0.45, -0.90);
const HIGH: Vec3 = Vec3::new(0.55, 0.40, 0.55);
const FOG: [f32; 2] = [0.012, 0.028];
const PATIENCE: f32 = 0.5;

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
    pub tongue: Tongue,
    mimic: Mimic,
    gaps: Vec<(usize, f32)>,
    gains: Vec<(usize, f32)>,
    most: Vec<f32>,
    mouth: Vec<usize>,
    awake: Sides,
    skew: [f32; 5],
    scowl: [usize; 2],
    sidelong: Vec<(usize, f32)>,
    split: Vec<Option<usize>>,
    free: Vec<bool>,
    at: Names,
    goal: Vec<Sides>,
    face: Vec<Sides>,
    pub opened: [f32; 4],
    lids: Sides,
    wide: Sides,
    gaze: [f32; 2],
    head: [f32; 5],
    yaw: f32,
    turns: f32,
    absent: f32,
    rest: Rest,
    lips: Flow,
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
    pub fn new(shapes: &[String], mimic: Mimic) -> Self {
        let id = |name: &str| shapes.iter().position(|s| s == name).unwrap();
        let split = shapes.iter().map(|s| match s.as_bytes().last() { Some(b'L') => Some(0), Some(b'R') => Some(1), _ => None }).collect();
        let count = shapes.len();
        Self {
            tongue: Tongue::new(id),
            mimic,
            gains: GAINS.iter().filter(|(_, gain, _)| *gain > 1.0).map(|&(name, gain, _)| (id(name), gain)).collect(),
            most: shapes.iter().map(|s| GAINS.iter().find(|(name, ..)| name == s).map_or(MOST, |(_, _, most)| *most)).collect(),
            mouth: MOUTH.iter().map(|name| id(name)).collect(),
            awake: [0.0; 2],
            skew: [0.0; 5],
            sidelong: SIDELONG.iter().map(|&(name, share)| (id(name), share)).collect(),
            scowl: ["browDownL", "browDownR"].map(id),
            gaps: GAPS.iter().map(|&(name, gain)| (id(name), gain)).collect(),
            split,
            free: shapes.iter().map(|s| FREE.contains(&s.as_str())).collect(),
            at: Names { blink: id("blink"), squint: id("squint"), cheek: id("cheek"), smile: [id("smileL"), id("smileR")], jaw: id("jaw"), close: id("close"), sneer: id("sneer"), shift: id("shift"), lower: id("lowerDown"), upper: id("upperUp"), funnel: id("funnel") },
            goal: vec![[0.0; 2]; count],
            face: vec![[0.0; 2]; count],
            opened: [0.0; 4],
            lids: [0.0; 2],
            wide: [0.0; 2],
            gaze: [0.0; 2],
            head: [0.0; 5],
            yaw: 0.0,
            turns: 0.0,
            absent: f32::MAX,
            rest: Rest::default(),
            lips: Flow::new(vec![LIPS], [0, 0].into_iter()),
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
        self.mimic.calm();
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

    pub fn follow(&mut self, person: &Person, seen: Option<(&Reader, &Marks)>, hands: &[Option<Hand>; 2], hidden: f32, lids: Option<Sides>, dt: f32) {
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
        let moved: [f32; 8] = std::array::from_fn(|i| now[i] - calm[i]);
        let proud = smoothstep(-moved[1], PROUD[0], PROUD[1]);
        let lids: Sides = std::array::from_fn(|side| lids[side].max(open.lids[side] * proud));
        self.opened = [lids[0], lids[1], open.lips, marks.haze()];
        let dim = 1.0 - 0.8 * smoothstep(marks.haze(), FOG[0], FOG[1]);
        let slow = |noise: Noise| noise.thick(dim);
        let mut goal = self.mimic.read(reader, person, marks, hands, Vec2::new(BROAD as f32, TALL as f32), dim, dt);
        let least = self.scowl.map(|shape| goal[shape][0]).into_iter().fold(f32::MAX, f32::min);
        for shape in self.scowl {
            goal[shape].iter_mut().for_each(|v| *v += (least - *v) * PAIRED);
        }
        for &(shape, gain) in &self.gains {
            goal[shape].iter_mut().for_each(|v| *v *= gain * v.powi(2) / (v.powi(2) + (KNEE * (gain - 1.0)).powi(2)));
        }
        goal.as_flattened_mut().iter_mut().for_each(|v| *v *= LOUD);
        let shown = reader.shown(marks, hands, DVec2::new(BROAD as f64, TALL as f64), BORDER) as f32 * (1.0 - hidden);
        let [lips, shown] = self.lips.next(&[open.lips, shown], &[dt * dim; 2])[..] else { unreachable!() };
        for &shape in &self.mouth {
            goal[shape].iter_mut().for_each(|v| *v *= shown);
        }
        let lips = lips * shown;
        let middle = |list: &[Sides], shape: usize| list[shape][0].midpoint(list[shape][1]);
        goal[self.at.jaw] = [middle(&goal, self.at.jaw); 2];
        goal[self.at.shift] = [middle(&goal, self.at.shift); 2];
        let askew = smoothstep(goal[self.at.shift][0].abs(), ASKEW[0], ASKEW[1]);
        for &(shape, share) in &self.sidelong {
            goal[shape].iter_mut().for_each(|v| *v *= 1.0 - askew * share);
        }
        let parted = PARTED + self.gaps.iter().map(|&(shape, gain)| middle(&goal, shape) * gain).sum::<f32>();
        let wanted = SEALED + smoothstep(lips, 0.3, 1.6) * (lips.max(0.0) * 0.95 - SEALED);
        let excess = parted - wanted;
        if excess > 0.0 {
            goal[self.at.close] = [(excess / CLOSING).min(0.9); 2];
        } else {
            let lack = -excess;
            goal[self.at.jaw].iter_mut().for_each(|v| *v += lack * 0.8 / 30.0);
            goal[self.at.lower].iter_mut().for_each(|v| *v += (lack * 0.12 / 6.0).min(0.4));
            goal[self.at.upper].iter_mut().for_each(|v| *v += (lack * 0.08 / 7.9).min(0.3));
        }
        for (goal, &most) in goal.iter_mut().zip(&self.most) {
            goal.iter_mut().for_each(|v| *v = v.clamp(-most, most));
        }
        self.goal = goal;

        let veiled = reader.veiled(marks, hands, BORDER);
        let lids: Sides = std::array::from_fn(|side| {
            let other = lids[1 - side] + (self.awake[side] - lids[1 - side]) * veiled[1 - side];
            lids[side] + (other - lids[side]) * veiled[side]
        });
        let side_on = smoothstep(sway.abs().to_degrees(), SIDEWAYS[0], SIDEWAYS[1]);
        let near = lids[usize::from(sway > 0.0)];
        let lids = lids.map(|lid| lid * (1.0 - side_on) + near * side_on);
        self.skew.rotate_left(1);
        self.skew[4] = lids[0] - lids[1];
        let skew = crate::face::middle(self.skew.iter().map(|&v| f64::from(v))) as f32;
        let alone = smoothstep(skew.abs(), APART[0], APART[1]) * (1.0 - smoothstep(marks.haze(), HAZE[0], HAZE[1]));
        let lids = lids.map(|lid| lid * alone + lids[0].midpoint(lids[1]) * (1.0 - alone));
        for side in 0..2 {
            let (own, other) = (lids[side], lids[1 - side]);
            let wink = |mine: f32, theirs: f32| smoothstep(theirs - mine, WINK[0], WINK[1]) * (1.0 - smoothstep(mine, 0.45, 0.7));
            self.awake[side] += (own - self.awake[side]) * (1.0 - (-WAKING * dt).exp());
            let lid = (1.0 - ((own - OPEN[0]) / (OPEN[1] - OPEN[0])).clamp(0.0, 1.0).powf(SLIT)).max(smoothstep(self.awake[side] - own, BLINK[0], BLINK[1]) * (1.0 - smoothstep(own, DROWSY[0], DROWSY[1]))).max(wink(own, other)) * (1.0 - wink(other, own));
            let downcast = smoothstep(moved[6], DOWNCAST[0], DOWNCAST[1]) * smoothstep(own, SHUT[0], SHUT[1]);
            self.lids[side] = self.steady_lids[side].next(lid * (1.0 - LOWERED * downcast), slow(LID), dt);
            self.wide[side] = self.steady_wide[side].next(smoothstep(own, WIDE[0], WIDE[1]), slow(LID), dt);
        }
        if self.lids[0].max(self.lids[1]) < 0.55 {
            self.gaze = [self.steady_gaze[0].next((moved[5] * GLANCE).clamp(-0.6, 0.6), slow(EYE), dt), self.steady_gaze[1].next((-moved[6] * GLANCE).clamp(-0.4, 0.40), slow(EYE), dt)];
        }
        let sway = wrap(moved[0].to_radians() - self.turned()).to_degrees();
        for (i, value) in [sway, moved[1], moved[2], (moved[3] / 0.30).clamp(-1.0, 1.0), (-moved[4] / 0.35).clamp(-1.0, 1.0)].into_iter().enumerate() {
            let soft = if i < 3 { TURN[i] * (value / TURN[i]).tanh() } else { value };
            self.head[i] = self.steady_head[i].next(soft, slow(HEAD[i]), dt);
        }
        let place = Vec3::new(moved[3], -moved[7], -moved[4]) * STRIDE;
        self.place = self.steady_place.next(place.clamp(LOW, HIGH), ROOT.map(slow), dt);
    }

    pub fn update(&mut self, dt: f32) -> Mime {
        self.time += dt;
        self.breath += dt * 1.5;
        let inhale = self.breath.sin();
        if self.absent > PATIENCE {
            let ease = (-dt * 4.0).exp();
            self.goal.as_flattened_mut().iter_mut().chain(&mut self.tongue.at).chain(&mut self.lids).chain(&mut self.wide).chain(&mut self.gaze).chain(&mut self.head).for_each(|v| *v *= ease);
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
        let pinched: Sides = std::array::from_fn(|s| PINCH.iter().zip([at.cheek, at.sneer, at.smile[s]]).map(|(share, shape)| share * self.face[shape][s].max(0.0)).sum::<f32>() * (1.0 - self.lids[s]));
        let drawn: Sides = std::array::from_fn(|s| (self.lids[s] - pinched[s]).max((0.085 - 0.34 * self.wide[s]) * (1.0 - self.lids[s]) + (-self.gaze[1]).max(0.0) * 0.95 * (1.0 - GLARING * self.wide[s])));
        let mut sides = self.face.clone();
        for s in 0..2 {
            sides[at.squint][s] = (0.8 * self.face[at.squint][s] + 0.7 * self.face[at.cheek][s] + 0.44 * self.face[at.smile[s]][s]).clamp(0.0, 0.85) * (1.0 - self.lids[s]) * (1.0 - GLARING * self.wide[s]);
            let parted = self.face[at.jaw][s] + 0.5 * self.face[at.lower][s] + self.face[at.upper][s] + self.face[at.funnel][s];
            sides[at.close][s] = sides[at.close][s].max(0.10 * (1.0 - smoothstep(parted, 0.01, 0.16)));
            sides[at.sneer][s] += 0.03 * inhale.max(0.0);
        }
        sides[at.blink] = drawn;
        self.tongue.pose(&mut sides);
        for (shape, pair) in sides.iter_mut().enumerate() {
            if let Some(side) = self.split[shape] {
                *pair = [pair[side]; 2];
            }
            for value in pair.iter_mut() {
                let kept = if self.free[shape] { *value } else { value.max(0.0) };
                *value = kept.signum() * (kept.abs() - FAINT).max(0.0);
            }
        }
        let morphs = sides.iter().enumerate().map(|(shape, [a, b])| if shape == at.blink { a.max(*b) } else if a.abs() > b.abs() { *a } else { *b }).collect();
        let place = self.spring.pull(self.place, DRIFT, dt);
        let [sway, nod, lean, aside, ahead] = self.head;
        Mime { morphs, sides, eyes: [self.gaze; 2], scales: self.lids.map(|lid| 1.0 - 0.09 * smoothstep(lid, 0.55, 0.95)), pose: Pose { sway, nod, lean, aside, ahead, ..Pose::default() }, yaw: self.turned(), place }
    }
}
