use crate::contact::smoothstep;
use glam::{Quat, Vec3};
use std::f32::consts::TAU;

const AGREE: f32 = 0.6;
const SENSE: f32 = 4.0;
const EAGER: f32 = 1.6;
const DEAF: f32 = 2.5;
const GUESS: f32 = 0.05;
const FINE: f32 = 0.003;
const BEND: f32 = 1.652;
const LEARN: f32 = 0.02;
const NOTICE: f32 = 6.0;
const PLAIN: f32 = 144.0;
const STIRRED: [f32; 2] = [0.7, 3.0];
const SETTLE: f32 = 1.5;

#[derive(Clone, Copy)]
pub struct Noise {
    pub floor: f32,
    pub size: f32,
}

impl Noise {
    pub fn thick(self, dim: f32) -> Self {
        Self { floor: self.floor * dim, size: self.size / dim }
    }

    fn pull(self, gap: f32, dt: f32) -> f32 {
        share(self.floor + EAGER * (gap / self.size - DEAF).max(0.0), dt)
    }
}

fn share(cutoff: f32, dt: f32) -> f32 {
    1.0 - (-TAU * cutoff * dt).exp()
}

#[derive(Clone, Copy, Default)]
pub struct Steady {
    at: Option<[f32; 2]>,
    gap: f32,
}

impl Steady {
    pub fn next(&mut self, x: f32, noise: Noise, dt: f32) -> f32 {
        let [near, at] = self.at.unwrap_or([x; 2]);
        self.gap += (x - at - self.gap) * share(SENSE, dt);
        let pull = noise.pull(self.gap.abs(), dt);
        let near = near + (x - near) * pull;
        let at = at + (near - at) * pull;
        self.at = Some([near, at]);
        at
    }
}

#[derive(Clone, Copy)]
pub struct Band {
    pub still: f32,
    pub quick: f32,
}

#[derive(Clone, Copy)]
struct Strand {
    group: usize,
    at: [f32; 2],
    last: [f32; 2],
    gap: f32,
    noise: f32,
    stir: f32,
}

pub struct Flow {
    bands: Vec<Band>,
    strands: Vec<Strand>,
    fresh: bool,
}

impl Flow {
    pub fn new(bands: Vec<Band>, groups: impl Iterator<Item = usize>) -> Self {
        let strand = |group| Strand { group, at: [0.0; 2], last: [0.0; 2], gap: 0.0, noise: GUESS, stir: 0.0 };
        Self { bands, strands: groups.map(strand).collect(), fresh: true }
    }

    pub fn next(&mut self, seen: &[f32], steps: &[f32]) -> Vec<f32> {
        if std::mem::take(&mut self.fresh) {
            self.strands.iter_mut().zip(seen).for_each(|(strand, &x)| (strand.at, strand.last) = ([x; 2], [x; 2]));
        }
        let mut crowd = vec![[0.0f32; 2]; self.bands.len()];
        let odds: Vec<f32> = self.strands.iter_mut().zip(seen).zip(steps).map(|((strand, &x), &dt)| {
            let bend = (x - 2.0 * strand.last[0] + strand.last[1]).abs() / BEND;
            strand.last = [x, strand.last[0]];
            strand.noise = (strand.noise * (LEARN * (bend - strand.noise).signum()).exp()).max(FINE);
            strand.gap += (x - strand.at[1] - strand.gap) * share(NOTICE, dt);
            let odd = (strand.gap / strand.noise).powi(2).min(PLAIN);
            crowd[strand.group][0] += odd;
            crowd[strand.group][1] += 1.0;
            odd
        }).collect();
        self.strands.iter_mut().zip(seen).zip(steps).zip(odds).map(|(((strand, &x), &dt), odd)| {
            let [sum, count] = crowd[strand.group];
            let moved = smoothstep(odd.midpoint(sum / count).sqrt(), STIRRED[0], STIRRED[1]);
            strand.stir = moved.max(strand.stir + (moved - strand.stir) * share(SETTLE, dt));
            let Band { still, quick } = self.bands[strand.group];
            let pull = share(still * (quick / still).powf(strand.stir), dt);
            strand.at[0] += (x - strand.at[0]) * pull;
            strand.at[1] += (strand.at[0] - strand.at[1]) * pull;
            strand.at[1]
        }).collect()
    }
}

#[derive(Clone, Copy, Default)]
pub struct Steady3([Steady; 3]);

impl Steady3 {
    pub fn next(&mut self, x: Vec3, noise: [Noise; 3], dt: f32) -> Vec3 {
        Vec3::from_array(std::array::from_fn(|i| self.0[i].next(x[i], noise[i], dt)))
    }
}

#[derive(Clone, Copy, Default)]
pub struct Swivel {
    at: Option<[Quat; 2]>,
    last: Quat,
    gap: Vec3,
}

impl Swivel {
    pub fn agreement(&self, turn: Quat) -> f32 {
        if self.at.is_none() { 1.0 } else { (-(self.last.angle_between(turn) / AGREE).powi(2)).exp() }
    }

    pub fn next(&mut self, turn: Quat, noise: Noise, dt: f32) -> Quat {
        let [near, at] = self.at.unwrap_or([turn; 2]);
        let apart = at.inverse() * turn;
        self.gap += (if apart.w < 0.0 { -apart } else { apart }.to_scaled_axis() - self.gap) * share(SENSE, dt);
        let pull = noise.pull(self.gap.length(), dt);
        let near = near.slerp(turn, pull).normalize();
        let at = at.slerp(near, pull).normalize();
        (self.at, self.last) = (Some([near, at]), turn);
        at
    }
}

#[derive(Clone, Copy, Default)]
pub struct Spring {
    pub at: Vec3,
    speed: Vec3,
}

impl Spring {
    pub fn rest(at: Vec3) -> Self {
        Self { at, speed: Vec3::ZERO }
    }

    pub fn pull(&mut self, goal: Vec3, lag: f32, dt: f32) -> Vec3 {
        let rate = 2.0 / lag;
        let fade = (-rate * dt).exp();
        let off = self.at - goal;
        let drift = (self.speed + off * rate) * dt;
        self.speed = (self.speed - drift * rate) * fade;
        self.at = goal + (off + drift) * fade;
        self.at
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NOISE: Noise = Noise { floor: 0.5, size: 0.01 };

    fn walk(step: f32, signal: impl Fn(f32) -> f32) -> Vec<f32> {
        let mut steady = Steady::default();
        (0..(3.0 / step) as usize).map(|k| steady.next(signal(k as f32 * step), NOISE, step)).collect()
    }

    #[test]
    fn noise_dies_and_motion_lives() {
        for step in [1.0 / 60.0, 1.0 / 30.0, 1.0 / 16.0] {
            let noise = walk(step, |t| if (t / step).round() as i32 % 2 == 0 { 0.01 } else { -0.01 });
            let late = &noise[noise.len() / 2..];
            let swing = late.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0.0, f32::max);
            assert!(swing < 0.02 * 0.02, "noise passes at {step}: {swing}");
            let sweep = walk(step, |t| t.min(1.0));
            let lag = 1.0 - sweep[(1.0 / step) as usize];
            assert!(lag < 0.06, "motion lags at {step}: {lag}");
        }
    }

    #[test]
    fn flow_never_twitches() {
        for step in [1.0 / 60.0, 1.0 / 30.0, 1.0 / 16.0] {
            for noise in [0.02, 0.2] {
                let mut flow = Flow::new(vec![Band { still: 0.6, quick: 3.2 }], [0].into_iter());
                let mut dice = 1u32;
                let mut way = |time: f32, rise: f32| -> Vec<f32> {
                    (0..(time / step) as usize).map(|_| {
                        dice = dice.wrapping_mul(1664525).wrapping_add(1013904223);
                        flow.next(&[rise + noise * ((dice >> 16) as f32 / 32768.0 - 1.0)], &[step])[0]
                    }).collect()
                };
                let calm = way(12.0, 0.0);
                let jump = |list: &[f32]| list.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0.0, f32::max);
                assert!(jump(&calm[calm.len() / 2..]) < noise * 0.6 * (step * 30.0), "shakes at {step}: {}", jump(&calm[calm.len() / 2..]) / noise);
                let raised = way(1.0, 1.0);
                assert!(jump(&raised) < 0.6 * (step * 30.0).min(1.0) + noise, "leaps at {step}: {}", jump(&raised));
                assert!(raised[(0.25 / step) as usize] > 0.8, "sleeps at {step}: {}", raised[(0.25 / step) as usize]);
            }
        }
    }

    #[test]
    fn spring_arrives_without_overshoot() {
        let mut spring = Spring::default();
        let way: Vec<f32> = (0..40).map(|_| spring.pull(Vec3::X, 0.1, 0.033).x).collect();
        assert!(way.windows(2).all(|w| w[1] >= w[0]) && way[39] > 0.999 && way[39] <= 1.0 + 1e-6);
    }
}
