use crate::{asset::Asset, skeleton::Skeleton};
use anyhow::Result;
use glam::{Mat4, Quat, Vec3};

pub mod region {
    pub const TRUNK: u16 = 1;
    pub const HEAD: u16 = 1 << 1;
    pub const ARM: [u16; 2] = [1 << 2, 1 << 3];
    pub const HAND: [u16; 2] = [1 << 4, 1 << 5];
    pub const LEGS: u16 = 1 << 6 | 1 << 7;
    pub const BODY: u16 = 0xff;
    pub const CORE: u16 = TRUNK | HEAD | LEGS;
}

const CELL: f32 = 0.034;
const SIDE: usize = 96;
pub const FAR: f32 = 0.080;
const REACH: f32 = 0.022;
const NONE: u32 = u32::MAX;

pub fn smoothstep(x: f32, low: f32, high: f32) -> f32 {
    let t = ((x - low) / (high - low)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

pub struct Hull {
    pub rest: Vec<Vec3>,
    aim: Vec<Vec3>,
    joint: Vec<[u8; 4]>,
    weight: Vec<[f32; 4]>,
    pub region: Vec<u16>,
    pub skip: Vec<u8>,
    pub points: Vec<Vec3>,
    normals: Vec<Vec3>,
    head: Vec<u32>,
    next: Vec<u32>,
    cell: Vec<u32>,
    matrices: Vec<Mat4>,
    used: Vec<usize>,
    centre: Vec3,
    pelvis: usize,
}

pub struct Touch {
    pub gap: f32,
    pub normal: Vec3,
    pub near: usize,
}

const NOTHING: Touch = Touch { gap: FAR, normal: Vec3::ZERO, near: usize::MAX };

impl Hull {
    pub fn new(asset: &Asset, skeleton: &Skeleton) -> Result<Self> {
        let (rest, aim) = (asset.triples("hull.position")?, asset.triples("hull.normal")?);
        let count = rest.len();
        let joint: Vec<[u8; 4]> = asset.bytes("hull.skinIndex")?.chunks_exact(4).map(|c| c.try_into().unwrap()).collect();
        let weight = asset.floats("hull.skinWeight")?.chunks_exact(4).map(|c| c.try_into().unwrap()).collect();
        let tags = asset.bytes("hull.region")?;
        let mut used: Vec<usize> = joint.iter().flatten().map(|&j| j as usize).collect();
        used.sort_unstable();
        used.dedup();
        let mut hull = Self {
            points: rest.clone(), normals: aim.clone(), rest, aim, joint, weight,
            region: tags.chunks_exact(2).map(|t| 1 << t[0]).collect(), skip: tags.chunks_exact(2).map(|t| t[1]).collect(),
            head: vec![NONE; SIDE.pow(3)], next: vec![NONE; count], cell: vec![NONE; count],
            matrices: vec![Mat4::IDENTITY; skeleton.bones.len()], used, centre: Vec3::Y, pelvis: skeleton.id("pelvis"),
        };
        hull.sort();
        Ok(hull)
    }

    pub fn probes(&self, mask: u16) -> Vec<usize> {
        (0..self.rest.len()).filter(|&i| self.region[i] & mask != 0).collect()
    }

    pub fn refresh(&mut self, skeleton: &Skeleton) {
        for &j in &self.used {
            self.matrices[j] = skeleton.bones[j].world * skeleton.bones[j].inverse;
        }
    }

    pub fn place(&mut self, i: usize) {
        let (mut at, mut way) = (Vec3::ZERO, Vec3::ZERO);
        for (&j, &w) in self.joint[i].iter().zip(&self.weight[i]) {
            if w != 0.0 {
                at += w * self.matrices[j as usize].transform_point3(self.rest[i]);
                way += w * self.matrices[j as usize].transform_vector3(self.aim[i]);
            }
        }
        self.points[i] = at;
        self.normals[i] = way.normalize_or_zero();
    }

    fn cell(&self, at: Vec3) -> Option<[usize; 3]> {
        let c = ((at - self.centre) / CELL).floor() + (SIDE / 2) as f32;
        (c.min_element() >= 0.0 && c.max_element() < SIDE as f32).then_some([c.x as usize, c.y as usize, c.z as usize])
    }

    pub fn sort(&mut self) {
        for &k in &self.cell {
            if k != NONE {
                self.head[k as usize] = NONE;
            }
        }
        for i in 0..self.points.len() {
            let Some([x, y, z]) = self.cell(self.points[i]) else { self.cell[i] = NONE; continue };
            let k = (x * SIDE + y) * SIDE + z;
            self.cell[i] = k as u32;
            self.next[i] = self.head[k];
            self.head[k] = i as u32;
        }
    }

    pub fn update(&mut self, skeleton: &Skeleton) {
        self.refresh(skeleton);
        self.centre = skeleton.point(self.pelvis);
        for i in 0..self.points.len() {
            self.place(i);
        }
        self.sort();
    }

    pub fn follow(&mut self, skeleton: &Skeleton, moved: &[usize]) {
        self.refresh(skeleton);
        for &i in moved {
            self.place(i);
        }
        self.sort();
    }

    fn around(&self, [x, y, z]: [usize; 3], mut visit: impl FnMut(usize)) {
        for u in x - 1..=x + 1 {
            for v in y - 1..=y + 1 {
                for w in z - 1..=z + 1 {
                    let mut i = self.head[(u * SIDE + v) * SIDE + w];
                    while i != NONE {
                        visit(i as usize);
                        i = self.next[i as usize];
                    }
                }
            }
        }
    }

    pub fn distance(&self, at: Vec3, mask: u16) -> Touch {
        let Some(cell) = self.cell(at) else { return NOTHING };
        if cell.iter().any(|&c| !(2..SIDE - 2).contains(&c)) {
            return NOTHING;
        }
        let (mut best, mut near) = (FAR * FAR, usize::MAX);
        self.around(cell, |i| {
            if self.region[i] & mask != 0 {
                let s = at.distance_squared(self.points[i]);
                if s < best {
                    (best, near) = (s, i);
                }
            }
        });
        if near == usize::MAX {
            return NOTHING;
        }
        let (r, aim) = (best.sqrt(), self.normals[near]);
        let reach = r + REACH;
        let (mut sum, mut f, mut normal) = (0.0, 0.0, Vec3::ZERO);
        self.around(cell, |i| {
            let way = self.normals[i];
            if self.region[i] & mask == 0 || way.dot(aim) < 0.35 {
                return;
            }
            let d = at - self.points[i];
            let s = d.length();
            if s <= reach {
                let g = (1.0 - s / reach).powi(2);
                sum += g;
                f += g * d.dot(way);
                normal += g * way;
            }
        });
        if sum < 1e-9 {
            return Touch { gap: (at - self.points[near]).dot(aim).max(-r), normal: aim, near };
        }
        Touch { gap: (f / sum).max(-r), normal: normal.normalize_or_zero(), near }
    }

    pub fn deepest(&mut self, probes: &[usize], mask: u16, margin: f32, aside: Vec3) -> Option<Vec3> {
        let (mut worst, mut push) = (0.0, None);
        for &i in probes {
            self.place(i);
            let touch = self.distance(self.points[i], mask);
            if margin - touch.gap > worst {
                worst = margin - touch.gap;
                let share = 1.4 * smoothstep(touch.normal.dot(aside), 0.05, 0.55);
                let way = (touch.normal + aside * share).normalize_or_zero();
                push = Some(way * worst / way.dot(touch.normal).max(0.4));
            }
        }
        push
    }
}

pub fn hinge(skeleton: &Skeleton, [upper, lower, end]: [usize; 3]) -> Vec3 {
    let [root, mid, tip] = [upper, lower, end].map(|b| skeleton.bones[b].rest.w_axis.truncate());
    skeleton.bones[upper].inverse.transform_vector3((mid - root).cross(tip - mid).normalize()).normalize()
}

pub fn fold(skeleton: &mut Skeleton, [upper, lower, end]: [usize; 3], hinge: Vec3, goal: Vec3) {
    let keep = skeleton.facing(end);
    let [root, mid, tip] = [upper, lower, end].map(|b| skeleton.point(b));
    let (u, l, held) = (root.distance(mid), mid.distance(tip), root.distance(tip));
    let (room, more) = (((u + l) * 0.999 - held).max(1e-5), root.distance(goal) - held);
    let span = held + if more > 0.0 { room * (1.0 - (-more / room).exp()) } else { more };
    let (first, second) = (mid - root, tip - mid);
    let bent = first.cross(second) / (u * l);
    let axis = (bent + skeleton.bones[upper].world.transform_vector3(hinge).normalize() * 0.15 * (1.0 - bent.length() / 0.4).max(0.0)).normalize();
    let now = std::f32::consts::PI - bent.dot(axis).atan2(first.dot(second) / (u * l));
    let want = ((u * u + l * l - span * span) / (2.0 * u * l)).clamp(-1.0, 1.0).acos();
    skeleton.spin(lower, Quat::from_axis_angle(axis, now - want));
    skeleton.refresh(lower);
    let from = (skeleton.point(end) - root).normalize();
    skeleton.spin(upper, Quat::from_rotation_arc(from, (goal - root).normalize()));
    skeleton.aim(end, keep);
    skeleton.refresh(upper);
}

pub struct Arm {
    pub bones: [usize; 3],
    pub hinge: Vec3,
    probes: Vec<usize>,
    rivals: u16,
    offset: Vec3,
    aside: Vec3,
    goal: Vec3,
    limb: Vec<usize>,
    clear: Vec<Quat>,
}

const PATIENCE: usize = 9;
const WAY: f32 = 0.25;

impl Arm {
    pub fn new(hull: &Hull, skeleton: &Skeleton, side: usize, rivals: u16) -> Self {
        let letter = ["l", "r"][side];
        let bones = ["upperarm", "lowerarm", "hand"].map(|n| skeleton.id(&format!("{n}_{letter}")));
        let [from, to] = [bones[0], bones[1]].map(|b| skeleton.bones[b].rest.w_axis.truncate());
        let along = (to - from).normalize();
        let probes = hull.probes(region::HAND[side] | region::ARM[side]).into_iter().filter(|&i| (hull.rest[i] - to).dot(along) > -0.05).collect();
        Self { bones, hinge: hinge(skeleton, bones), probes, rivals, offset: Vec3::ZERO, aside: Vec3::X * [1.0, -1.0][side], goal: Vec3::ZERO, limb: skeleton.bones[bones[0]].below.clone(), clear: vec![] }
    }

    pub fn reset(&mut self) {
        self.offset = Vec3::ZERO;
    }

    fn part(&self, hull: &mut Hull, skeleton: &mut Skeleton, mut turned: Vec3, margin: f32) -> Option<Vec3> {
        let aside = Quat::from_rotation_y(skeleton.heading) * self.aside;
        let wrist = skeleton.point(self.bones[2]);
        let poses = self.bones.map(|b| skeleton.bones[b].turn);
        for _ in 0..PATIENCE {
            if turned.length_squared() > 1e-9 {
                for (b, pose) in self.bones.iter().zip(poses) {
                    skeleton.bones[*b].turn = pose;
                }
                skeleton.refresh(self.bones[0]);
                fold(skeleton, self.bones, self.hinge, wrist + turned);
            }
            hull.refresh(skeleton);
            let Some(push) = hull.deepest(&self.probes, self.rivals, margin, aside) else { return Some(turned) };
            turned = (turned + push).clamp_length_max(WAY);
        }
        None
    }

    pub fn free(&mut self, hull: &mut Hull, skeleton: &mut Skeleton, dt: f32, margin: f32) -> bool {
        let turn = Quat::from_rotation_y(skeleton.heading);
        self.goal = skeleton.point(self.bones[2]);
        match self.part(hull, skeleton, turn * (self.offset * (-dt * 7.0).exp()), margin) {
            Some(turned) => {
                self.offset = turn.inverse() * turned;
                true
            }
            None => self.hold(hull, skeleton, margin),
        }
    }

    pub fn hold(&mut self, hull: &mut Hull, skeleton: &mut Skeleton, margin: f32) -> bool {
        for (&bone, &turn) in self.limb.iter().zip(&self.clear) {
            skeleton.bones[bone].turn = turn;
        }
        skeleton.refresh(self.bones[0]);
        let clear = self.part(hull, skeleton, Vec3::ZERO, margin).is_some();
        let turned = (skeleton.point(self.bones[2]) - self.goal).clamp_length_max(WAY);
        self.offset = Quat::from_rotation_y(-skeleton.heading) * turned;
        clear
    }

    pub fn keep(&mut self, skeleton: &Skeleton) {
        self.clear.clear();
        self.clear.extend(self.limb.iter().map(|&b| skeleton.bones[b].turn));
    }
}

const WIDE: usize = 72;
const TALL: usize = 96;
const GRAIN: f32 = 0.02;
const RISE: f32 = 90.0;
const FALL: f32 = 12.0;

pub struct Veil {
    points: Vec<usize>,
    depth: Vec<f32>,
    soft: Vec<f32>,
    kept: Vec<f32>,
    sin: f32,
    cos: f32,
    side: f32,
    low: f32,
    open: f32,
}

impl Veil {
    pub fn new(hull: &Hull, skip: u8) -> Self {
        let blank = vec![0.0; WIDE * TALL];
        Self { points: (0..hull.rest.len()).filter(|&i| hull.skip[i] & skip == 0).collect(), depth: blank.clone(), soft: blank.clone(), kept: vec![f32::NAN; WIDE * TALL], sin: 0.0, cos: 1.0, side: 0.0, low: 0.0, open: 0.0 }
    }

    pub fn forget(&mut self) {
        self.kept.fill(f32::NAN);
    }

    pub fn sort(&mut self, hull: &Hull, heading: f32, at: Vec3, dt: f32) {
        (self.sin, self.cos) = heading.sin_cos();
        let (sin, cos) = (self.sin, self.cos);
        (self.side, self.low, self.open) = (at.x * cos - at.z * sin, at.y - 0.06, at.x * sin + at.z * cos - 0.10);
        self.depth.fill(self.open);
        for &i in &self.points {
            let p = hull.points[i];
            let (u, w, back) = ((p.x * cos - p.z * sin - self.side) / GRAIN + (WIDE / 2) as f32, (p.y - self.low) / GRAIN, p.x * sin + p.z * cos);
            if u < 1.0 || w < 1.0 || u >= (WIDE - 2) as f32 || w >= (TALL - 2) as f32 {
                continue;
            }
            let k = w as usize * WIDE + u as usize;
            for n in [k, k + 1, k + WIDE, k + WIDE + 1] {
                self.depth[n] = self.depth[n].max(back);
            }
        }
        for pass in 0..10 {
            self.soft.copy_from_slice(&self.depth);
            let from = &self.soft;
            for w in 1..TALL - 1 {
                for k in w * WIDE + 1..w * WIDE + WIDE - 1 {
                    let beside = [from[k - 1], from[k + 1], from[k - WIDE], from[k + WIDE]];
                    self.depth[k] = if pass < 4 {
                        beside.into_iter().fold(from[k], f32::max)
                    } else {
                        (4.0 * from[k] + 2.0 * beside.iter().sum::<f32>() + from[k - WIDE - 1] + from[k - WIDE + 1] + from[k + WIDE - 1] + from[k + WIDE + 1]) / 16.0
                    };
                }
            }
        }
        let (rise, fall) = (1.0 - (-RISE * dt).exp(), 1.0 - (-FALL * dt).exp());
        for (depth, kept) in self.depth.iter_mut().zip(&mut self.kept) {
            let above = *depth - self.open;
            let gap = above - *kept;
            *kept = if gap.is_nan() { above } else { *kept + gap * if gap < 0.0 { fall } else { rise } };
            *depth = self.open + *kept;
        }
    }

    pub fn need(&self, p: Vec3, margin: f32) -> f32 {
        let u = ((p.x * self.cos - p.z * self.sin - self.side) / GRAIN + (WIDE / 2) as f32 - 0.5).clamp(0.0, WIDE as f32 - 1.001);
        let w = ((p.y - self.low) / GRAIN - 0.5).clamp(0.0, TALL as f32 - 1.001);
        let (s, t, k) = (u.fract(), w.fract(), w as usize * WIDE + u as usize);
        let d = &self.depth;
        (d[k] * (1.0 - s) + d[k + 1] * s) * (1.0 - t) + (d[k + WIDE] * (1.0 - s) + d[k + WIDE + 1] * s) * t + margin - p.x * self.sin - p.z * self.cos
    }

    pub fn back(&self) -> Vec3 {
        Vec3::new(self.sin, 0.0, self.cos)
    }
}
