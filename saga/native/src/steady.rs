use glam::{Quat, Vec3};
use std::f32::consts::TAU;

const AGREE: f32 = 0.6;
const SENSE: f32 = 4.0;
const EAGER: f32 = 1.6;
const DEAF: f32 = 2.5;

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
    fn spring_arrives_without_overshoot() {
        let mut spring = Spring::default();
        let way: Vec<f32> = (0..40).map(|_| spring.pull(Vec3::X, 0.1, 0.033).x).collect();
        assert!(way.windows(2).all(|w| w[1] >= w[0]) && way[39] > 0.999 && way[39] <= 1.0 + 1e-6);
    }
}
