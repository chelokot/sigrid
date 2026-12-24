use crate::{arms::Hold, contact::smoothstep, face::Marks, hands::Hand, loot::{Held, TANKARD, THINGS}, sigrid::Sigrid, things::{Kind, Thing}};
use glam::{Mat4, Vec2, Vec3};

const HORN: usize = 1;
const MOST: f32 = 0.5;
const TAKE: f32 = 0.45;
const KEEP: f32 = 1.6;
const NEAR: f32 = 0.10;
const SMALL: f32 = 0.22;
const CRUMB: f32 = 0.05;
const MORSEL: usize = 2;
const TIPS: f32 = 0.08;
const GRASPED: f32 = 0.2;
const FADING: [f32; 2] = [2.6, 1.2];
const PLAIN: f32 = 0.42;
const MEMORY: f32 = 1.5;
const MISTAKEN: f32 = 1.8;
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
    votes: [f32; THINGS.len()],
    piece: usize,
    proof: f32,
    last: Option<Thing>,
    small: bool,
    share: f32,
    near: f32,
    sip: f32,
    drinking: bool,
    taken: usize,
}

#[derive(Default)]
pub struct Keeper {
    since: f32,
    face: f32,
    lips: Vec2,
    palms: [Palm; 2],
    fixtures: Vec<Fixture>,
}

fn piece(thing: &Thing, face: f32) -> Option<usize> {
    let large = thing.size.max_element() / face;
    match thing.kind {
        Kind::Cup | Kind::Bottle if large < SMALL => None,
        Kind::Headphones => None,
        _ if large < CRUMB => None,
        _ if large < SMALL => Some(MORSEL),
        Kind::Cup => Some(TANKARD),
        Kind::Bottle => Some(HORN),
        Kind::Meat | Kind::Bread => Some(MORSEL),
        Kind::Fruit => Some(3),
        Kind::Stick => Some(4),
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
        if let Some(marks) = marks {
            let [low, high] = marks.span();
            (self.face, self.lips) = ((high.y - low.y) as f32, marks.at[LIPS[0]].midpoint(marks.at[LIPS[1]]).as_vec2());
        }
        let (face, lips) = (self.face, self.lips);
        if face == 0.0 {
            return;
        }
        let tips = [0, 1].map(|side| hands[side].as_ref().map(|hand| hand.flat[4].midpoint(hand.flat[8])));
        let grips = [0, 1].map(|side| hands[side].as_ref().map(|hand| (hand.flat[5] + hand.flat[17] + hand.flat[8] + hand.flat[4]) / 4.0));
        if let Some(things) = things {
            let since = std::mem::take(&mut self.since).min(MOST);
            let known = |thing: &Thing| self.fixtures.iter().any(|fixture| fixture.age > STILL && fixture.thing.kind == thing.kind && fixture.thing.same(thing) > SAME);
            let seen = [0, 1].map(|side| {
                let palm = &self.palms[side];
                let choice = things.iter().enumerate().filter(|(_, thing)| piece(thing, face).is_some() && !known(thing) && (palm.share > 0.5 || thing.sure > PLAIN || thing.size.max_element() < face * SMALL));
                let reached = choice.filter_map(|(k, thing)| {
                    let small = thing.size.max_element() < face * SMALL;
                    let far = match if small { tips[side] } else { grips[side] } {
                        _ if palm.share > 0.5 && palm.last.as_ref().is_some_and(|last| last.same(thing) > GRASPED) => 0.0,
                        Some(grip) => thing.away(grip),
                        None if palm.share > 0.5 => thing.away(lips),
                        None => return None,
                    };
                    (far < face * NEAR).then_some((k, piece(thing, face)?, thing.sure - far / face))
                });
                reached.collect::<Vec<_>>()
            });
            let held = seen.each_ref().map(|list| list.iter().max_by(|a, b| a.2.total_cmp(&b.2)).map(|&(k, ..)| k));
            for ((palm, choice), list) in self.palms.iter_mut().zip(&held).zip(&seen) {
                palm.votes.iter_mut().for_each(|vote| *vote *= (-since / MEMORY).exp());
                list.iter().for_each(|&(k, piece, _)| palm.votes[piece] += things[k].sure * since);
                let Some(thing) = choice.map(|k| &things[k]) else {
                    palm.proof = (palm.proof - since * FADING[usize::from(palm.small)]).max(0.0);
                    continue;
                };
                let wanted = (0..THINGS.len()).max_by(|&a, &b| palm.votes[a].total_cmp(&palm.votes[b])).unwrap();
                if palm.share < 0.1 {
                    (palm.piece, palm.taken) = (wanted, 0);
                } else if palm.votes[wanted] > palm.votes[palm.piece] * MISTAKEN {
                    palm.proof = 0.0;
                    continue;
                }
                palm.proof = (palm.proof + since * (0.5 + thing.sure)).min(KEEP);
                palm.last = Some(thing.clone());
                palm.small = thing.size.max_element() < face * SMALL;
                palm.near = thing.away(lips) / face;
            }
            self.furnish(things, &held, since);
        }
        for (palm, tip) in self.palms.iter_mut().zip(tips) {
            if let (true, Some(tip)) = (palm.small, tip) {
                palm.near = (tip.distance(lips) / face - TIPS).max(0.0);
            }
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
