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
    pub const HELM: u16 = 1 << 8;
}

const CELL: f32 = 0.034;
const SIDE: usize = 96;
pub const FAR: f32 = 0.080;
const REACH: f32 = 0.022;
const SPARSE: f32 = 0.030;
const NEAREST: f32 = 0.022;
const CROWD: usize = 512;
const NONE: u32 = u32::MAX;

pub fn smoothstep(x: f32, low: f32, high: f32) -> f32 {
    let t = ((x - low) / (high - low)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

pub struct Hull {
    pub rest: Vec<Vec3>,
    pub aim: Vec<Vec3>,
    joint: Vec<[u8; 4]>,
    weight: Vec<[f32; 4]>,
    pub region: Vec<u16>,
    pub skip: Vec<u8>,
    pub points: Vec<Vec3>,
    normals: Vec<Vec3>,
    head: Vec<u32>,
    next: Vec<u32>,
    cell: Vec<u32>,
    kinds: Vec<u16>,
    room: Vec<(Vec3, f32)>,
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
            head: vec![NONE; SIDE.pow(3)], next: vec![NONE; count], cell: vec![NONE; count], kinds: vec![0; SIDE.pow(3)], room: vec![(Vec3::ZERO, 0.0); count],
            matrices: vec![Mat4::IDENTITY; skeleton.bones.len()], used, centre: Vec3::Y, pelvis: skeleton.id("pelvis"),
        };
        hull.sort();
        Ok(hull)
    }

    pub fn crown(&mut self, bone: usize, points: &[Vec3], aims: &[Vec3]) {
        let bare = self.region.iter().position(|&region| region == region::HELM).unwrap_or(self.rest.len());
        let count = bare + points.len();
        self.head.fill(NONE);
        self.kinds.fill(0);
        self.rest.truncate(bare);
        self.rest.extend(points);
        self.aim.truncate(bare);
        self.aim.extend(aims);
        self.points.resize(count, Vec3::ZERO);
        self.normals.resize(count, Vec3::ZERO);
        self.next.resize(count, NONE);
        self.cell.fill(NONE);
        self.cell.resize(count, NONE);
        self.room.resize(count, (Vec3::ZERO, 0.0));
        self.joint.truncate(bare);
        self.joint.resize(count, [bone as u8, 0, 0, 0]);
        self.weight.truncate(bare);
        self.weight.resize(count, [1.0, 0.0, 0.0, 0.0]);
        self.region.truncate(bare);
        self.region.resize(count, region::HELM);
        self.skip.truncate(bare);
        self.skip.resize(count, u8::MAX);
    }

    pub fn probes(&self, mask: u16) -> Vec<usize> {
        (0..self.rest.len()).filter(|&i| self.region[i] & mask != 0).collect()
    }

    fn around_bone<'a>(&'a self, skeleton: &'a Skeleton, bone: usize) -> impl Iterator<Item = (f32, f32)> + 'a {
        let rest = &skeleton.bones[bone].rest;
        let (from, along) = (rest.w_axis.truncate(), rest.y_axis.truncate().normalize());
        let owned = move |i: &usize| self.joint[*i].iter().zip(&self.weight[*i]).any(|(&j, &w)| j as usize == bone && w > 0.6);
        (0..self.rest.len()).filter(owned).map(move |i| { let off = self.rest[i] - from; let far = off.dot(along); (far, (off - along * far).length()) })
    }

    pub fn girth(&self, skeleton: &Skeleton, bone: usize) -> f32 {
        let mut list: Vec<f32> = self.around_bone(skeleton, bone).map(|(_, r)| r).collect();
        let middle = list.len() / 2;
        *list.select_nth_unstable_by(middle, f32::total_cmp).1
    }

    pub fn reach(&self, skeleton: &Skeleton, bone: usize) -> f32 {
        self.around_bone(skeleton, bone).map(|(far, _)| far).fold(0.0, f32::max)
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
                self.kinds[k as usize] = 0;
            }
        }
        for i in 0..self.points.len() {
            let Some([x, y, z]) = self.cell(self.points[i]) else { self.cell[i] = NONE; continue };
            let k = (x * SIDE + y) * SIDE + z;
            self.cell[i] = k as u32;
            self.next[i] = self.head[k];
            self.head[k] = i as u32;
            self.kinds[k] |= self.region[i];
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

    pub fn distance(&self, at: Vec3, mask: u16) -> Touch {
        let Some([x, y, z]) = self.cell(at) else { return NOTHING };
        if [x, y, z].iter().any(|&c| !(2..SIDE - 2).contains(&c)) {
            return NOTHING;
        }
        let mut around = Vec::with_capacity(CROWD);
        let (mut best, mut near) = (FAR * FAR, usize::MAX);
        for u in x - 1..=x + 1 {
            for v in y - 1..=y + 1 {
                for k in (u * SIDE + v) * SIDE + z - 1..=(u * SIDE + v) * SIDE + z + 1 {
                    if self.kinds[k] & mask == 0 {
                        continue;
                    }
                    let mut i = self.head[k];
                    while i != NONE {
                        if self.region[i as usize] & mask != 0 {
                            let s = at.distance_squared(self.points[i as usize]);
                            around.push((s, i));
                            if s < best {
                                (best, near) = (s, i as usize);
                            }
                        }
                        i = self.next[i as usize];
                    }
                }
            }
        }
        if near == usize::MAX {
            return NOTHING;
        }
        let (r, aim) = (best.sqrt(), self.normals[near]);
        let reach = r + REACH;
        let (mut sum, mut f, mut normal) = (0.0, 0.0, Vec3::ZERO);
        for (s, i) in around {
            let s: f32 = s.sqrt();
            let way = self.normals[i as usize];
            if s <= reach && way.dot(aim) >= 0.35 {
                let g = (1.0 - s / reach).powi(2);
                sum += g;
                f += g * (at - self.points[i as usize]).dot(way);
                normal += g * way;
            }
        }
        if sum < 1e-9 {
            return Touch { gap: (at - self.points[near]).dot(aim).max(-r), normal: aim, near };
        }
        Touch { gap: (f / sum).max(-r), normal: normal.normalize_or_zero(), near }
    }

    pub fn touch(&self, at: Vec3, mask: u16) -> Touch {
        let touch = self.distance(at, mask);
        let far = self.points.get(touch.near).map_or(0.0, |near| near.distance(at));
        let astray = far > SPARSE && touch.gap.abs() < far / 2.0;
        Touch { gap: if astray { (far * far - SPARSE * SPARSE).sqrt().max(touch.gap.abs()) } else { touch.gap }, ..touch }
    }

    fn renew(&mut self) {
        self.room.fill((Vec3::ZERO, 0.0));
    }

    fn intrusion(&mut self, i: usize, rivals: &[u16], margin: fn(u16) -> f32) -> Option<(f32, Touch)> {
        self.place(i);
        let (at, (from, room)) = (self.points[i], self.room[i]);
        if from.distance(at) < room {
            return None;
        }
        let (mut free, mut deepest) = (CELL, None);
        for &rival in rivals {
            let touch = self.touch(at, rival);
            let (margin, far) = self.region.get(touch.near).map_or((0.0, CELL), |&near| (margin(near), self.points[touch.near].distance(at)));
            let depth = margin - touch.gap;
            free = free.min(if depth < 0.0 { far } else { NEAREST });
            if depth > deepest.as_ref().map_or(0.0, |&(most, _)| most) {
                deepest = Some((depth, touch));
            }
        }
        self.room[i] = (at, free - NEAREST);
        deepest
    }

    fn fits(&mut self, probes: &[usize], rivals: &[u16], margin: fn(u16) -> f32) -> bool {
        probes.iter().all(|&i| self.intrusion(i, rivals, margin).is_none())
    }

    pub fn deepest(&mut self, probes: &[usize], rivals: &[u16], margin: fn(u16) -> f32, aside: Vec3) -> Option<Vec3> {
        let (mut worst, mut push) = (0.0, None);
        for &i in probes {
            let Some((depth, touch)) = self.intrusion(i, rivals, margin) else { continue };
            if depth > worst {
                worst = depth;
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

fn fold(skeleton: &mut Skeleton, [upper, lower, end]: [usize; 3], hinge: Vec3, goal: Vec3) {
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
    rivals: &'static [u16],
    offset: Vec3,
    aside: Vec3,
    goal: Vec3,
    aim: Vec3,
    stuck: f32,
    pub touch: f32,
    limb: Vec<usize>,
    clear: Vec<Quat>,
    calm: Vec<Quat>,
}

const PATIENCE: usize = 9;
const WAY: f32 = 0.25;
const EASE: f32 = 5.0;
const HALVES: usize = 4;
const RETREAT: usize = 16;
const BRISK: f32 = 1.1;
const DRIFT: f32 = 0.5;
const LEEWAY: f32 = 0.02;
const WAIT: f32 = 0.2;

struct Stand {
    wrist: Vec3,
    poses: [Quat; 3],
}

impl Arm {
    pub fn new(hull: &Hull, skeleton: &Skeleton, side: usize, rivals: &'static [u16]) -> Self {
        let letter = ["l", "r"][side];
        let bones = ["upperarm", "lowerarm", "hand"].map(|n| skeleton.id(&format!("{n}_{letter}")));
        let [from, to] = [bones[0], bones[1]].map(|b| skeleton.bones[b].rest.w_axis.truncate());
        let along = (to - from).normalize();
        let probes = hull.probes(region::HAND[side] | region::ARM[side]).into_iter().filter(|&i| (hull.rest[i] - to).dot(along) > -0.05).collect();
        Self { bones, hinge: hinge(skeleton, bones), probes, rivals, offset: Vec3::ZERO, aside: Vec3::X * [1.0, -1.0][side], goal: Vec3::ZERO, aim: Vec3::ZERO, stuck: 0.0, touch: 0.0, limb: skeleton.bones[bones[0]].below.clone(), clear: vec![], calm: vec![] }
    }

    pub fn reset(&mut self) {
        self.offset = Vec3::ZERO;
    }

    fn stand(&self, skeleton: &Skeleton) -> Stand {
        Stand { wrist: skeleton.point(self.bones[2]), poses: self.bones.map(|b| skeleton.bones[b].turn) }
    }

    fn shift(&self, hull: &mut Hull, skeleton: &mut Skeleton, stand: &Stand, turned: Vec3) {
        for (&bone, &pose) in self.bones.iter().zip(&stand.poses) {
            skeleton.bones[bone].turn = pose;
        }
        skeleton.refresh(self.bones[0]);
        if turned.length_squared() > 1e-9 {
            fold(skeleton, self.bones, self.hinge, stand.wrist + turned);
        }
        hull.refresh(skeleton);
    }

    fn fits(&self, hull: &mut Hull, skeleton: &mut Skeleton, stand: &Stand, turned: Vec3, margin: fn(u16) -> f32) -> bool {
        self.shift(hull, skeleton, stand, turned);
        hull.fits(&self.probes, self.rivals, margin)
    }

    fn push(&self, hull: &mut Hull, skeleton: &mut Skeleton, stand: &Stand, turned: Vec3, margin: fn(u16) -> f32) -> Option<Vec3> {
        self.shift(hull, skeleton, stand, turned);
        hull.deepest(&self.probes, self.rivals, margin, Quat::from_rotation_y(skeleton.heading) * self.aside * (1.0 - self.touch))
    }

    fn part(&self, hull: &mut Hull, skeleton: &mut Skeleton, mut turned: Vec3, margin: fn(u16) -> f32) -> Option<Vec3> {
        let stand = self.stand(skeleton);
        for _ in 0..PATIENCE {
            let Some(push) = self.push(hull, skeleton, &stand, turned, margin) else { return Some(turned) };
            turned = (turned + push).clamp_length_max(WAY);
        }
        None
    }

    fn ease(&self, hull: &mut Hull, skeleton: &mut Skeleton, last: Vec3, dt: f32, margin: fn(u16) -> f32) -> Option<Vec3> {
        let stand = self.stand(skeleton);
        let (mut least, mut most) = ((-dt * EASE).exp(), 1.0);
        if self.fits(hull, skeleton, &stand, last * least, margin) {
            return Some(last * least);
        }
        if self.fits(hull, skeleton, &stand, last, margin) {
            for _ in 0..HALVES {
                let middle = (least + most) / 2.0;
                if self.fits(hull, skeleton, &stand, last * middle, margin) { most = middle } else { least = middle }
            }
            self.shift(hull, skeleton, &stand, last * most);
            return Some(last * most);
        }
        self.shift(hull, skeleton, &stand, Vec3::ZERO);
        self.part(hull, skeleton, last, margin)
    }

    pub fn free(&mut self, hull: &mut Hull, skeleton: &mut Skeleton, dt: f32, margin: fn(u16) -> f32) -> bool {
        let turn = Quat::from_rotation_y(skeleton.heading);
        self.goal = skeleton.point(self.bones[2]);
        let aim = turn.inverse() * (self.goal - skeleton.point(self.bones[0]));
        let stride = aim.distance(self.aim) * BRISK + DRIFT * dt;
        self.aim = aim;
        hull.renew();
        let solved = self.ease(hull, skeleton, turn * self.offset, dt, margin);
        if let Some(turned) = solved {
            self.offset = turn.inverse() * turned;
        }
        if self.clear.is_empty() {
            return solved.is_some();
        }
        let found: Vec<Quat> = self.limb.iter().map(|&b| skeleton.bones[b].turn).collect();
        if self.glide(hull, skeleton, &found, stride, margin) {
            self.stuck = 0.0;
            return true;
        }
        self.stuck += dt;
        self.stuck > WAIT && self.glide(hull, skeleton, &self.lowered(), stride, margin) || self.hold(hull, skeleton, margin)
    }

    fn wear(&self, skeleton: &mut Skeleton, from: &[Quat], to: &[Quat], share: f32) {
        for ((&bone, from), &to) in self.limb.iter().zip(from).zip(to) {
            skeleton.bones[bone].turn = if self.bones.contains(&bone) { from.slerp(to, share) } else { to };
        }
        skeleton.refresh(self.bones[0]);
    }

    fn lowered(&self) -> Vec<Quat> {
        self.limb.iter().zip(self.clear.iter().zip(&self.calm)).map(|(bone, (&clear, &calm))| if self.bones.contains(bone) { calm } else { clear }).collect()
    }

    fn glide(&self, hull: &mut Hull, skeleton: &mut Skeleton, goal: &[Quat], stride: f32, margin: fn(u16) -> f32) -> bool {
        self.wear(skeleton, &self.clear, goal, 1.0);
        let there = skeleton.point(self.bones[2]);
        self.wear(skeleton, &self.clear, goal, 0.0);
        let here = skeleton.point(self.bones[2]);
        let share = (stride / here.distance(there).max(1e-6)).min(1.0);
        [1.0, 0.5, 0.25].into_iter().any(|part| {
            self.wear(skeleton, &self.clear, goal, share * part);
            self.part(hull, skeleton, Vec3::ZERO, margin).is_some() && {
                let at = skeleton.point(self.bones[2]);
                at.distance(here) < stride * 2.0 + LEEWAY && at.distance(there) <= here.distance(there) + 1e-4
            }
        })
    }

    pub fn stray(&self, skeleton: &Skeleton) -> Vec3 {
        skeleton.point(self.bones[2]) - self.goal
    }

    pub fn nudge(&self, skeleton: &mut Skeleton, by: Vec3) {
        fold(skeleton, self.bones, self.hinge, skeleton.point(self.bones[2]) + by);
    }

    pub fn clear(&self, hull: &mut Hull, margin: fn(u16) -> f32) -> bool {
        hull.renew();
        hull.fits(&self.probes, self.rivals, margin)
    }

    pub fn relax(&mut self, skeleton: &Skeleton) {
        self.calm.clear();
        self.calm.extend(self.limb.iter().map(|&b| skeleton.bones[b].turn));
    }

    pub fn hold(&mut self, hull: &mut Hull, skeleton: &mut Skeleton, margin: fn(u16) -> f32) -> bool {
        let lowered = self.lowered();
        hull.renew();
        let clear = (0..=RETREAT).any(|step| {
            self.wear(skeleton, &self.clear, &lowered, (step as f32 / RETREAT as f32).powi(2));
            self.part(hull, skeleton, Vec3::ZERO, margin).is_some()
        });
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
