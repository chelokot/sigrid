use crate::{contact::smoothstep, face::Marks, loot::Held, things::{Kind, Thing}};
use glam::{Mat4, Vec3};

pub const HELMS: [&str; 4] = ["ram", "valkyrie", "ravens", "vendel"];
const CERTAIN: f32 = 0.5;
const HEARD: f32 = 0.6;
const MEMORY: f32 = 3.0;
const MOST: f32 = 0.5;
const AWAY: f32 = 0.5;
const HASTE: f32 = 2.5;
const ABOVE: f32 = 0.20;
const CROWN: Vec3 = Vec3::new(0.0, 1.66, 0.01);

pub struct Wardrobe {
    pub choice: Option<usize>,
    summoned: bool,
    heard: bool,
    proof: f32,
    since: f32,
    worn: usize,
    share: f32,
}

impl Wardrobe {
    pub fn new(choice: Option<usize>) -> Self {
        Self { choice, summoned: false, heard: false, proof: 0.0, since: 0.0, worn: 0, share: 0.0 }
    }

    pub fn pick(&mut self, choice: Option<usize>) {
        (self.choice, self.summoned) = (choice, choice.is_some());
    }

    pub fn follow(&mut self, things: Option<&[Thing]>, marks: Option<&Marks>, dt: f32) {
        self.since += dt;
        let (Some(things), Some(marks)) = (things, marks) else { return };
        let since = std::mem::take(&mut self.since).min(MOST);
        let [low, high] = marks.span();
        let (middle, tall) = (low.midpoint(high).as_vec2(), (high.y - low.y) as f32);
        let near = |thing: &&Thing| thing.kind == Kind::Headphones && thing.centre.distance(middle) < tall * AWAY;
        let sure = things.iter().filter(near).map(|thing| thing.sure).fold(0.0, f32::max);
        if self.heard {
            self.proof = if sure > 0.0 { MEMORY } else { self.proof - since };
            self.heard = self.proof > 0.0;
            self.summoned &= self.heard;
        } else {
            self.proof = if sure > CERTAIN { self.proof + since } else { 0.0 };
            self.heard = self.proof > HEARD;
        }
    }

    pub fn update(&mut self, dt: f32) -> Option<usize> {
        let wanted = self.choice.filter(|_| self.heard || self.summoned);
        if let Some(wanted) = wanted.filter(|_| self.share == 0.0) {
            self.worn = wanted;
        }
        self.share = (self.share + dt * if wanted == Some(self.worn) { HASTE } else { -HASTE }).clamp(0.0, 1.0);
        (self.share > 0.0).then_some(self.worn)
    }

    pub fn shown(&self, head: Mat4) -> Option<Held> {
        let (size, high) = (smoothstep(self.share, 0.0, 0.5).max(0.01), ABOVE * (1.0 - smoothstep(self.share, 0.3, 1.0)));
        let at = Mat4::from_translation(CROWN + Vec3::Y * high) * Mat4::from_scale(Vec3::splat(size)) * Mat4::from_translation(-CROWN);
        (self.share > 0.0).then(|| Held { name: HELMS[self.worn].into(), at: head * at })
    }
}
