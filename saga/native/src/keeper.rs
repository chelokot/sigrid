use crate::{arms::Hold, contact::smoothstep, face::Marks, hands::Hand, loot::{Held, TANKARD, THINGS}, sigrid::Sigrid, things::{Kind, Thing}};
use glam::{Mat4, Vec2, Vec3};

const HORN: usize = 1;
const MOST: f32 = 0.5;
const TAKE: f32 = 0.45;
const KEEP: f32 = 1.6;
const NEAR: f32 = 0.10;
const SMALL: f32 = 0.22;
const STILL: f32 = 2.0;
const SAME: f32 = 0.6;
const ALIVE: f32 = 0.8;
const RISE: f32 = 6.0;
const SIPPING: [f32; 2] = [0.16, 0.03];
const SWIFT: f32 = 7.0;
const DOWN: f32 = 0.35;
const UP: f32 = 0.75;
const STAGES: usize = 3;
const GULP: f32 = 0.012;
const BRIM: f32 = 0.111;
const LEAST: f32 = -0.050;
const LIPS: [usize; 2] = [226, 311];

struct Fixture {
    thing: Thing,
    age: f32,
    absent: f32,
}

#[derive(Default)]
struct Palm {
    piece: usize,
    proof: f32,
    idle: f32,
    away: Vec2,
    share: f32,
    near: f32,
    sip: f32,
    drinking: bool,
    taken: usize,
}

#[derive(Default)]
pub struct Keeper {
    since: f32,
    palms: [Palm; 2],
    fixtures: Vec<Fixture>,
}

fn piece(kind: Kind) -> Option<usize> {
    match kind {
        Kind::Cup => Some(TANKARD),
        Kind::Bottle => Some(HORN),
        Kind::Meat => Some(2),
        Kind::Fruit => Some(3),
        Kind::Bread => Some(4),
        Kind::Stick => Some(5),
        Kind::Headphones => None,
    }
}

impl Keeper {
    fn furnish(&mut self, things: &[Thing], held: &[Option<usize>; 2], dt: f32) {
        for fixture in &mut self.fixtures {
            fixture.absent += dt;
        }
        for (k, thing) in things.iter().enumerate().filter(|(k, _)| !held.contains(&Some(*k))) {
            match self.fixtures.iter_mut().find(|fixture| fixture.thing.kind == thing.kind && fixture.thing.same(thing) > SAME) {
                Some(fixture) => (fixture.thing, fixture.absent, fixture.age) = (thing.clone(), 0.0, fixture.age + dt),
                None => self.fixtures.push(Fixture { thing: things[k].clone(), age: 0.0, absent: 0.0 }),
            }
        }
        self.fixtures.retain(|fixture| fixture.absent < if fixture.age > STILL { 30.0 } else { 1.0 });
    }

    pub fn follow(&mut self, things: Option<&[Thing]>, hands: &[Option<Hand>; 2], marks: Option<&Marks>, dt: f32) {
        self.since += dt;
        let Some(marks) = marks else { return };
        let [low, high] = marks.span().map(|p| p.as_vec2());
        let face = high.y - low.y;
        let lips = marks.at[LIPS[0]].midpoint(marks.at[LIPS[1]]).as_vec2();
        let grips = [0, 1].map(|side| hands[side].as_ref().map(|hand| (hand.flat[5] + hand.flat[17] + hand.flat[8] + hand.flat[4]) / 4.0));
        if let Some(things) = things {
            let since = std::mem::take(&mut self.since).min(MOST);
            let known = |thing: &Thing| self.fixtures.iter().any(|fixture| fixture.age > STILL && fixture.thing.kind == thing.kind && fixture.thing.same(thing) > SAME);
            let held = [0, 1].map(|side| {
                let palm = &self.palms[side];
                let choice = things.iter().enumerate().filter(|(_, thing)| piece(thing.kind).is_some() && thing.size.max_element() > face * SMALL && !known(thing));
                let reached = choice.filter_map(|(k, thing)| {
                    let far = match grips[side] {
                        Some(grip) => thing.away(grip),
                        None if palm.share > 0.5 => thing.away(lips),
                        None => return None,
                    };
                    let familiar = if piece(thing.kind) == Some(palm.piece) && palm.proof > 0.0 { 0.3 } else { 0.0 };
                    (far < face * NEAR).then_some((k, thing.sure + familiar - far / face))
                });
                reached.max_by(|a, b| a.1.total_cmp(&b.1)).map(|(k, _)| k)
            });
            for (side, choice) in held.iter().enumerate() {
                let palm = &mut self.palms[side];
                let Some(thing) = choice.map(|k| &things[k]) else {
                    palm.proof = (palm.proof - since * if grips[side].is_some() { 1.0 } else { 0.3 }).max(0.0);
                    continue;
                };
                let wanted = piece(thing.kind).unwrap();
                if wanted != palm.piece && palm.share > 0.1 {
                    palm.proof -= since * 0.5;
                    continue;
                }
                if palm.share < 0.1 {
                    (palm.piece, palm.taken) = (wanted, 0);
                }
                palm.proof = (palm.proof + since * (0.5 + thing.sure)).min(KEEP);
                palm.idle = 0.0;
                palm.away = grips[side].map_or(palm.away, |grip| thing.centre - grip);
                palm.near = thing.away(lips) / face;
            }
            self.furnish(things, &held, since);
        }
        for palm in &mut self.palms {
            palm.idle += dt;
            let up = palm.proof > if palm.share > 0.5 { 0.0 } else { TAKE };
            palm.share += (f32::from(u8::from(up)) - palm.share) * (1.0 - (-RISE * dt).exp());
            let sip = if up { smoothstep(-palm.near, -SIPPING[0], -SIPPING[1]) } else { 0.0 };
            palm.sip += (sip - palm.sip) * (1.0 - (-SWIFT * dt).exp());
            if palm.drinking && palm.sip < DOWN {
                (palm.drinking, palm.taken) = (false, palm.taken + 1);
            }
            palm.drinking |= palm.sip > UP;
        }
    }

    pub fn drinking(&self) -> f32 {
        self.palms.iter().filter(|palm| palm.piece <= HORN).map(|palm| palm.share * palm.sip).fold(0.0, f32::max)
    }

    pub fn holds(&self) -> [Hold; 2] {
        [0, 1].map(|side| {
            let palm = &self.palms[side];
            Hold { piece: palm.piece, share: if palm.share < 0.01 { 0.0 } else { palm.share }, sip: palm.sip }
        })
    }

    pub fn shown(&self, sigrid: &Sigrid) -> Vec<Held> {
        let mut list = vec![];
        for (side, palm) in self.palms.iter().enumerate().filter(|(_, palm)| palm.share > 0.02) {
            let at = sigrid.held(side, palm.piece) * Mat4::from_scale(Vec3::splat(smoothstep(palm.share, 0.0, ALIVE).max(0.01)));
            let name = THINGS[palm.piece].trim_end_matches('0');
            if palm.piece > HORN {
                list.push(Held { name: format!("{name}{}", palm.taken.min(STAGES)), at });
                continue;
            }
            list.push(Held { name: name.into(), at });
            if palm.piece == TANKARD {
                let level = (palm.taken as f32 * -GULP).max(LEAST) - 0.026 * palm.sip;
                let flat = 1.0 - 0.75 * palm.sip;
                list.push(Held { name: "foam".into(), at: at * Mat4::from_translation(Vec3::Y * (level + BRIM * (1.0 - flat))) * Mat4::from_scale(Vec3::new(1.0, flat, 1.0)) });
            }
        }
        list
    }
}
