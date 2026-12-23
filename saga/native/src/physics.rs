use crate::{contact::{Hull, region, smoothstep}, skeleton::Skeleton};
use glam::{Mat4, Quat, Vec3};

const GRAVITY: f32 = -9.81;
const GRIP: f32 = 14.0;
const KNIT: f32 = 40.0;
const SQUEEZE: f32 = 0.45;
const THIN: f32 = 0.02;
const LOFT: f32 = 2.5;

pub struct Wind {
    pub base: Vec3,
    pub gust: f32,
    pub time: f32,
}

impl Wind {
    pub fn at(&self, p: Vec3) -> Vec3 {
        let (t, Vec3 { x, y, z }) = (self.time, p);
        let g = 0.55 + 0.45 * (t * 1.3 + x * 0.7).sin() * (t * 0.47 + z * 0.4 + 1.3).sin() + 0.25 * (t * 3.7 + x * 2.1 + y * 1.4).sin();
        self.base * (1.0 + self.gust * (g * 2.0 - 1.0)) + Vec3::new((t * 2.3 + y * 3.0).sin(), 0.3 * (t * 3.1 + x * 4.0).sin(), (t * 1.9 + x * 3.0).cos()) * 0.35 * self.gust * self.base.length()
    }
}

pub struct Strand {
    pub pull: [f32; 2],
    pub air: f32,
    pub margin: f32,
    pub reach: f32,
    pub lay: f32,
}

const DAMPING: f32 = 0.7;

pub struct Chain {
    bones: Vec<usize>,
    anchors: [usize; 2],
    homes: Vec<Vec3>,
    pull: Vec<f32>,
    reach: Vec<f32>,
    berth: Vec<f32>,
    arch: Vec<f32>,
    air: f32,
    lay: f32,
    points: Vec<Vec3>,
    speeds: Vec<Vec3>,
    goals: Vec<Vec3>,
    starts: Vec<Vec3>,
    touched: Vec<bool>,
    sag: Vec3,
    pub fresh: bool,
}

impl Chain {
    pub fn new(skeleton: &Skeleton, hull: &Hull, name: &str, count: usize, strand: &Strand) -> Self {
        let bones: Vec<usize> = (0..count).map(|i| skeleton.id(&format!("{name}_{i}"))).collect();
        let last = &skeleton.bones[bones[count - 1]];
        let mut homes: Vec<Vec3> = bones.iter().map(|&b| skeleton.bones[b].rest.w_axis.truncate()).collect();
        homes.push(last.rest.transform_point3(Vec3::Y * last.length));
        let share = |i: usize| i as f32 / count as f32;
        let berth = (0..=2 * count).map(|k| {
            let at = homes[k >> 1].lerp(homes[(k + 1) >> 1], 0.5);
            (strand.margin * (1.25 - 0.275 * k as f32 / count as f32)).min(hull.distance(at, region::BODY).gap).max(0.004)
        }).collect();
        let blank = vec![Vec3::ZERO; count + 1];
        Self {
            anchors: [skeleton.id("head"), skeleton.id("spine_03")], pull: (0..=count).map(|i| strand.pull[0] + (strand.pull[1] - strand.pull[0]) * share(i)).collect(), reach: (0..=count).map(|i| strand.reach * share(i)).collect(),
            arch: (0..=count).map(|i| if i < 2 { 0.0 } else { homes[i].distance(homes[i - 2]) * 0.96 }).collect(), berth, homes, bones, air: strand.air, lay: strand.lay,
            points: blank.clone(), speeds: blank.clone(), goals: blank.clone(), starts: blank, touched: vec![false; count + 1], sag: Vec3::ZERO, fresh: true,
        }
    }

    fn aim(&mut self, skeleton: &mut Skeleton) {
        for &b in &self.bones {
            let bone = &mut skeleton.bones[b];
            (bone.at, bone.turn) = bone.home;
        }
        skeleton.refresh(self.bones[0]);
        let [near, far]: [Mat4; 2] = self.anchors.map(|b| skeleton.bones[b].world * skeleton.bones[b].inverse);
        let last = self.bones.len() as f32;
        for (i, home) in self.homes.iter().enumerate() {
            self.goals[i] = near.transform_point3(*home).lerp(far.transform_point3(*home), self.lay * smoothstep(i as f32 / last, 0.12, 0.42));
        }
        self.sag = if self.lay > 0.0 { far } else { near }.transform_vector3(Vec3::Y).normalize() * -GRAVITY + Vec3::Y * GRAVITY;
    }

    fn clear(&mut self, hull: &Hull) {
        for k in 3..self.berth.len() {
            let (i, j, berth) = (k >> 1, (k + 1) >> 1, self.berth[k]);
            let touch = hull.distance((self.points[i] + self.points[j]) / 2.0, region::BODY);
            let deep = berth - touch.gap;
            if deep <= 0.0 || deep > berth + THIN {
                continue;
            }
            let push = touch.normal * deep * (deep / (SQUEEZE * berth)).min(1.0);
            if i >= 2 {
                self.points[i] += push * if i == j { 0.5 } else { 1.0 };
                self.touched[i] = true;
            }
            self.points[j] += push * if i == j { 0.5 } else if i < 2 { 2.0 } else { 1.0 };
            self.touched[j] = true;
        }
    }

    fn tighten(&mut self, skeleton: &Skeleton) {
        let p = &mut self.points;
        for i in 2..=self.bones.len() {
            let d = p[i] - p[i - 1];
            let (f, back) = (skeleton.bones[self.bones[i - 1]].length / d.length().max(1e-6) - 1.0, if i == 2 { 0.0 } else { 0.5 });
            p[i - 1] -= d * f * back;
            p[i] += d * f * (1.0 - back);
        }
        for i in 2..=self.bones.len() {
            let d = p[i] - p[i - 2];
            let (f, back) = (0.5 * (self.arch[i] / d.length().max(1e-6) - 1.0), if i < 4 { 0.0 } else { 0.5 });
            if f > 0.0 {
                p[i - 2] -= d * f * back;
                p[i] += d * f * (1.0 - back);
            }
        }
    }

    fn step(&mut self, h: f32, share: f32, span: f32, hull: &Hull, skeleton: &Skeleton, wind: &Wind) {
        let n = self.pull.len();
        let before = self.points.clone();
        self.touched.fill(false);
        let goal: Vec<Vec3> = self.starts.iter().zip(&self.goals).map(|(s, g)| s.lerp(*g, share)).collect();
        let moving: Vec<Vec3> = self.starts.iter().zip(&self.goals).map(|(s, g)| (*g - *s) / span).collect();
        self.points[..2].copy_from_slice(&goal[..2]);
        for i in 2..n {
            let off = self.points[i] - goal[i];
            let away = Vec3::new(off.x, if off.y > 0.0 { off.y * LOFT } else { off.y }, off.z).length() / self.reach[i];
            let stiff = self.pull[i].powi(2) * (1.0 + 6.0 * away.min(1.6).powi(4));
            let rub = 2.0 * DAMPING * stiff.sqrt();
            self.speeds[i] = (self.speeds[i] + h * (stiff * -off + rub * moving[i] + self.sag + self.air * wind.at(self.points[i]))) / (1.0 + h * (rub + self.air + h * stiff));
            self.points[i] += self.speeds[i] * h;
        }
        for _ in 0..3 {
            self.tighten(skeleton);
            self.clear(hull);
        }
        for i in 2..n {
            let speed = (self.points[i] - before[i]) / h;
            self.speeds[i] = if self.touched[i] { moving[i] + (speed - moving[i]) * (-GRIP * h).exp() } else { speed };
        }
        self.speeds[..2].copy_from_slice(&moving[..2]);
        let knit = 1.0 - (-KNIT * h).exp();
        for i in 2..n {
            self.speeds[i] = self.speeds[i] + (0.5 * (self.speeds[i - 1] + self.speeds[(i + 1).min(n - 1)]) - self.speeds[i]) * knit;
        }
    }

    pub fn update(&mut self, dt: f32, hull: &Hull, skeleton: &mut Skeleton, wind: &Wind) {
        let steps = (dt * 240.0).ceil().max(1.0) as usize;
        self.starts.copy_from_slice(&self.goals);
        self.aim(skeleton);
        if self.fresh {
            self.points.copy_from_slice(&self.goals);
            self.starts.copy_from_slice(&self.goals);
            self.speeds.fill(Vec3::ZERO);
            self.fresh = false;
        }
        self.clear(hull);
        for k in 1..=steps {
            self.step(dt / steps as f32, k as f32 / steps as f32, dt, hull, skeleton, wind);
        }
        for i in 0..self.bones.len() {
            let (bone, at) = (self.bones[i], self.points[i]);
            let world = skeleton.facing(bone);
            let swing = Quat::from_rotation_arc(world * Vec3::Y, (self.points[i + 1] - at).normalize());
            skeleton.aim(bone, swing * world);
            let above = skeleton.bones[bone].parent.map_or(Mat4::IDENTITY, |p| skeleton.bones[p].world);
            skeleton.bones[bone].at = above.inverse().transform_point3(at);
            skeleton.refresh(bone);
        }
    }
}
