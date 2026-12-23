use glam::Vec3;
use std::f32::consts::TAU;

#[derive(Clone, Copy)]
pub struct Pace {
    pub calm: f32,
    pub haste: f32,
}

#[derive(Clone, Copy, Default)]
pub struct Steady {
    at: Option<f32>,
    speed: f32,
}

impl Steady {
    pub fn next(&mut self, x: f32, pace: Pace, dt: f32) -> f32 {
        let share = |cutoff: f32| 1.0 - (-TAU * cutoff * dt).exp();
        let at = self.at.unwrap_or(x);
        self.speed += ((x - at) / dt - self.speed) * share(1.5);
        let next = at + (x - at) * share(pace.calm + pace.haste * self.speed.abs());
        self.at = Some(next);
        next
    }
}

#[derive(Clone, Copy, Default)]
pub struct Steady3([Steady; 3]);

impl Steady3 {
    pub fn next(&mut self, x: Vec3, paces: [Pace; 3], dt: f32) -> Vec3 {
        Vec3::from_array(std::array::from_fn(|i| self.0[i].next(x[i], paces[i], dt)))
    }
}
