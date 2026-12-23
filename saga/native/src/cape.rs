use crate::{asset::Asset, contact::{Veil, smoothstep}, physics::Wind, skeleton::Skeleton};
use anyhow::Result;
use glam::{Mat4, Quat, Vec2, Vec3};
use std::f32::consts::PI;

const THICK: f32 = 0.018;
const PINNED: usize = 2;
const FOLDS: f32 = 5.0;
const LAG: f32 = 22.0;
const SHOVE: f32 = 8.0;
const STRETCH: f32 = 4e6;
const SHEAR: f32 = 3e4;
const BEND: f32 = 9000.0;
const SLACK: f32 = 6000.0;
const CALM: f32 = 60.0;
const FINE: usize = 2;
const SUBSTEP: f32 = 1.0 / 300.0;
const CLOTH: f32 = 0.0042;
const TURN: usize = 5;

fn mix(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

pub struct Sheet {
    pub points: Vec<Vec3>,
    pub normals: Vec<Vec3>,
    pub folds: Vec<Vec2>,
    pub rim: Vec<Vec3>,
    pub rim_normals: Vec<Vec3>,
    rows: Vec<f32>,
    plan: Vec<Vec2>,
    index: Vec<[usize; 3]>,
    beside: Vec<[usize; 4]>,
    table: Vec<[u16; 16]>,
    share: Vec<[f32; 16]>,
    edge: Vec<[usize; 2]>,
    facing: f32,
}

impl Sheet {
    fn new(rest: &[Vec3], rows: usize, columns: usize) -> Self {
        let (tall, wide) = ((rows - 1) * FINE + 1, (columns - 1) * FINE + 1);
        let between = |r: f32, c: f32| {
            let (a, b) = ((r as usize).min(rows - 2), (c as usize).min(columns - 2));
            let (s, t, at) = (r - a as f32, c - b as f32, a * columns + b);
            rest[at].lerp(rest[at + 1], t).lerp(rest[at + columns].lerp(rest[at + columns + 1], t), s)
        };
        let id = |r: usize, c: usize| r * wide + c;
        let grid: Vec<Vec3> = (0..tall * wide).map(|i| between((i / wide) as f32 / FINE as f32, (i % wide) as f32 / FINE as f32)).collect();
        let mut plan = vec![Vec2::ZERO; grid.len()];
        for i in 0..grid.len() {
            if i % wide > 0 {
                plan[i].x = plan[i - 1].x + grid[i].distance(grid[i - 1]);
            }
            if i >= wide {
                plan[i].y = plan[i - wide].y + grid[i].distance(grid[i - wide]);
            }
        }
        let cubic = |t: f32| [(2.0 * t * t - t.powi(3) - t) / 2.0, (3.0 * t.powi(3) - 5.0 * t * t + 2.0) / 2.0, (4.0 * t * t - 3.0 * t.powi(3) + t) / 2.0, (t.powi(3) - t * t) / 2.0];
        let (mut index, mut beside, mut table, mut share) = (vec![], vec![], vec![], vec![]);
        for r in 0..tall {
            for c in 0..wide {
                beside.push([id(r, c.saturating_sub(1)), id(r, (c + 1).min(wide - 1)), id(r.saturating_sub(1), c), id((r + 1).min(tall - 1), c)]);
                if r + 1 < tall && c + 1 < wide {
                    let a = id(r, c);
                    index.extend([[a, a + wide, a + 1], [a + 1, a + wide, a + wide + 1]]);
                }
                let (y, x) = (r as f32 / FINE as f32, c as f32 / FINE as f32);
                let (r0, c0) = ((y as usize).min(rows - 2), (x as usize).min(columns - 2));
                let (down, across) = (cubic(y - r0 as f32), cubic(x - c0 as f32));
                let pick = |at: usize, k: usize, most: usize| (at + k).saturating_sub(1).min(most);
                table.push(std::array::from_fn(|k| (pick(r0, k / 4, rows - 1) * columns + pick(c0, k % 4, columns - 1)) as u16));
                share.push(std::array::from_fn(|k| down[k / 4] * across[k % 4]));
            }
        }
        let edge: Vec<[usize; 2]> = (0..tall).map(|r| [id(r, 0), id(r, 1)]).chain((0..wide).map(|c| [id(tall - 1, c), id(tall - 2, c)])).chain((0..tall).rev().map(|r| [id(r, wide - 1), id(r, wide - 2)])).collect();
        let blank = vec![Vec3::ZERO; grid.len()];
        let mut sheet = Self {
            points: blank.clone(), normals: blank, folds: vec![Vec2::ZERO; grid.len()], rim: vec![Vec3::ZERO; edge.len() * TURN], rim_normals: vec![Vec3::ZERO; edge.len() * TURN],
            rows: (0..grid.len()).map(|i| (i / wide) as f32 / FINE as f32).collect(), plan, index, beside, table, share, edge, facing: 1.0,
        };
        sheet.spread(rest);
        sheet.shade();
        let middle = sheet.points.iter().sum::<Vec3>() / sheet.points.len() as f32;
        sheet.facing = sheet.points.iter().zip(&sheet.normals).map(|(p, n)| ((*p - middle) * *n * Vec3::new(1.0, 0.0, 1.0)).element_sum()).sum::<f32>().signum();
        sheet
    }

    fn spread(&mut self, nodes: &[Vec3]) {
        for ((to, table), share) in self.points.iter_mut().zip(&self.table).zip(&self.share) {
            *to = table.iter().zip(share).map(|(&j, &s)| nodes[j as usize] * s).sum();
        }
    }

    fn shade(&mut self) {
        self.normals.fill(Vec3::ZERO);
        for &[a, b, c] in &self.index {
            let normal = (self.points[b] - self.points[a]).cross(self.points[c] - self.points[a]);
            for i in [a, b, c] {
                self.normals[i] += normal;
            }
        }
        for normal in &mut self.normals {
            *normal /= normal.length().max(1e-12);
        }
    }

    fn finish(&mut self) {
        let (points, plan) = (&self.points, &self.plan);
        for (fold, &[l, r, u, d]) in self.folds.iter_mut().zip(&self.beside) {
            let short = |a: usize, b: usize| (1.0 - points[b].distance(points[a]) / plan[b].distance(plan[a])).max(0.0);
            *fold += (Vec2::new(short(l, r), short(u, d)) - *fold) * 0.25;
        }
        for (i, &[at, inner]) in self.edge.iter().enumerate() {
            let normal = self.normals[at] * self.facing;
            let out = self.points[at] - self.points[inner];
            let out = (out - normal * out.dot(normal)).normalize_or_zero();
            for k in 0..TURN {
                let (s, c) = (PI * k as f32 / (TURN - 1) as f32).sin_cos();
                let way = out * s + normal * c;
                self.rim[i * TURN + k] = self.points[at] + (way - normal) * CLOTH / 2.0;
                self.rim_normals[i * TURN + k] = way;
            }
        }
    }
}

struct Tie {
    a: usize,
    b: usize,
    length: f32,
    soft: f32,
}

pub struct Cape {
    rows: usize,
    columns: usize,
    rest: Vec<Vec3>,
    joint: Vec<[u8; 4]>,
    weight: Vec<[f32; 4]>,
    pub points: Vec<Vec3>,
    before: Vec<Vec3>,
    speeds: Vec<Vec3>,
    goals: Vec<Vec3>,
    last: Vec<Vec3>,
    aims: Vec<Vec3>,
    drift: Vec<Vec3>,
    fall: f32,
    girth: Vec<f32>,
    lean: Vec<f32>,
    hang: Vec<Vec3>,
    side: Vec<Vec3>,
    hand: f32,
    flat: Vec<Vec2>,
    ties: Vec<Tie>,
    bows: Vec<[usize; 3]>,
    leash: Vec<f32>,
    buckets: Vec<u32>,
    next: Vec<u32>,
    travel: Vec3,
    chest: usize,
    turned: Quat,
    heading: Option<f32>,
    whip: f32,
    phase: f32,
    pub sheet: Sheet,
    pub fresh: bool,
}

const NONE: u32 = u32::MAX;

impl Cape {
    pub fn new(asset: &Asset, skeleton: &Skeleton) -> Result<Self> {
        let rest = asset.triples("cloak.position")?;
        let &[rows, columns, _] = asset.shape("cloak.position") else { anyhow::bail!("cloak is not a grid") };
        let measure = |r: usize| (r * columns + 1..(r + 1) * columns).map(|i| rest[i].distance(rest[i - 1])).sum::<f32>();
        let count = rest.len();
        let fall = (columns..count).map(|i| rest[i].distance(rest[i - columns])).sum::<f32>() / columns as f32;
        let top = measure(0);
        let fan = (measure(rows - 1) - top) / fall;
        let down = |r: usize| r as f32 / (rows - 1) as f32;
        let flat: Vec<Vec2> = (0..count).map(|i| {
            let (radius, angle) = (top / fan + down(i / columns) * fall, ((i % columns) as f32 / (columns - 1) as f32 - 0.5) * fan);
            Vec2::new(radius * angle.sin(), radius * angle.cos())
        }).collect();
        let (mut ties, mut bows) = (vec![], vec![]);
        let mut tie = |a: usize, b: usize, soft: f32| ties.push(Tie { a, b, length: flat[a].distance(flat[b]), soft });
        for r in 0..rows {
            for c in 0..columns {
                let i = r * columns + c;
                if r + 1 < rows { tie(i, i + columns, STRETCH); }
                if c + 1 < columns { tie(i, i + 1, STRETCH); }
                if r + 1 < rows && c + 1 < columns {
                    tie(i, i + columns + 1, SHEAR);
                    tie(i + 1, i + columns, SHEAR);
                }
                for s in [1, 2] {
                    if r >= s && r + s < rows { bows.push([i - s * columns, i, i + s * columns]); }
                    if c >= s && c + s < columns { bows.push([i - s, i, i + s]); }
                }
            }
        }
        let blank = vec![Vec3::ZERO; count];
        Ok(Self {
            joint: asset.bytes("cloak.skinIndex")?.chunks_exact(4).map(|c| c.try_into().unwrap()).collect(), weight: asset.floats("cloak.skinWeight")?.chunks_exact(4).map(|c| c.try_into().unwrap()).collect(),
            points: rest.clone(), before: blank.clone(), speeds: blank.clone(), goals: blank.clone(), last: blank.clone(), aims: blank.clone(), drift: blank,
            girth: (0..rows).map(|r| top + fan * fall * down(r)).collect(), lean: vec![0.0; rows], hang: vec![Vec3::ZERO; rows], side: vec![Vec3::ZERO; rows], hand: (rest[columns - 1].x - rest[0].x).signum(), fall,
            leash: (0..count).map(|i| 1.01 * flat[i].distance(flat[columns * (PINNED - 1) + i % columns])).collect(), flat, ties, bows, buckets: vec![NONE; 4096], next: vec![NONE; count],
            travel: Vec3::ZERO, chest: skeleton.id("spine_03"), turned: Quat::IDENTITY, heading: None, whip: 0.0, phase: 0.0, sheet: Sheet::new(&rest, rows, columns), rest, rows, columns, fresh: true,
        })
    }

    fn skin(&mut self, skeleton: &Skeleton) {
        let matrices: Vec<Mat4> = skeleton.bones.iter().map(|b| b.world * b.inverse).collect();
        for i in 0..self.columns * 8 {
            self.goals[i] = self.joint[i].iter().zip(&self.weight[i]).filter(|(_, w)| **w != 0.0).map(|(&j, &w)| matrices[j as usize].transform_point3(self.rest[i]) * w).sum();
        }
    }

    fn drape(&mut self, dt: f32, back: Vec3, ground: f32, stoop: f32, wind: &Wind) {
        let (rows, columns) = (self.rows, self.columns);
        let centre = self.goals[..columns].iter().sum::<Vec3>() / columns as f32;
        let flow = wind.at(centre) * 0.5 - self.travel;
        let right = Vec3::new(-back.z, 0.0, back.x);
        let push = flow.dot(back).max(0.0);
        let swift = push / (push + 3.0);
        let (tilt, across, rise) = (0.06 + 0.98 * swift * swift + 0.05 * swift, (0.10 * flow.dot(right)).clamp(-0.22, 0.22), (0.10 * flow.y).clamp(-0.12, 0.30));
        self.phase += dt * (1.6 + 1.5 * push);
        let (fall, rate, phase) = (self.fall / (rows - 1) as f32, if self.fresh { 1.0 } else { 1.0 - (-dt * LAG).exp() }, self.phase);
        for r in 0..rows {
            let k = r as f32 / (rows - 1) as f32;
            let wave = swift * k * (0.13 * (phase - 5.2 * k).sin() + 0.05 * (1.7 * phase - 8.0 * k + 1.0).sin());
            let angle = tilt * mix(0.55, 1.15, k) + rise * k + wave;
            let (down, beside) = if r > 0 { (self.hang[r - 1], self.side[r - 1]) } else { (-Vec3::Y * angle.cos() + back * angle.sin() + right * across, right) };
            self.hang[r] = self.hang[r].lerp(down, rate).normalize();
            self.side[r] = self.side[r].lerp(beside, rate).normalize();
            self.lean[r] = angle - tilt * 0.55;
        }
        let bent = smoothstep(stoop, 0.1, 0.5);
        let slope = (0..columns).map(|c| self.goals[6 * columns + c] - self.goals[c]).sum::<Vec3>().normalize();
        let (mut run, snow) = (Vec3::ZERO, ground + 0.05 - centre.y);
        for r in 0..rows {
            let (k, beside) = (r as f32 / (rows - 1) as f32, self.side[r]);
            let down = (Quat::from_axis_angle(beside, self.lean[r]) * self.hang[r]).lerp(Vec3::new(back.x, -0.02, back.z), smoothstep(snow - run.y, -0.14, -0.01)).lerp(slope, 1.0 - smoothstep(k, 0.36 * bent, 0.2 + 0.4 * bent)).normalize();
            let normal = beside.cross(down).normalize();
            if r > 0 {
                run += down * fall;
            }
            let (girth, open) = (self.girth[r], mix(1.48, 1.09, swift));
            let wide = girth / mix(1.1, open, (k * 3.0).min(1.0));
            let depth = ((girth / wide).powi(2) - 1.0).max(0.0).sqrt() * wide / (FOLDS * 2.0 * PI) * 1.35 * std::f32::consts::SQRT_2;
            for c in 0..columns {
                let u = c as f32 / (columns - 1) as f32 - 0.5;
                let warp = u + 0.020 * (5.0 * u + 1.3).sin() + 0.012 * (11.0 * u + 3.0 * k).sin();
                let turn = 2.0 * PI * FOLDS * warp + 0.5 * swift * (phase * 0.7 - 3.0 * k).sin();
                let gain = 1.0 + 0.28 * (7.3 * u + 2.1).sin();
                let fold = depth * (gain * turn.cos() + 0.8) - (1.0 - swift) * 0.30 * k * u * u + swift * 0.05 * k * (3.0 * u + phase * 0.6 - 3.0 * k).sin();
                let shift = u * wide - u * self.girth[0] / 1.1;
                self.aims[r * columns + c] = self.goals[c] + run + beside * shift * self.hand + normal * fold * smoothstep(k, 0.0, 0.12);
            }
        }
    }

    fn carry(&mut self, dt: f32, heading: f32, skeleton: &Skeleton) {
        let now = skeleton.facing(self.chest);
        let swung = heading - self.heading.unwrap_or(heading);
        let turn = swung.sin().atan2(swung.cos());
        self.whip = if self.fresh { 0.0 } else { smoothstep(now.angle_between(self.turned) / dt, 4.0, 10.0) }.max(self.whip * (-dt * 5.0).exp());
        (self.heading, self.turned) = (Some(heading), now);
        let pivot = self.goals[self.columns >> 1] * Vec3::new(1.0, 0.0, 1.0);
        let count = self.points.len();
        for i in 0..count {
            let spin = Quat::from_rotation_y(turn * mix(1.0, 0.93, i as f32 / count as f32));
            for list in [&mut self.points, &mut self.before, &mut self.aims] {
                list[i] = pivot + spin * (list[i] - pivot);
            }
            self.speeds[i] = spin * self.speeds[i];
        }
        let spin = Quat::from_rotation_y(turn);
        for way in self.hang.iter_mut().chain(&mut self.side) {
            *way = spin * *way;
        }
    }

    fn swing(&mut self, h: f32) {
        let count = self.points.len();
        for i in self.columns * PINNED..count {
            let k = i as f32 / count as f32;
            let (pull, drag) = (mix(520.0, 150.0, k) * (1.0 + 14.0 * self.whip), mix(26.0, 12.0, k) * (1.0 + 3.2 * self.whip));
            self.speeds[i] = self.speeds[i] + ((self.aims[i] - self.points[i]) * pull + (self.drift[i] - self.speeds[i]) * drag) * h;
            self.before[i] = self.points[i];
            self.points[i] += self.speeds[i] * h;
        }
    }

    fn pull(&mut self, h: f32) {
        let (fixed, soft, p) = (self.columns * PINNED, 1.0 / (h * h), &mut self.points);
        let free = |i: usize| if i < fixed { 0.0 } else { 1.0 };
        for tie in &self.ties {
            let (a, b) = (free(tie.a), free(tie.b));
            if a + b == 0.0 {
                continue;
            }
            let way = p[tie.b] - p[tie.a];
            let d = way.length() + 1e-9;
            let push = way * ((d - tie.length) / d / (a + b + soft / if d < tie.length { SLACK } else { tie.soft }));
            p[tie.a] += push * a;
            p[tie.b] -= push * b;
        }
        let (bend, q) = (1.0 / (6.0 + soft / BEND), &self.aims);
        for &[a, b, c] in &self.bows {
            let e = (p[a] - q[a] - 2.0 * (p[b] - q[b]) + p[c] - q[c]) * bend;
            p[a] -= e * free(a);
            p[b] += e * 2.0 * free(b);
            p[c] -= e * free(c);
        }
        for i in fixed..p.len() {
            let top = p[fixed - self.columns + i % self.columns];
            let d = p[i].distance(top);
            if d > self.leash[i] {
                p[i] = top + (p[i] - top) * (self.leash[i] / d);
            }
        }
    }

    fn apart(&mut self) {
        let key = |x: i32, y: i32, z: i32| ((x.wrapping_mul(73856093) ^ y.wrapping_mul(19349663) ^ z.wrapping_mul(83492791)) & 4095) as usize;
        self.buckets.fill(NONE);
        for i in self.columns * PINNED..self.points.len() {
            let c = (self.points[i] / THICK).floor().as_ivec3();
            for u in -1..=1 {
                for v in -1..=1 {
                    for w in -1..=1 {
                        let mut n = self.buckets[key(c.x + u, c.y + v, c.z + w)];
                        while n != NONE {
                            let m = n as usize;
                            n = self.next[m];
                            let way = self.points[m] - self.points[i];
                            let square = way.length_squared();
                            if square >= THICK * THICK || self.flat[m].distance(self.flat[i]) < THICK * 2.2 {
                                continue;
                            }
                            let d = square.sqrt();
                            let push = way * ((THICK - d) / 2.0 / d.max(1e-6));
                            for list in [&mut self.points, &mut self.before] {
                                list[i] -= push;
                                list[m] += push;
                            }
                        }
                    }
                }
            }
            let k = key(c.x, c.y, c.z);
            self.next[i] = self.buckets[k];
            self.buckets[k] = i as u32;
        }
    }

    fn ease(&mut self, h: f32) {
        let (columns, count, part) = (self.columns, self.points.len(), 1.0 - (-CALM * h).exp());
        for i in columns * PINNED..count {
            self.speeds[i] = (self.points[i] - self.before[i]) / h;
        }
        for i in columns * PINNED..count {
            let c = i % columns;
            let (l, r) = (if c > 0 { i - 1 } else { i + 1 }, if c + 1 < columns { i + 1 } else { i - 1 });
            let (u, d) = (i - columns, if i + columns < count { i + columns } else { i - columns });
            let v = &mut self.speeds;
            v[i] = v[i] + ((v[l] + v[r] + v[u] + v[d]) / 4.0 - v[i]) * part;
        }
    }

    fn free(&self, i: usize) -> f32 {
        smoothstep(i as f32 / self.columns as f32, PINNED as f32 - 1.0, PINNED as f32 + 6.0)
    }

    fn part(&mut self, veil: &Veil, most: f32, rushing: bool) {
        let back = veil.back();
        for i in self.columns * PINNED..self.points.len() {
            let need = most.min(veil.need(self.points[i], 0.016) * self.free(i));
            if need > 0.0 {
                self.points[i] += back * need;
                if rushing {
                    let inward = self.speeds[i].dot(back).min(0.0);
                    self.speeds[i] -= back * inward;
                }
            }
        }
    }

    pub fn update(&mut self, dt: f32, ground: f32, veil: &Veil, stoop: f32, skeleton: &Skeleton, wind: &Wind) {
        self.skin(skeleton);
        let (fixed, middle, back) = (self.columns * PINNED, self.columns >> 1, veil.back());
        self.fresh |= self.goals[0].distance(self.last[0]) > 0.8;
        if self.fresh {
            self.last.copy_from_slice(&self.goals);
        }
        let gale = (self.goals[middle] - self.last[middle]) * Vec3::new(1.0, 0.6, 1.0) / dt;
        self.travel = self.travel.lerp(gale, 1.0 - (-dt * 7.0).exp());
        self.carry(dt, back.x.atan2(back.z), skeleton);
        self.drift.copy_from_slice(&self.aims);
        self.drape(dt, back, ground, stoop, wind);
        for i in fixed..self.aims.len() {
            let need = veil.need(self.aims[i], 0.018) * self.free(i);
            self.aims[i] += back * need.max(0.0);
        }
        self.goals[..fixed].copy_from_slice(&self.aims[..fixed]);
        if self.fresh {
            for list in [&mut self.points, &mut self.before, &mut self.drift, &mut self.last] {
                list.copy_from_slice(&self.aims);
            }
            self.speeds.fill(Vec3::ZERO);
            self.fresh = false;
        }
        for (drift, aim) in self.drift.iter_mut().zip(&self.aims) {
            *drift = (*aim - *drift) / dt;
        }
        let steps = (dt / SUBSTEP - 1e-3).ceil().max(1.0) as usize;
        let h = dt / steps as f32;
        for s in 1..=steps {
            for i in 0..fixed {
                self.points[i] = self.last[i].lerp(self.goals[i], s as f32 / steps as f32);
                self.speeds[i] = (self.goals[i] - self.last[i]) / dt;
            }
            if s == 1 {
                self.part(veil, SHOVE * dt, true);
            }
            self.swing(h);
            self.pull(h);
            if s % 2 == 1 {
                self.apart();
            }
            self.part(veil, SHOVE * h, false);
            for i in fixed..self.points.len() {
                if self.points[i].y < ground + 0.018 {
                    self.points[i].y = ground + 0.018;
                    self.before[i].x = mix(self.before[i].x, self.points[i].x, 0.6);
                    self.before[i].z = mix(self.before[i].z, self.points[i].z, 0.6);
                }
            }
            self.ease(h);
        }
        self.last.copy_from_slice(&self.goals);
        self.sheet.spread(&self.points);
        for (point, row) in self.sheet.points.iter_mut().zip(&self.sheet.rows) {
            let need = (SHOVE * dt).min(veil.need(*point, 0.010) * smoothstep(*row, PINNED as f32 - 1.0, PINNED as f32 + 6.0));
            *point += back * need.max(0.0);
            point.y = point.y.max(ground + 0.012);
        }
        self.sheet.shade();
        self.sheet.finish();
    }
}
