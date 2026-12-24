use glam::{Quat, Vec3};
use std::f32::consts::TAU;

const TREND: f32 = 2.5;
const AGREE: f32 = 0.6;

#[derive(Clone, Copy)]
pub struct Pace {
    pub calm: f32,
    pub haste: f32,
    pub still: f32,
}

impl Pace {
    pub fn slow(self, dim: f32) -> Self {
        Self { calm: self.calm * dim, haste: self.haste * dim, ..self }
    }
}

fn share(cutoff: f32, dt: f32) -> f32 {
    1.0 - (-TAU * cutoff * dt).exp()
}

#[derive(Clone, Copy, Default)]
pub struct Swivel {
    at: Option<Quat>,
    last: Quat,
}

impl Swivel {
    pub fn agreement(&self, turn: Quat) -> f32 {
        if self.at.is_none() { 1.0 } else { (-(self.last.angle_between(turn) / AGREE).powi(2)).exp() }
    }

    pub fn next(&mut self, turn: Quat, pace: Pace, dt: f32) -> Quat {
        let next = self.at.map_or(turn, |at| at.slerp(turn, share(pace.calm + pace.haste * (at.angle_between(turn) - pace.still).max(0.0), dt)).normalize());
        (self.at, self.last) = (Some(next), turn);
        next
    }
}

#[derive(Clone, Copy, Default)]
pub struct Steady {
    at: Option<f32>,
    last: f32,
    speed: f32,
}

impl Steady {
    pub fn next(&mut self, x: f32, pace: Pace, dt: f32) -> f32 {
        let Some(at) = self.at else {
            (self.at, self.last) = (Some(x), x);
            return x;
        };
        self.speed += ((x - self.last) / dt - self.speed) * share(TREND, dt);
        self.last = x;
        let next = at + (x - at) * share(pace.calm + pace.haste * (self.speed.abs() - pace.still).max(0.0), dt);
        self.at = Some(next);
        next
    }
}

#[derive(Clone, Copy, Default)]
pub struct Steady3([Steady; 3]);

impl Steady3 {
    pub fn next(&mut self, x: Vec3, pace: Pace, dt: f32) -> Vec3 {
        Vec3::from_array(std::array::from_fn(|i| self.0[i].next(x[i], pace, dt)))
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

    const PACE: Pace = Pace { calm: 1.0, haste: 8.0, still: 0.3 };

    fn walk(step: f32, signal: impl Fn(f32) -> f32) -> Vec<f32> {
        let mut steady = Steady::default();
        (0..(3.0 / step) as usize).map(|k| steady.next(signal(k as f32 * step), PACE, step)).collect()
    }

    #[test]
    fn noise_dies_and_motion_lives() {
        for step in [1.0 / 60.0, 1.0 / 30.0, 1.0 / 16.0] {
            let noise = walk(step, |t| if (t / step).round() as i32 % 2 == 0 { 0.01 } else { -0.01 });
            let late = &noise[noise.len() / 2..];
            let swing = late.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0.0, f32::max);
            assert!(swing < 0.02 * 0.45, "noise passes at {step}: {swing}");
            let sweep = walk(step, |t| t.min(1.0));
            let lag = 1.0 - sweep[(1.0 / step) as usize];
            assert!(lag < 0.09, "motion lags at {step}: {lag}");
        }
    }

    #[test]
    fn spring_arrives_without_overshoot() {
        let mut spring = Spring::default();
        let way: Vec<f32> = (0..40).map(|_| spring.pull(Vec3::X, 0.1, 0.033).x).collect();
        assert!(way.windows(2).all(|w| w[1] >= w[0]) && way[39] > 0.999 && way[39] <= 1.0 + 1e-6);
    }
}
