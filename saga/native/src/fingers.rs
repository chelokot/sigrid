use crate::{contact::{Hull, smoothstep}, hands::JOINTS, loot, skeleton::Skeleton, steady::{Noise, Steady, Steady3}};
use glam::{FloatExt, Mat3, Quat, Vec3};
use std::collections::HashMap;

const NAMES: [&str; 4] = ["index", "middle", "ring", "pinky"];
const CURL: Noise = Noise { floor: 0.8, size: 0.035 };
const SPREAD: Noise = Noise { floor: 0.6, size: 0.018 };
const THUMB: Noise = Noise { floor: 0.8, size: 0.026 };
const BENDS: [[f32; 2]; 3] = [[-0.35, 1.45], [0.03, 1.75], [0.0, 1.05]];
const SPREADS: [[f32; 2]; 4] = [[-0.12, 0.40], [-0.17, 0.14], [-0.28, 0.10], [-0.62, 0.05]];
const BESIDE: [f32; 3] = [0.035, 0.035, 0.05];
const OPEN: Vec3 = Vec3::new(0.80, 0.55, 0.12);
const TOUCH: f32 = 0.0015;
const FIST: [f32; 3] = [1.40, 1.72, 1.00];
const CLENCHED: [f32; 2] = [2.2, 2.9];
const CLOSED: [f32; 2] = [1.6, 2.2];
const ACROSS: [Vec3; 3] = [Vec3::new(0.47, 0.47, 0.75), Vec3::new(0.13, 0.80, 0.59), Vec3::new(-0.74, 0.26, 0.62)];
const UPON: [f32; 2] = [0.030, 0.050];
const PINCH: Noise = Noise { floor: 1.5, size: 0.06 };
const NEAR: [f32; 2] = [0.030, 0.052];
const GAP: Noise = Noise { floor: 1.5, size: 0.002 };
const MEET: f32 = 0.022;
const CURLED: [f32; 2] = [2.3, 2.7];
const CLOSER: usize = 4;

#[derive(Clone, Copy)]
pub struct Grip {
    bends: [[f32; 3]; 4],
    spreads: [f32; 4],
    thumb: [Vec3; 3],
    pinch: [f32; 4],
    gap: f32,
}

impl Default for Grip {
    fn default() -> Self {
        Self { bends: [[0.2; 3]; 4], spreads: [0.0; 4], thumb: [Vec3::Y; 3], pinch: [0.0; 4], gap: 0.0 }
    }
}

#[derive(Default)]
pub struct Feel {
    bends: [[Steady; 3]; 4],
    spreads: [Steady; 4],
    thumb: [Steady3; 3],
    pinch: [Steady; 4],
    gap: Steady,
}

fn wrap(angle: f32) -> f32 {
    (angle + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI
}

pub fn inward(side: usize) -> f32 {
    [-1.0, 1.0][side]
}

impl Feel {
    pub fn follow(&mut self, solid: &[Vec3; JOINTS], palm: Mat3, side: usize, trust: f32, dt: f32) -> Grip {
        let way = |from: usize| palm.transpose() * (solid[from + 1] - solid[from]).normalize();
        let mut grip = Grip::default();
        let mut nearest = f32::MAX;
        let bent = [0, 1, 2, 3].map(|finger| {
            let ways = [0, 1, 2].map(|k| way(5 + finger * 4 + k));
            let raw = ways[0].x.atan2(ways[0].y.hypot(ways[0].z));
            let across = |v: Vec3| (inward(side) * v.z).atan2(v.y * raw.cos() + v.x * raw.sin());
            let turns = ways.map(across);
            let bends = [turns[0], wrap(turns[1] - turns[0]), wrap(turns[2] - turns[1])];
            (raw, std::array::from_fn::<f32, 3, _>(|k| bends[k].clamp(BENDS[k][0], BENDS[k][1])))
        });
        let fist = smoothstep(bent.iter().map(|(_, bends)| bends.iter().sum()).fold(f32::MAX, f32::min), CLOSED[0], CLOSED[1]);
        for (finger, (raw, bends)) in bent.into_iter().enumerate() {
            let curl = bends.iter().sum::<f32>();
            let clenched = smoothstep(curl, CLENCHED[0], CLENCHED[1]).max(fist);
            for k in 0..3 {
                let bend = bends[k] + (FIST[k] - bends[k]).max(0.0) * clenched;
                grip.bends[finger][k] = self.bends[finger][k].next(bend, CURL.thick(trust), dt);
            }
            let apart = solid[4].distance(solid[8 + finger * 4]);
            let pinch = (1.0 - fist) * (1.0 - smoothstep(apart, NEAR[0], NEAR[1])) * (1.0 - smoothstep(curl, CURLED[0], CURLED[1]));
            grip.pinch[finger] = self.pinch[finger].next(pinch, PINCH.thick(trust), dt);
            nearest = nearest.min(apart);
            let spread = raw.clamp(SPREADS[finger][0], SPREADS[finger][1]) * (1.0 - smoothstep(bends[0], 0.7, 1.4));
            grip.spreads[finger] = self.spreads[finger].next(spread, SPREAD.thick(trust), dt);
        }
        grip.gap = self.gap.next((nearest - MEET).max(0.0), GAP, dt);
        grip.spreads[0] = grip.spreads[0].max(grip.spreads[1] + BESIDE[0]);
        grip.spreads[2] = grip.spreads[2].min(grip.spreads[1] - BESIDE[1]);
        grip.spreads[3] = grip.spreads[3].min(grip.spreads[2] - BESIDE[2]);
        let over = fist * (1.0 - smoothstep([6, 7, 10, 11].map(|j| solid[4].distance(solid[j])).into_iter().fold(f32::MAX, f32::min), UPON[0], UPON[1]));
        let across = |k: usize| way(1 + k).lerp(ACROSS[k] * Vec3::new(1.0, 1.0, inward(side)), over);
        grip.thumb = std::array::from_fn(|k| self.thumb[k].next(across(k), [THUMB.thick(trust); 3], dt).normalize());
        grip
    }
}

pub struct Fingers {
    hand: usize,
    side: usize,
    long: [[usize; 3]; 4],
    thumb: [usize; 3],
    home: [[Mat3; 3]; 4],
    rest: [[Quat; 3]; 4],
    tips: [f32; 5],
    radii: [[f32; 3]; 5],
}

fn basis(along: Vec3, hinge: Vec3) -> Mat3 {
    let hinge = hinge.reject_from_normalized(along).normalize();
    Mat3::from_cols(along, hinge, along.cross(hinge))
}

fn plane(spread: f32, side: usize) -> [Vec3; 3] {
    let (ahead, down) = (Vec3::new(spread.sin(), spread.cos(), 0.0), Vec3::Z * inward(side));
    [ahead, down, ahead.cross(down)]
}

fn apart([a, b]: [Vec3; 2], [c, d]: [Vec3; 2]) -> f32 {
    let (u, v, w) = (b - a, d - c, a - c);
    let (uu, uv, vv, uw, vw) = (u.length_squared(), u.dot(v), v.length_squared(), u.dot(w), v.dot(w));
    let det = uu * vv - uv * uv;
    let mut s = if det > 1e-12 { ((uv * vw - vv * uw) / det).clamp(0.0, 1.0) } else { 0.0 };
    let t = ((uv * s + vw) / vv).clamp(0.0, 1.0);
    s = ((uv * t - uw) / uu).clamp(0.0, 1.0);
    (w + u * s - v * t).length()
}

impl Fingers {
    pub fn new(hull: &Hull, skeleton: &Skeleton, side: usize, palm: Mat3) -> Self {
        let letter = ["l", "r"][side];
        let id = |name: &str, k: usize| skeleton.id(&format!("{name}_0{k}_{letter}"));
        let long = NAMES.map(|name| [1, 2, 3].map(|k| id(name, k)));
        let thumb = [1, 2, 3].map(|k| id("thumb", k));
        let rest = long.map(|bones| bones.map(|b| Quat::from_mat4(&skeleton.bones[b].rest)));
        let home = long.map(|bones| {
            let first = palm.transpose() * skeleton.bones[bones[0]].rest.y_axis.truncate().normalize();
            let [_, _, hinge] = plane(first.x.atan2(first.y.hypot(first.z)), side);
            bones.map(|b| basis(skeleton.bones[b].rest.y_axis.truncate().normalize(), palm * hinge))
        });
        let all = [thumb, long[0], long[1], long[2], long[3]];
        let sizes = all.map(|bones| bones.map(|b| hull.girth(skeleton, b)));
        let tips = all.map(|bones| hull.reach(skeleton, bones[2]));
        Self { hand: skeleton.id(&format!("hand_{letter}")), side, long, thumb, home, rest, tips, radii: sizes }
    }

    pub fn hold(&self, skeleton: &mut Skeleton, turns: &HashMap<String, Vec3>, share: f32) {
        for (finger, bones) in ["thumb"].iter().chain(&NAMES).zip([&self.thumb].into_iter().chain(&self.long)) {
            for (k, &bone) in bones.iter().enumerate() {
                let rest = Quat::from_mat4(&skeleton.bones[bone].rest);
                let held = skeleton.bones[bone].home.1 * rest.inverse() * loot::turned(turns[&format!("{finger}_0{}", k + 1)], self.side) * rest;
                skeleton.bones[bone].turn = skeleton.bones[bone].turn.slerp(held, share);
            }
        }
        skeleton.refresh(self.hand);
    }

    pub fn all(&self) -> impl Iterator<Item = usize> + '_ {
        self.thumb.iter().chain(self.long.as_flattened()).copied()
    }

    pub fn roots(&self) -> impl Iterator<Item = usize> + '_ {
        self.long.iter().map(|bones| bones[0])
    }

    pub fn parts(&self, skeleton: &Skeleton, finger: usize) -> [([Vec3; 2], f32); 3] {
        let bones = if finger == 0 { self.thumb } else { self.long[finger - 1] };
        let at = bones.map(|b| skeleton.point(b));
        let tip = at[2] + skeleton.bones[bones[2]].world.y_axis.truncate().normalize() * (self.tips[finger] - self.radii[finger][2]).max(0.002);
        [([at[0], at[1]], self.radii[finger][0]), ([at[1], at[2]], self.radii[finger][1]), ([at[2], tip], self.radii[finger][2])]
    }

    pub fn tip(&self, skeleton: &Skeleton, finger: usize) -> Vec3 {
        self.parts(skeleton, finger)[2].0[1]
    }

    fn between(&self, skeleton: &Skeleton, a: usize, b: usize) -> f32 {
        let (first, second) = (self.parts(skeleton, a), self.parts(skeleton, b));
        let from = usize::from(a == 0);
        first[from..].iter().flat_map(|&(s, r)| second.iter().map(move |&(t, q)| apart(s, t) - r - q)).fold(f32::MAX, f32::min)
    }

    pub fn tightest(&self, skeleton: &Skeleton) -> [f32; 2] {
        let thumb = (1..5).map(|b| self.between(skeleton, 0, b)).fold(f32::MAX, f32::min);
        let long = (1..5).flat_map(|a| (a + 1..5).map(move |b| (a, b))).map(|(a, b)| self.between(skeleton, a, b)).fold(f32::MAX, f32::min);
        [thumb, long]
    }

    pub fn close(&self, skeleton: &mut Skeleton, world: Mat3, grip: &Grip) {
        for (finger, bones) in self.long.iter().enumerate() {
            let [ahead, down, hinge] = plane(grip.spreads[finger], self.side);
            let mut turned = 0.0;
            for (k, &bone) in bones.iter().enumerate() {
                turned += grip.bends[finger][k];
                let now = basis(ahead * turned.cos() + down * turned.sin(), hinge);
                skeleton.aim(bone, Quat::from_mat3(&(world * now * self.home[finger][k].transpose())) * self.rest[finger][k]);
            }
        }
        skeleton.refresh(self.hand);
        let calm = self.thumb.map(|b| skeleton.bones[b].turn);
        let open = OPEN * Vec3::new(1.0, 1.0, inward(self.side));
        let pose = |skeleton: &mut Skeleton, away: f32| {
            for (k, &bone) in self.thumb.iter().enumerate() {
                skeleton.bones[bone].turn = calm[k];
            }
            skeleton.refresh(self.thumb[0]);
            for (k, &bone) in self.thumb.iter().enumerate() {
                let goal = grip.thumb[k].lerp(open, away).normalize();
                let now = skeleton.bones[bone].world.y_axis.truncate().normalize();
                skeleton.spin(bone, Quat::from_rotation_arc(now, world * goal));
                skeleton.refresh(bone);
            }
            (1..5).map(|b| self.between(skeleton, 0, b)).fold(f32::MAX, f32::min) >= TOUCH
        };
        if !pose(skeleton, 0.0) {
            let (mut low, mut high) = (0.0, 1.0);
            for _ in 0..6 {
                let middle = (low + high) / 2.0;
                if pose(skeleton, middle) { high = middle } else { low = middle }
            }
            pose(skeleton, high);
        }
        let (finger, share) = grip.pinch.into_iter().enumerate().fold((0, 0.0), |most, now| if now.1 > most.1 { now } else { most });
        if share > 0.0 {
            self.pinch(skeleton, finger, share, grip.gap);
        }
    }

    fn pinch(&self, skeleton: &mut Skeleton, finger: usize, share: f32, gap: f32) {
        let roots = [self.thumb[0], self.long[finger][0]];
        let calm = roots.map(|b| skeleton.bones[b].turn);
        let room = self.radii[0][2] + self.radii[finger + 1][2] + TOUCH + gap;
        let free = self.tightest(skeleton).into_iter().fold(0.0, f32::min);
        let mut meet = |share: f32| {
            for (bone, calm) in roots.into_iter().zip(calm) {
                skeleton.bones[bone].turn = calm;
                skeleton.refresh(bone);
            }
            let goal = room.lerp(self.tip(skeleton, 0).distance(self.tip(skeleton, finger + 1)), 1.0 - share);
            for _ in 0..CLOSER {
                let ends = [self.tip(skeleton, 0), self.tip(skeleton, finger + 1)];
                let way = ends[1] - ends[0];
                let step = way.normalize() * (way.length() - goal).max(0.0) / 2.0;
                for ((bone, tip), step) in roots.into_iter().zip(ends).zip([step, -step]) {
                    let root = skeleton.point(bone);
                    skeleton.spin(bone, Quat::from_rotation_arc((tip - root).normalize(), (tip + step - root).normalize()));
                    skeleton.refresh(bone);
                }
            }
            self.tightest(skeleton).into_iter().fold(f32::MAX, f32::min) >= free
        };
        if meet(share) {
            return;
        }
        let (mut low, mut high) = (0.0, share);
        for _ in 0..4 {
            let middle = (low + high) / 2.0;
            if meet(middle) { low = middle } else { high = middle }
        }
        meet(low);
    }
}
