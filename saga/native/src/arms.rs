use crate::{body::Body, contact::{FAR, Hull, region, smoothstep}, fingers::{Feel, Fingers, Grip}, hands::{Hand, JOINTS}, loot::{Grasp, Lace}, skeleton::Skeleton, steady::{Noise, Spring, Steady, Steady3, Swivel}};
use glam::{FloatExt, Mat3, Mat4, Quat, Vec2, Vec3};

const SMALLER: f32 = 0.90;
const VIEW: f32 = 1.75;
const KNUCKLE: usize = 9;
const MIDDLE: usize = 12;
const TIPS: [usize; 6] = [4, 8, 12, 16, 20, 9];
const PALM: [f32; 2] = [0.035, 0.008];
const HOLD: f32 = 2.5;
const DOUBT: f32 = 0.2;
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
const WAIST: f32 = 1.05;
const LANES: usize = 8;
const FAINT: f32 = 0.001;
const TILTS: [f32; 2] = [-1.25, 0.35];
const ASIDE: f32 = 0.9;
const LIPS: Vec3 = Vec3::new(0.0, -0.0635, 0.0);
const ARRIVAL: f32 = 0.08;
const BLINK: f32 = 0.1;
const CRUST: f32 = 0.004;
const CROSSED: [f32; 2] = [0.0, 0.03];
pub const LACED: f32 = 0.5;
const LACING: f32 = 5.0;
const UNLACED: f32 = 0.19;
const CHEEK: f32 = 0.075;
const JAW: [f32; 2] = [-0.15, -0.09];
const LAZY: f32 = 0.02;
const LEAD: f32 = 0.020;
const PAD: f32 = 0.010;
const SWING: f32 = 1.1;
const EFFORT: f32 = 0.05;
const BLEND: f32 = 0.006;
const WIDTH: f32 = 0.018;
const ROOM: f32 = 0.006;
const FIRM: f32 = 0.7;
const SLEEVE: f32 = 0.042;
const CONTACT: Noise = Noise { floor: 0.8, size: 0.06 };

#[derive(Clone, Copy, Default)]
pub struct Hold {
    pub piece: usize,
    pub share: f32,
    pub sip: f32,
}

#[derive(Clone, Copy)]
pub struct Reach {
    pub share: f32,
    pub palm_at: Vec3,
    elbow: Vec3,
    palm: Mat3,
    mark: Vec3,
    shares: [f32; 6],
    grip: Grip,
    pub touch: f32,
    pub hold: Hold,
    pub lace: f32,
    apart: f32,
}

impl Default for Reach {
    fn default() -> Self {
        Self { share: 0.0, palm_at: Vec3::ZERO, elbow: Vec3::NEG_Y, palm: Mat3::IDENTITY, mark: Vec3::ZERO, shares: [0.0; 6], grip: Grip::default(), touch: 0.0, hold: Hold::default(), lace: 0.0, apart: 0.0 }
    }
}

impl Reach {
    pub fn laced(palm_at: Vec3, palm: Mat3, apart: f32) -> Self {
        Self { share: 1.0, palm_at, palm, lace: 1.0, apart, ..Self::default() }
    }

    pub fn holding(palm_at: Vec3, palm: Mat3, hold: Hold) -> Self {
        Self { share: 1.0, palm_at, palm, hold, ..Self::default() }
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
    present: f32,
    absent: f32,
    lowered: f32,
    wrist: Vec3,
    anchor: Vec3,
    place: Steady3,
    depth: Steady,
    mark: Steady3,
    shares: [Steady; 6],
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
    crossed: bool,
    apart: Steady,
    lace: f32,
    gap: f32,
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
                *track = Track { present: track.present, goal: track.goal, elbow: track.elbow, wrist: track.wrist, ..Track::default() };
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
            track.present += dt;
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
            let long = |j: usize| solid[j].distance(solid[0]);
            let first = TIPS.map(long).into_iter().fold(0.0, f32::max);
            let shares = TIPS.map(|j| (over(j) + FAINT) * ((long(j) - first) / LEAD).exp());
            let all: f32 = shares.iter().sum();
            let mark = TIPS.iter().zip(shares).map(|(&j, share)| across(hand.flat[j]) * share).sum::<Vec2>() / all * Vec2::new(1.0, -1.0);
            track.goal.mark = track.mark.next(mark.extend(SKIN), [PLACE; 3], dt);
            track.goal.shares = std::array::from_fn(|k| track.shares[k].next(shares[k] / all, CONTACT, dt));
            track.goal.palm = Mat3::from_quat(track.turn.next(turn, TURN.thick(trust), dt));
            track.goal.grip = track.feel.follow(&solid, palm, side, trust, dt);
        }
        if let ([Some(left), Some(right)], Some(eyes)) = (hands, self.eyes) {
            let way = |j: usize| (left.flat[j] - right.flat[j]) / lens.0 * eyes.z;
            let (knuckles, tips) = (way(KNUCKLE), way(MIDDLE));
            let past = -tips.dot(knuckles.normalize());
            self.crossed = past > CROSSED[usize::from(!self.crossed)] && knuckles.length() < UNLACED;
            self.gap = self.apart.next(knuckles.length(), DEPTH.thick(1.0), dt);
        }
        self.crossed &= hands.iter().any(Option::is_some);
    }

    pub fn update(&mut self, holds: [Hold; 2], dt: f32) -> [Reach; 2] {
        let laced = self.crossed && self.tracks.iter().all(|track| track.goal.share > LACED) && holds.iter().all(|hold| hold.share == 0.0);
        self.lace = (self.lace + if laced { LACING } else { -LACING } * dt).clamp(0.0, 1.0);
        let (lace, apart) = (self.lace, self.gap);
        let mut holds = holds.into_iter();
        self.tracks.each_mut().map(|track| {
            track.goal.hold = holds.next().unwrap();
            let firm = track.goal.hold.share > 0.5 || self.crossed && lace > 0.5;
            let up = track.goal.palm_at != Vec3::ZERO && (track.goal.share > 0.0 || track.present > ARRIVAL) && (firm || track.lowered < DOUBT && track.absent < HOLD);
            if track.goal.share == 0.0 {
                track.spring = Spring::rest(track.goal.palm_at);
            }
            let share = track.rise.pull(Vec3::X * f32::from(u8::from(up)), if up { RISE } else { FALL }, dt).x;
            track.goal.share = if !up && share < GONE { 0.0 } else { share };
            Reach { palm_at: track.spring.pull(track.goal.palm_at, LAG, dt), lace, apart, ..track.goal }
        })
    }
}

impl Track {
    fn vanish(&mut self, dt: f32) {
        self.absent += dt;
        if self.absent > BLINK {
            self.present = 0.0;
        }
        if self.wrist.y < LOW {
            self.lowered += dt;
        } else if self.goal.share > 0.0 && self.absent > DOUBT {
            self.goal.palm_at = self.place.next(self.anchor + self.wrist, [PLACE; 3], dt);
        }
    }
}

struct Limb {
    bones: [usize; 3],
    knuckle: usize,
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
    grasp: Grasp,
    seats: [Mat4; 2],
    face: Shell,
    trunk: Shell,
    berths: [Berth; 2],
}

type Lanes = [[f32; LANES]; 3];

struct Shell {
    bone: usize,
    points: Vec<Lanes>,
    aims: Vec<Lanes>,
}

fn lanes(list: &[Vec3], blank: Vec3) -> Vec<Lanes> {
    list.chunks(LANES).map(|some| [0, 1, 2].map(|axis| std::array::from_fn(|k| some.get(k).unwrap_or(&blank)[axis]))).collect()
}

impl Shell {
    fn new(hull: &Hull, skeleton: &Skeleton, bone: &str, mask: u16) -> Self {
        let probes: Vec<usize> = hull.probes(mask).into_iter().filter(|&i| hull.rest[i].y > WAIST).collect();
        let pick = |list: &[Vec3]| probes.iter().map(|&i| list[i]).collect::<Vec<_>>();
        Self { bone: skeleton.id(bone), points: lanes(&pick(&hull.rest), Vec3::splat(1e3)), aims: lanes(&pick(&hull.aim), Vec3::ZERO) }
    }

    fn depth(&self, skeleton: &Skeleton, at: Vec3, size: f32) -> f32 {
        let bone = &skeleton.bones[self.bone];
        let at = (bone.world * bone.inverse).inverse().transform_point3(at);
        let (mut near, mut side) = ([f32::MAX; LANES], [0.0; LANES]);
        for ([x, y, z], [u, v, w]) in self.points.iter().zip(&self.aims) {
            for k in 0..LANES {
                let (x, y, z) = (at.x - x[k], at.y - y[k], at.z - z[k]);
                let far = x * x + y * y + z * z;
                let closer = far < near[k];
                side[k] = if closer { x * u[k] + y * v[k] + z * w[k] } else { side[k] };
                near[k] = if closer { far } else { near[k] };
            }
        }
        let (near, side) = near.into_iter().zip(side).fold((f32::MAX, 0.0), |a, b| if b.0 < a.0 { b } else { a });
        (size - near.sqrt().copysign(side)).max(0.0)
    }

    fn way_out(&self, skeleton: &Skeleton, at: Vec3, size: f32, ahead: Vec3) -> Option<f32> {
        let bone = &skeleton.bones[self.bone];
        let local = (bone.world * bone.inverse).inverse();
        let (from, way) = (local.transform_point3(at), local.transform_vector3(ahead).normalize());
        let mut most = [f32::MIN; LANES];
        for [x, y, z] in &self.points {
            for k in 0..LANES {
                let (x, y, z) = (x[k] - from.x, y[k] - from.y, z[k] - from.z);
                let far = x * way.x + y * way.y + z * way.z;
                let room = size * size - (x * x + y * y + z * z) + far * far;
                let out = if room > 0.0 { far + room.max(0.0).sqrt() } else { f32::MIN };
                most[k] = if out > most[k] { out } else { most[k] };
            }
        }
        Some(most.into_iter().fold(f32::MIN, f32::max)).filter(|&out| out > f32::MIN)
    }
}

fn gentlest<const N: usize>(most: f32, effort: f32, harm: impl Fn(f32) -> f32) -> (f32, f32) {
    let tries: [(f32, f32, f32); N] = std::array::from_fn(|k| {
        let share = k as f32 / (N - 1) as f32;
        let harm = harm(share);
        (share, harm, harm + most * share * effort)
    });
    let best = tries.iter().fold(f32::MAX, |least, a| least.min(a.2));
    let (sum, share, harm) = tries.iter().fold((0.0, 0.0, 0.0), |(sum, share, harm), a| {
        let weight = ((best - a.2) / BLEND).exp();
        (sum + weight, share + a.0 * weight, harm + a.1 * weight)
    });
    (share / sum, harm / sum)
}

fn basis(along: Vec3, hinge: Vec3) -> Mat3 {
    let hinge = hinge.reject_from_normalized(along).normalize();
    Mat3::from_cols(along, hinge, along.cross(hinge))
}

impl Arms {
    pub fn new(hull: &Hull, skeleton: &Skeleton, grasp: Grasp) -> Self {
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
                knuckle: knuckles[2],
                palm: at(knuckles[0]).distance(at(knuckles[2])) / 2.0,
                fingers: Fingers::new(hull, skeleton, number, frame(&knuckles.map(at))),
                rest: bones.map(|b| Quat::from_mat4(&skeleton.bones[b].rest)),
                home: [basis((mid - root).normalize(), hinge), basis((tip - mid).normalize(), hinge), frame(&knuckles.map(at))],
            }
        });
        let berths = [Berth::new(hull, skeleton, "spine_03", region::TRUNK, WAIST, PALM[0]), Berth::new(hull, skeleton, "head", region::HEAD, 0.0, PALM[1])];
        let seats = [0, 1].map(|side| grasp.grip.seat(side, skeleton.bones[limbs[side].bones[2]].rest.w_axis.truncate().midpoint(skeleton.bones[limbs[side].knuckle].rest.w_axis.truncate())));
        Self { limbs, grasp, seats, berths, face: Shell::new(hull, skeleton, "head", region::HEAD), trunk: Shell::new(hull, skeleton, "spine_03", region::TRUNK) }
    }

    pub fn tightest(&self, skeleton: &Skeleton, reaches: &[Reach; 2]) -> [f32; 2] {
        let raised = self.limbs.iter().zip(reaches).filter(|(_, reach)| reach.share > OPENED);
        raised.map(|(limb, _)| limb.fingers.tightest(skeleton)).fold([FAR; 2], |[a, b], [c, d]| [a.min(c), b.min(d)])
    }

    pub fn reach(&self, skeleton: &mut Skeleton, eyes: Vec3, scene: Quat, reaches: &[Reach; 2]) {
        let laid = reaches.each_ref().map(|reach| (Mat3::from_quat(scene) * reach.palm, eyes + scene * reach.palm_at));
        let lace = (reaches[0].lace > 0.0).then(|| self.grasp.lace(UNLACED.lerp(reaches[0].apart, smoothstep(reaches[0].lace, LACED, 1.0))));
        let near = smoothstep(reaches[0].lace, 0.0, LACED);
        let laid = lace.as_ref().map_or(laid, |lace| self.knit(skeleton, lace, laid, near));
        for (side, (limb, reach)) in self.limbs.iter().zip(reaches).enumerate() {
            if reach.share > 0.0 {
                let touch = smoothstep(reach.touch, 0.0, FIRM) * (1.0 - reach.hold.share) * (1.0 - near);
                let (palm, at) = laid[side];
                let (palm, at) = if reach.hold.share > 0.0 { self.lift(skeleton, side, palm, at, eyes, scene, reach.hold) } else { (palm, at) };
                let calm: Vec<Quat> = limb.all().map(|b| skeleton.bones[b].turn).collect();
                limb.reach(skeleton, None, at, scene, palm, reach);
                let touching = limb.touching(skeleton, &reach.shares);
                let hang = touching - limb.middle(skeleton);
                let (mark, ahead) = (eyes + scene * reach.mark, scene * Vec3::Z);
                let tip = (at + hang).lerp(mark + ahead * self.face.way_out(skeleton, mark, PAD, ahead).unwrap_or(0.0), touch);
                let (swing, out) = if touch > 0.0 { self.part(skeleton, limb, touching, tip, ahead) } else { (Quat::IDENTITY, 0.0) };
                let (swing, tip) = (Quat::IDENTITY.slerp(swing, touch), tip + ahead * out * touch);
                let at = self.berths.iter().fold(tip - swing * hang, |at, berth| at.lerp(berth.clear(skeleton, at), (1.0 - touch) * (1.0 - near)));
                limb.reach(skeleton, Some(&self.trunk), at, scene, Mat3::from_quat(swing) * palm, reach);
                if reach.hold.share > 0.0 {
                    limb.fingers.hold(skeleton, &self.grasp.grip.turns, reach.hold.share);
                }
                if let Some(lace) = &lace {
                    limb.fingers.hold(skeleton, &lace.turns, near);
                }
                limb.settle(skeleton, &calm, reach.share);
            }
        }
    }

    fn knit(&self, skeleton: &Skeleton, lace: &Lace, laid: [(Mat3, Vec3); 2], near: f32) -> [(Mat3, Vec3); 2] {
        let [(left, left_at), (right, right_at)] = laid;
        let aside = (left_at - right_at).normalize();
        let up = (left.x_axis + right.x_axis).reject_from_normalized(aside).normalize();
        let pair = Mat3::from_cols(aside, up, aside.cross(up));
        let own = [0, 1].map(|side| pair * (lace.hands[side].wrist + lace.hands[side].along * self.limbs[side].palm));
        let centre = left_at.midpoint(right_at) - own[0].midpoint(own[1]);
        let push = own.map(|own| self.berths.iter().fold(centre + own, |at, berth| berth.clear(skeleton, at)) - centre - own);
        let push = if push[0].length() > push[1].length() { push[0] } else { push[1] };
        std::array::from_fn(|side| {
            let (palm, at) = laid[side];
            let goal = pair * lace.hands[side].palm();
            (Mat3::from_quat(Quat::from_mat3(&palm).slerp(Quat::from_mat3(&goal), near)), at.lerp(centre + push + own[side], near))
        })
    }

    pub fn gripping(&self, side: usize, held: Mat3) -> Mat3 {
        held * Mat3::from_mat4(self.seats[side]).transpose() * self.limbs[side].home[2]
    }

    fn lift(&self, skeleton: &Skeleton, side: usize, palm: Mat3, at: Vec3, eyes: Vec3, scene: Quat, hold: Hold) -> (Mat3, Vec3) {
        let (limb, seat, piece) = (&self.limbs[side], self.seats[side], &self.grasp.pieces[hold.piece]);
        let seated = Mat3::from_mat4(seat);
        let seen = Mat3::from_quat(scene.inverse()) * palm * limb.home[2].transpose() * seated;
        let way = [-1.0, 1.0][side];
        let back = seen.y_axis.z.atan2(seen.y_axis.y.max(0.0)).clamp(TILTS[0], TILTS[1]);
        let turn = seen.x_axis.z.atan2(way * seen.x_axis.x).clamp(-ASIDE, ASIDE);
        let level = Mat3::from_rotation_y(-way * turn) * Mat3::from_diagonal(Vec3::new(way, 1.0, way));
        let held = Mat3::from_quat(scene) * Mat3::from_rotation_x(back) * level;
        let own = |point: Vec3| held * self.grasp.turned(hold.piece, side, point);
        let rest = |bone: usize| skeleton.bones[bone].rest.w_axis.truncate();
        let arm = held * seated.transpose() * (seat.w_axis.truncate() - rest(limb.bones[2]).midpoint(rest(limb.knuckle)));
        let ahead = scene * Vec3::Z;
        let out = |shell: &Shell, point: Vec3, room: f32| shell.way_out(skeleton, point, room, ahead).unwrap_or(0.0);
        let lips = eyes + scene * LIPS;
        let lips = lips + ahead * out(&self.face, lips, PAD);
        let at = at.lerp(lips - own(piece.mouth) - arm, hold.sip);
        let far = piece.feel.iter().map(|&point| at + arm + own(point)).flat_map(|point| [&self.face, &self.trunk].map(|shell| out(shell, point, CRUST)));
        let at = at + ahead * far.fold(0.0, f32::max);
        let over = piece.feel.iter().map(|&point| scene.inverse() * (at + arm + own(point) - eyes)).map(|seen| (CHEEK + way * seen.x).max(0.0) * smoothstep(seen.y, JAW[0], JAW[1]));
        let at = at - scene * Vec3::X * way * over.fold(0.0, f32::max) * (1.0 - hold.sip) * hold.share;
        (Mat3::from_quat(Quat::from_mat3(&palm).slerp(Quat::from_mat3(&self.gripping(side, held)), hold.share)), at)
    }

    pub fn held(&self, skeleton: &Skeleton, side: usize, piece: usize) -> Mat4 {
        let hand = &skeleton.bones[self.limbs[side].bones[2]];
        hand.world * hand.inverse * self.seats[side] * Mat4::from_mat3(self.grasp.turn(piece, side))
    }

    fn part(&self, skeleton: &Skeleton, limb: &Limb, touching: Vec3, tip: Vec3, ahead: Vec3) -> (Quat, f32) {
        let balls = limb.balls(skeleton);
        let away = Quat::from_rotation_arc((limb.middle(skeleton) - touching).normalize(), ahead);
        let most = away.angle_between(Quat::IDENTITY).min(SWING);
        let (share, out) = gentlest::<5>(most, EFFORT, |share| {
            let turn = Quat::IDENTITY.rotate_towards(away, most * share);
            let out = balls.iter().flat_map(|&(at, room)| [&self.face, &self.trunk].map(|shell| shell.way_out(skeleton, tip + turn * (at - touching), room + ROOM, ahead)));
            out.flatten().fold(0.0, f32::max)
        });
        (Quat::IDENTITY.rotate_towards(away, most * share), out)
    }
}

impl Limb {
    fn all(&self) -> impl Iterator<Item = usize> + '_ {
        self.bones.iter().copied().chain(self.fingers.all())
    }

    fn reach(&self, skeleton: &mut Skeleton, trunk: Option<&Shell>, at: Vec3, scene: Quat, palm: Mat3, reach: &Reach) {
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
        let bent = |pole: Vec3| along * ahead + pole * (u * u - ahead * ahead).max(0.0).sqrt();
        let pole = trunk.map_or(pole, |trunk| {
            let aside = ((root - skeleton.point(trunk.bone)).normalize() + Vec3::NEG_Y * 0.3).reject_from_normalized(along).normalize();
            let aside = Quat::from_rotation_arc(pole, aside);
            let spread = |share: f32| Quat::IDENTITY.slerp(aside, share) * pole;
            let (share, _) = gentlest::<9>(aside.angle_between(Quat::IDENTITY), LAZY, |share| {
                let elbow = bent(spread(share));
                [0.25, 0.5, 0.75].into_iter().map(|part| trunk.depth(skeleton, root + elbow.lerp(along * span, part), SLEEVE)).fold(0.0, f32::max)
            });
            spread(share)
        });
        let elbow = bent(pole);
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
    }

    fn settle(&self, skeleton: &mut Skeleton, calm: &[Quat], share: f32) {
        for (k, (bone, calm)) in self.all().zip(calm).enumerate() {
            let share = if k < self.bones.len() { share } else { smoothstep(share, 0.0, OPENED) };
            skeleton.bones[bone].turn = calm.slerp(skeleton.bones[bone].turn, share);
        }
        skeleton.refresh(self.bones[0]);
    }

    fn balls(&self, skeleton: &Skeleton) -> Vec<(Vec3, f32)> {
        let wrist = skeleton.point(self.bones[2]);
        let fingers = (0..5).flat_map(|finger| self.fingers.parts(skeleton, finger)).map(|(ends, room)| (ends[1], room));
        let palm = self.fingers.roots().map(|bone| skeleton.point(bone)).flat_map(|root| [(root, WIDTH), ((wrist + root) / 2.0, WIDTH)]);
        fingers.chain(palm).chain([(wrist, WIDTH)]).collect()
    }

    fn middle(&self, skeleton: &Skeleton) -> Vec3 {
        (skeleton.point(self.bones[2]) + skeleton.point(self.knuckle)) / 2.0
    }

    fn touching(&self, skeleton: &Skeleton, shares: &[f32; 6]) -> Vec3 {
        let tips = (0..5).map(|finger| self.fingers.tip(skeleton, finger)).chain([skeleton.point(self.knuckle)]);
        let sum = tips.zip(shares).map(|(tip, &share)| tip * share).sum::<Vec3>();
        sum / shares.iter().sum::<f32>().max(f32::MIN_POSITIVE)
    }
}
