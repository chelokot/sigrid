use crate::{body::Body, contact::{Hull, region, smoothstep}, hands::{Hand, JOINTS}, skeleton::Skeleton, steady::{Pace, Steady, Steady3}};
use glam::{Mat3, Quat, Vec2, Vec3};

const FINGERS: [&str; 5] = ["thumb", "index", "middle", "ring", "pinky"];
const SMALLER: f32 = 0.90;
const VIEW: f32 = 1.75;
const KNUCKLE: usize = 9;
const PALM: f32 = 0.035;
const HOLD: f32 = 0.30;
const BEHIND: f32 = -0.03;
const RISE: f32 = 16.0;
const FALL: f32 = 5.0;
const ROLL: f32 = 0.5;
const PLACE: Pace = Pace { calm: 3.0, haste: 14.0 };
const DEPTH: Pace = Pace { calm: 1.0, haste: 5.0 };
const TURN: Pace = Pace { calm: 3.0, haste: 2.5 };
const ELBOW: Pace = Pace { calm: 1.2, haste: 1.5 };

#[derive(Clone, Copy)]
pub struct Reach {
    pub share: f32,
    palm_at: Vec3,
    elbow: Vec3,
    palm: Mat3,
    fingers: [[Vec3; 3]; 5],
}

impl Default for Reach {
    fn default() -> Self {
        Self { share: 0.0, palm_at: Vec3::ZERO, elbow: Vec3::NEG_Y, palm: Mat3::IDENTITY, fingers: [[Vec3::Y; 3]; 5] }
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
    place: Steady3,
    depth: Steady,
    elbow: Steady3,
    axes: [Steady3; 2],
    fingers: [[Steady3; 3]; 5],
}

#[derive(Default)]
pub struct Gestures {
    tracks: [Track; 2],
}

impl Gestures {
    pub fn follow(&mut self, hands: &[Option<Hand>; 2], eyes: Option<Vec3>, body: Option<&Body>, lens: (f32, Vec2), dt: f32) {
        for (side, track) in self.tracks.iter_mut().enumerate() {
            if let Some(body) = body {
                let [shoulder, elbow, wrist] = [body.shoulders[side], body.elbows[side], body.wrists[side]].map(facing);
                let pole = (elbow - shoulder).reject_from((wrist - shoulder).normalize());
                track.goal.elbow = track.elbow.next(pole, [ELBOW; 3], dt);
            }
            let (Some(hand), Some(eyes)) = (&hands[side], eyes) else {
                track.absent += dt;
                continue;
            };
            if track.goal.share == 0.0 {
                *track = Track { goal: track.goal, elbow: track.elbow, ..Track::default() };
            }
            track.absent = 0.0;
            let ahead = track.depth.next((eyes.z - hand.depth - hand.solid[KNUCKLE].z).max(BEHIND), DEPTH, dt) * SMALLER;
            let aside = ((hand.flat[0] + hand.flat[KNUCKLE]) / 2.0 - lens.1) / lens.0 * eyes.z - eyes.truncate();
            let aside = track.place.next((aside * Vec2::new(1.0, -1.0)).extend(0.0), [PLACE; 3], dt).truncate();
            track.goal.palm_at = (aside * (1.0 - ahead / VIEW)).extend(ahead);
            let solid: [Vec3; JOINTS] = hand.solid.map(facing);
            let palm = frame(&[solid[0], solid[5], solid[9], solid[17]]);
            let [sideways, forwards] = &mut track.axes;
            let along = forwards.next(palm.y_axis, [TURN; 3], dt).normalize();
            let across = sideways.next(palm.x_axis, [TURN; 3], dt).reject_from_normalized(along).normalize();
            track.goal.palm = Mat3::from_cols(across, along, across.cross(along));
            for (finger, (goals, steadies)) in track.goal.fingers.iter_mut().zip(&mut track.fingers).enumerate() {
                for (k, (goal, steady)) in goals.iter_mut().zip(steadies).enumerate() {
                    let from = 1 + finger * 4 + k;
                    *goal = steady.next((solid[from + 1] - solid[from]).normalize(), [TURN; 3], dt).normalize();
                }
            }
        }
    }

    pub fn update(&mut self, dt: f32) -> [Reach; 2] {
        self.tracks.each_mut().map(|track| {
            let seen = track.absent < HOLD && track.place_known();
            let step = if seen { RISE * dt * 0.5 } else { -FALL * dt * 0.5 };
            track.goal.share = (track.goal.share + step).clamp(0.0, 1.0);
            Reach { share: smoothstep(track.goal.share, 0.0, 1.0), ..track.goal }
        })
    }
}

impl Track {
    fn place_known(&self) -> bool {
        self.goal.palm_at != Vec3::ZERO
    }
}

struct Limb {
    bones: [usize; 3],
    fingers: [[usize; 3]; 5],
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
    fn new(hull: &Hull, skeleton: &Skeleton, bone: &str, mask: u16, low: f32) -> Self {
        let points = || hull.probes(mask).into_iter().map(|i| hull.rest[i]).filter(|p| p.y > low);
        let (least, most) = points().fold((Vec3::MAX, Vec3::MIN), |(l, h), p| (l.min(p), h.max(p)));
        let bone = skeleton.id(bone);
        let centre = (least + most) / 2.0;
        Self { bone, centre, half: (most - least) / 2.0 + PALM }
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
        let limbs = ["l", "r"].map(|side| {
            let id = |name: &str| skeleton.id(&format!("{name}_{side}"));
            let bones = ["upperarm", "lowerarm", "hand"].map(id);
            let at = |bone: usize| skeleton.bones[bone].rest.w_axis.truncate();
            let [root, mid, tip] = bones.map(at);
            let hinge = (mid - root).cross(tip - mid).normalize();
            let knuckles = [bones[2], id("index_01"), id("middle_01"), id("pinky_01")];
            Limb {
                bones,
                palm: at(knuckles[0]).distance(at(knuckles[2])) / 2.0,
                fingers: FINGERS.map(|finger| [1, 2, 3].map(|k| id(&format!("{finger}_0{k}")))),
                rest: bones.map(|b| Quat::from_mat4(&skeleton.bones[b].rest)),
                home: [basis((mid - root).normalize(), hinge), basis((tip - mid).normalize(), hinge), frame(&knuckles.map(at))],
            }
        });
        let berths = [Berth::new(hull, skeleton, "spine_03", region::TRUNK, 1.05), Berth::new(hull, skeleton, "head", region::HEAD, 0.0)];
        Self { limbs, berths }
    }

    pub fn reach(&self, skeleton: &mut Skeleton, eyes: Vec3, scene: Quat, reaches: &[Reach; 2]) {
        for (limb, reach) in self.limbs.iter().zip(reaches) {
            if reach.share > 0.0 {
                let at = self.berths.iter().fold(eyes + scene * reach.palm_at, |at, berth| berth.clear(skeleton, at));
                limb.reach(skeleton, at, scene, reach);
            }
        }
    }
}

impl Limb {
    fn all(&self) -> impl Iterator<Item = usize> + '_ {
        self.bones.iter().copied().chain(self.fingers.iter().flatten().copied())
    }

    fn reach(&self, skeleton: &mut Skeleton, at: Vec3, scene: Quat, reach: &Reach) {
        let calm: Vec<Quat> = self.all().map(|b| skeleton.bones[b].turn).collect();
        let [upper, lower, hand] = self.bones;
        let root = skeleton.point(upper);
        let (u, l) = (root.distance(skeleton.point(lower)), skeleton.point(lower).distance(skeleton.point(hand)));
        let gap = at - scene * reach.palm.y_axis * self.palm - root;
        let far = gap.length();
        let along = gap / far;
        let most = (u + l) * 0.995;
        let span = if far > most * 0.9 { most * (0.9 + 0.1 * (1.0 - (-(far / most - 0.9) / 0.1).exp())) } else { far.max((u - l).abs() + 0.08) };
        let pole = (scene * reach.elbow + Vec3::NEG_Y * 0.06).reject_from_normalized(along).normalize();
        let ahead = (u * u - l * l + span * span) / (2.0 * span);
        let elbow = along * ahead + pole * (u * u - ahead * ahead).max(0.0).sqrt();
        let hinge = along.cross(-pole);
        let palm = Mat3::from_quat(scene) * reach.palm;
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
        for (bones, goals) in self.fingers.iter().zip(&reach.fingers) {
            for (&bone, &goal) in bones.iter().zip(goals) {
                let now = skeleton.bones[bone].world.y_axis.truncate().normalize();
                skeleton.spin(bone, Quat::from_rotation_arc(now, (scene * goal).normalize()));
                skeleton.refresh(bone);
            }
        }
        if reach.share < 1.0 {
            for (bone, calm) in self.all().zip(calm) {
                skeleton.bones[bone].turn = calm.slerp(skeleton.bones[bone].turn, reach.share);
            }
            skeleton.refresh(upper);
        }
    }
}
