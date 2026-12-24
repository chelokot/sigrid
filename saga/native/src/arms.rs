use crate::{body::Body, contact::{FAR, Hull, region, smoothstep}, fingers::{Feel, Fingers, Grip}, hands::{Hand, JOINTS}, skeleton::Skeleton, steady::{Noise, Spring, Steady, Steady3, Swivel}};
use glam::{Mat3, Quat, Vec2, Vec3};

const SMALLER: f32 = 0.90;
const VIEW: f32 = 1.75;
const KNUCKLE: usize = 9;
const TIPS: [usize; 6] = [4, 8, 12, 16, 20, 9];
const PALM: [f32; 2] = [0.035, 0.008];
const HOLD: f32 = 2.5;
const DOUBT: f32 = 0.1;
const LOW: f32 = -0.07;
const GONE: f32 = 0.004;
const BEHIND: f32 = -0.03;
const RISE: f32 = 0.15;
const FALL: f32 = 0.22;
const ROLL: f32 = 0.5;
const OPENED: f32 = 0.25;
const LAG: f32 = 0.07;
const LEAP: f32 = 0.22;
const PROOF: usize = 3;
const FACE: Vec2 = Vec2::new(0.078, 0.115);
const CHIN: f32 = 0.030;
const SKIN: f32 = 0.004;
const PLACE: Noise = Noise { floor: 0.8, size: 0.0018 };
const DEPTH: Noise = Noise { floor: 0.5, size: 0.006 };
const TURN: Noise = Noise { floor: 0.6, size: 0.035 };
const SURE: [f32; 2] = [0.55, 0.97];
const TRUST: f32 = 0.08;
const ELBOW: Noise = Noise { floor: 0.5, size: 0.012 };
const TIP: Noise = Noise { floor: 0.5, size: 0.002 };
const CONTACT: Noise = Noise { floor: 0.8, size: 0.06 };

#[derive(Clone, Copy)]
pub struct Reach {
    pub share: f32,
    pub palm_at: Vec3,
    elbow: Vec3,
    palm: Mat3,
    tip: Vec3,
    grip: Grip,
    pub touch: f32,
}

impl Default for Reach {
    fn default() -> Self {
        Self { share: 0.0, palm_at: Vec3::ZERO, elbow: Vec3::NEG_Y, palm: Mat3::IDENTITY, tip: Vec3::Y * 0.1, grip: Grip::default(), touch: 0.0 }
    }
}

fn frame(points: &[Vec3; 4]) -> Mat3 {
    let [wrist, index, middle, pinky] = *points;
    let along = (middle - wrist).normalize();
    let across = (index - pinky).reject_from_normalized(along).normalize();
    Mat3::from_cols(across, along, across.cross(along))
}

fn facing(point: Vec3) -> Vec3 {
    point * Vec3::new(1.0, -1.0, -1.0)
}

#[derive(Default)]
struct Track {
    goal: Reach,
    absent: f32,
    lowered: f32,
    wrist: Vec3,
    anchor: Vec3,
    place: Steady3,
    depth: Steady,
    tip: Steady3,
    elbow: Steady3,
    turn: Swivel,
    feel: Feel,
    contact: Steady,
    spring: Spring,
    rise: Spring,
    leaps: usize,
}

#[derive(Default)]
pub struct Gestures {
    tracks: [Track; 2],
    eyes: Option<Vec3>,
}

impl Gestures {
    pub fn follow(&mut self, hands: &[Option<Hand>; 2], eyes: Option<Vec3>, body: Option<&Body>, lens: (f32, Vec2), dt: f32) {
        self.eyes = eyes.or(self.eyes);
        for (side, track) in self.tracks.iter_mut().enumerate() {
            if let Some(body) = body {
                let [shoulder, elbow, wrist] = [body.shoulders[side], body.elbows[side], body.wrists[side]].map(facing);
                let pole = (elbow - shoulder).reject_from((wrist - shoulder).normalize());
                track.goal.elbow = track.elbow.next(pole, [ELBOW; 3], dt * 2.0);
                track.wrist = wrist - facing((body.shoulders[0] + body.shoulders[1]) / 2.0);
            }
            let (Some(hand), Some(eyes)) = (&hands[side], self.eyes) else {
                track.vanish(dt);
                continue;
            };
            if track.goal.share == 0.0 {
                *track = Track { goal: track.goal, elbow: track.elbow, wrist: track.wrist, ..Track::default() };
            }
            let nearer = |j: usize| eyes.z - hand.depth - hand.solid[j].z;
            let across = |at: Vec2| (at - lens.1) / lens.0 * eyes.z - eyes.truncate();
            let aside = across((hand.flat[0] + hand.flat[KNUCKLE]) / 2.0) * Vec2::new(1.0, -1.0);
            let far = track.goal.palm_at.truncate().distance(aside);
            if track.goal.share > 0.0 && far > LEAP && track.leaps < PROOF {
                track.leaps += 1;
                track.vanish(dt);
                continue;
            }
            if track.leaps == PROOF {
                (track.place, track.depth) = Default::default();
            }
            (track.leaps, track.absent, track.lowered) = (0, 0.0, 0.0);
            let solid: [Vec3; JOINTS] = hand.solid.map(facing);
            let palm = frame(&[solid[0], solid[5], solid[9], solid[17]]);
            let turn = Quat::from_mat3(&palm);
            let trust = TRUST.max(smoothstep(hand.sure, SURE[0], SURE[1]) * track.turn.agreement(turn));
            let over = |j: usize| {
                let off = (across(hand.flat[j]) - Vec2::new(0.0, CHIN)) / FACE;
                (1.0 - smoothstep(off.length(), 0.9, 1.25)) * (1.0 - smoothstep((nearer(j) - 0.015).abs(), 0.05, 0.11))
            };
            let (touch, ahead) = TIPS.iter().map(|&j| (over(j), nearer(j))).fold((0.0f32, f32::MAX), |(most, least), (share, ahead)| (most.max(share), if share > 0.3 { least.min(ahead) } else { least }));
            let touch = track.contact.next(touch, CONTACT, dt);
            let rest = nearer(KNUCKLE).max(BEHIND);
            let resting = if ahead < f32::MAX { rest + (SKIN - ahead) * touch } else { rest };
            let ahead = track.depth.next(resting, DEPTH.thick(trust), dt) * SMALLER;
            let aside = track.place.next(aside.extend(0.0), [PLACE; 3], dt).truncate();
            track.goal.touch = touch;
            track.goal.palm_at = (aside * (1.0 - ahead / VIEW)).extend(ahead);
            track.anchor = track.goal.palm_at - track.wrist;
            let (tips, shares) = TIPS.iter().map(|&j| (solid[j] * over(j), over(j))).fold((Vec3::ZERO, 0.0), |(sum, all), (tip, share)| (sum + tip, all + share));
            if shares > 0.3 {
                track.goal.tip = track.tip.next(palm.transpose() * (tips / shares - (solid[0] + solid[KNUCKLE]) / 2.0), [TIP.thick(trust); 3], dt);
            }
            track.goal.palm = Mat3::from_quat(track.turn.next(turn, TURN.thick(trust), dt));
            track.goal.grip = track.feel.follow(&solid, palm, side, trust, dt);
        }
    }

    pub fn update(&mut self, dt: f32) -> [Reach; 2] {
        self.tracks.each_mut().map(|track| {
            let up = track.goal.palm_at != Vec3::ZERO && track.lowered < DOUBT && track.absent < HOLD;
            if track.goal.share == 0.0 {
                track.spring = Spring::rest(track.goal.palm_at);
            }
            let share = track.rise.pull(Vec3::X * f32::from(u8::from(up)), if up { RISE } else { FALL }, dt).x;
            track.goal.share = if !up && share < GONE { 0.0 } else { share };
            Reach { palm_at: track.spring.pull(track.goal.palm_at, LAG, dt), ..track.goal }
        })
    }
}

impl Track {
    fn vanish(&mut self, dt: f32) {
        self.absent += dt;
        if self.wrist.y < LOW {
            self.lowered += dt;
        } else if self.goal.share > 0.0 && self.absent > DOUBT {
            self.goal.palm_at = self.place.next(self.anchor + self.wrist, [PLACE; 3], dt);
        }
    }
}

struct Limb {
    bones: [usize; 3],
    fingers: Fingers,
    rest: [Quat; 3],
    palm: f32,
    home: [Mat3; 3],
}

struct Berth {
    bone: usize,
    centre: Vec3,
    half: Vec3,
}

impl Berth {
    fn new(hull: &Hull, skeleton: &Skeleton, bone: &str, mask: u16, low: f32, room: f32) -> Self {
        let points = || hull.probes(mask).into_iter().map(|i| hull.rest[i]).filter(|p| p.y > low);
        let (least, most) = points().fold((Vec3::MAX, Vec3::MIN), |(l, h), p| (l.min(p), h.max(p)));
        let bone = skeleton.id(bone);
        let centre = (least + most) / 2.0;
        Self { bone, centre, half: (most - least) / 2.0 + room }
    }

    fn clear(&self, skeleton: &Skeleton, at: Vec3) -> Vec3 {
        let bone = &skeleton.bones[self.bone];
        let world = bone.world * bone.inverse;
        let from = (world.inverse().transform_point3(at) - self.centre) / self.half;
        let far = from.length();
        if far >= 1.0 { at } else { world.transform_point3(self.centre + (from + Vec3::Z * 0.4 * (1.0 - far)).normalize() * self.half) }
    }
}

pub struct Arms {
    limbs: [Limb; 2],
    berths: [Berth; 2],
}

fn basis(along: Vec3, hinge: Vec3) -> Mat3 {
    let hinge = hinge.reject_from_normalized(along).normalize();
    Mat3::from_cols(along, hinge, along.cross(hinge))
}

impl Arms {
    pub fn new(hull: &Hull, skeleton: &Skeleton) -> Self {
        let limbs = [0, 1].map(|number| {
            let side = ["l", "r"][number];
            let id = |name: &str| skeleton.id(&format!("{name}_{side}"));
            let bones = ["upperarm", "lowerarm", "hand"].map(id);
            let at = |bone: usize| skeleton.bones[bone].rest.w_axis.truncate();
            let [root, mid, tip] = bones.map(at);
            let hinge = (mid - root).cross(tip - mid).normalize();
            let knuckles = [bones[2], id("index_01"), id("middle_01"), id("pinky_01")];
            Limb {
                bones,
                palm: at(knuckles[0]).distance(at(knuckles[2])) / 2.0,
                fingers: Fingers::new(hull, skeleton, number, frame(&knuckles.map(at))),
                rest: bones.map(|b| Quat::from_mat4(&skeleton.bones[b].rest)),
                home: [basis((mid - root).normalize(), hinge), basis((tip - mid).normalize(), hinge), frame(&knuckles.map(at))],
            }
        });
        let berths = [Berth::new(hull, skeleton, "spine_03", region::TRUNK, 1.05, PALM[0]), Berth::new(hull, skeleton, "head", region::HEAD, 0.0, PALM[1])];
        Self { limbs, berths }
    }

    pub fn tightest(&self, skeleton: &Skeleton, reaches: &[Reach; 2]) -> [f32; 2] {
        let raised = self.limbs.iter().zip(reaches).filter(|(_, reach)| reach.share > OPENED);
        raised.map(|(limb, _)| limb.fingers.tightest(skeleton)).fold([FAR; 2], |[a, b], [c, d]| [a.min(c), b.min(d)])
    }

    pub fn reach(&self, skeleton: &mut Skeleton, eyes: Vec3, scene: Quat, reaches: &[Reach; 2]) {
        for (limb, reach) in self.limbs.iter().zip(reaches) {
            if reach.share > 0.0 {
                let palm = Mat3::from_quat(scene) * reach.palm;
                let at = eyes + scene * reach.palm_at;
                let (tip, wrist) = (at + palm * reach.tip, at - palm.y_axis * limb.palm);
                let tilt = Quat::from_rotation_arc((tip - wrist).normalize(), (tip - self.berths[0].clear(skeleton, wrist)).normalize());
                let tilt = Quat::IDENTITY.slerp(tilt, reach.touch);
                let at = self.berths.iter().fold(tip + tilt * (at - tip), |at, berth| at.lerp(berth.clear(skeleton, at), 1.0 - reach.touch));
                limb.reach(skeleton, at, scene, Mat3::from_quat(tilt) * palm, reach);
            }
        }
    }
}

impl Limb {
    fn all(&self) -> impl Iterator<Item = usize> + '_ {
        self.bones.iter().copied().chain(self.fingers.all())
    }

    fn reach(&self, skeleton: &mut Skeleton, at: Vec3, scene: Quat, palm: Mat3, reach: &Reach) {
        let calm: Vec<Quat> = self.all().map(|b| skeleton.bones[b].turn).collect();
        let [upper, lower, hand] = self.bones;
        let root = skeleton.point(upper);
        let (u, l) = (root.distance(skeleton.point(lower)), skeleton.point(lower).distance(skeleton.point(hand)));
        let gap = at - palm.y_axis * self.palm - root;
        let far = gap.length();
        let along = gap / far;
        let most = (u + l) * 0.995;
        let span = if far > most * 0.9 { most * (0.9 + 0.1 * (1.0 - (-(far / most - 0.9) / 0.1).exp())) } else { far.max((u - l).abs() + 0.08) };
        let pole = (scene * reach.elbow + Vec3::NEG_Y * 0.06).reject_from_normalized(along).normalize();
        let ahead = (u * u - l * l + span * span) / (2.0 * span);
        let elbow = along * ahead + pole * (u * u - ahead * ahead).max(0.0).sqrt();
        let hinge = along.cross(-pole);
        let (first, second) = (elbow.normalize(), (along * span - elbow).normalize());
        let turned = |k: usize, now: Mat3| Quat::from_mat3(&(now * self.home[k].transpose())) * self.rest[k];
        let wrist = turned(2, palm);
        let forearm = turned(1, basis(second, hinge));
        let straight = forearm * (self.rest[1].inverse() * self.rest[2]);
        let off = wrist * straight.inverse();
        let twist = 2.0 * off.xyz().dot(second).atan2(off.w);
        let twist = (twist + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
        skeleton.aim(upper, turned(0, basis(first, hinge)));
        skeleton.aim(lower, Quat::from_axis_angle(second, twist * ROLL) * forearm);
        skeleton.aim(hand, wrist);
        skeleton.refresh(upper);
        self.fingers.close(skeleton, palm, &reach.grip);
        if reach.share < 1.0 {
            for (k, (bone, calm)) in self.all().zip(calm).enumerate() {
                let share = if k < self.bones.len() { reach.share } else { smoothstep(reach.share, 0.0, OPENED) };
                skeleton.bones[bone].turn = calm.slerp(skeleton.bones[bone].turn, share);
            }
            skeleton.refresh(upper);
        }
    }
}
