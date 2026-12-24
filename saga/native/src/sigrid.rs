use crate::{arms::{Arms, LACED, Reach}, asset::Asset, cape::Cape, contact::{Arm, FAR, Hull, Veil, region}, flesh::Flesh, helm::HELMS, loot::{Loot, Piece}, motion::Stance, physics::{Chain, Strand, Wind}, skeleton::Skeleton};
use anyhow::Result;
use glam::{Mat3, Mat4, Quat, Vec3};

const SOLE: f32 = 0.012;
const SINK: f32 = 0.070;
const TIP: f32 = 9.0;
const TRUNK: f32 = 0.22;

const NEARBY: f32 = 0.45;
const SPLITS: [[f32; 2]; 3] = [[-0.5, 0.5], [-1.0, 0.0], [0.0, 1.0]];
const SLACK: f32 = 0.001;

fn margin(near: u16) -> f32 {
    match near {
        region::HEAD => 0.003,
        near if near & (region::TRUNK | region::LEGS) != 0 => 0.012,
        _ => 0.006,
    }
}

#[derive(Clone, Copy, Default)]
pub struct Pose {
    pub rise: f32,
    pub nod: f32,
    pub sway: f32,
    pub lean: f32,
    pub aside: f32,
    pub ahead: f32,
    pub scene: f32,
    pub reaches: [Reach; 2],
}

pub struct Sigrid {
    pub skeleton: Skeleton,
    pub cape: Cape,
    pub wind: Wind,
    pub lift: f32,
    pub clear: bool,
    pub stance: Stance,
    flesh: Flesh,
    hull: Hull,
    helms: [Piece; HELMS.len()],
    crowned: Option<usize>,
    limbs: Vec<usize>,
    reach: Arms,
    eyes: Vec3,
    arms: [Arm; 2],
    chains: [Chain; 3],
    veil: Veil,
    spine: [usize; 3],
    hips: usize,
}

impl Sigrid {
    pub fn new(asset: &Asset) -> Result<Self> {
        let skeleton = Skeleton::new(asset);
        let hull = Hull::new(asset, &skeleton)?;
        let loot = Loot::load(&asset.folder.join("mask"))?;
        let lock = Strand { pull: [20.0, 11.0], air: 0.8, margin: 0.012, reach: 0.11, lay: 0.0 };
        Ok(Self {
            stance: Stance::new(asset, &skeleton)?,
            cape: Cape::new(asset, &skeleton)?,
            wind: Wind { base: Vec3::new(0.7, 0.0, -0.35), gust: 0.4, time: 0.0 },
            lift: 0.0,
            clear: true,
            reach: Arms::new(&hull, &skeleton, loot.grasp()),
            eyes: (Vec3::from_slice(&asset.eyes[0]) + Vec3::from_slice(&asset.eyes[1])) / 2.0,
            limbs: hull.probes(region::ARM[0] | region::ARM[1] | region::HAND[0] | region::HAND[1]),
            arms: [Arm::new(&hull, &skeleton, 1, &[region::CORE, region::HELM]), Arm::new(&hull, &skeleton, 0, &[region::CORE, region::HELM, region::ARM[1]])],
            chains: [
                Chain::new(&skeleton, &hull, "braid", 10, &Strand { pull: [22.0, 8.0], air: 0.55, margin: 0.025, reach: 0.26, lay: 1.0 }),
                Chain::new(&skeleton, &hull, "lockl", 5, &lock),
                Chain::new(&skeleton, &hull, "lockr", 5, &lock),
            ],
            veil: Veil::new(&hull, 4),
            spine: ["spine_03", "neck_01", "head"].map(|n| skeleton.id(n)),
            hips: skeleton.id("pelvis"),
            flesh: Flesh::new(asset)?,
            hull,
            helms: HELMS.map(|name| loot.pieces()[name].clone()),
            crowned: None,
            skeleton,
        })
    }

    pub fn settle(&mut self, x: f32, z: f32, heading: f32) {
        self.skeleton.place = Vec3::new(x, 0.0, z);
        self.skeleton.heading = heading;
        self.cape.fresh = true;
        for chain in &mut self.chains {
            chain.fresh = true;
        }
        for arm in &mut self.arms {
            arm.reset();
        }
    }

    fn bend(&mut self, pose: &Pose) {
        let skeleton = &mut self.skeleton;
        let (side, ahead) = (Quat::from_rotation_y(skeleton.heading) * Vec3::X, Quat::from_rotation_y(skeleton.heading) * Vec3::Z);
        let [chest, neck, head] = self.spine;
        let turn = |skeleton: &mut Skeleton, bone, axis, degrees: f32| skeleton.spin(bone, Quat::from_axis_angle(axis, degrees.to_radians()));
        for (bone, way) in [(chest, 1.0), (neck, -1.0)] {
            turn(skeleton, bone, ahead, pose.aside * TIP * way);
            turn(skeleton, bone, side, pose.ahead * TIP * way);
        }
        for (bone, share) in [(chest, TRUNK), (neck, 0.4 * (1.0 - TRUNK)), (head, 0.6 * (1.0 - TRUNK))] {
            turn(skeleton, bone, Vec3::Y, pose.sway * share);
            turn(skeleton, bone, side, pose.nod * share);
            turn(skeleton, bone, ahead, pose.lean * share);
        }
        skeleton.refresh(0);
    }

    fn untangle(&mut self, dt: f32, laced: bool) -> bool {
        self.hull.update(&self.skeleton);
        let mut clear = true;
        for arm in &mut self.arms {
            clear &= arm.free(&mut self.hull, &mut self.skeleton, dt, margin);
            self.hull.sort();
        }
        if !clear {
            clear = self.hold();
        }
        clear &= self.meet(laced);
        self.arms.iter_mut().for_each(|arm| arm.keep(&self.skeleton));
        self.hull.follow(&self.skeleton, &self.limbs);
        clear
    }

    fn meet(&mut self, laced: bool) -> bool {
        let [right, left] = self.arms.each_ref().map(|arm| self.skeleton.point(arm.bones[2]));
        let (off, way) = ((left - right).length(), (left - right).normalize());
        let overlap = if laced || off > NEARBY { 0.0 } else { self.flesh.overlap(&self.skeleton, way) };
        let strays = self.arms.each_ref().map(|arm| arm.stray(&self.skeleton));
        let most = if strays[0].length() > strays[1].length() { strays[0] } else { strays[1] };
        let ways: Vec<[Vec3; 2]> = match laced {
            true => vec![strays.map(|stray| most - stray)],
            false if overlap == 0.0 => return true,
            false => SPLITS.map(|split| split.map(|share| way * overlap * share)).to_vec(),
        };
        let turns = |skeleton: &Skeleton| skeleton.bones.iter().map(|bone| bone.turn).collect::<Vec<_>>();
        let before = turns(&self.skeleton);
        for by in ways {
            self.arms.iter().zip(by).for_each(|(arm, by)| arm.nudge(&mut self.skeleton, by));
            self.hull.follow(&self.skeleton, &self.limbs);
            let apart = if laced { self.flesh.apart(&self.skeleton) } else { self.flesh.overlap(&self.skeleton, way) < SLACK };
            if apart && self.arms.iter().all(|arm| arm.clear(&mut self.hull, margin)) {
                return true;
            }
            self.skeleton.bones.iter_mut().zip(&before).for_each(|(bone, &turn)| bone.turn = turn);
            self.skeleton.refresh(0);
        }
        self.hold()
    }

    fn hold(&mut self) -> bool {
        let mut clear = true;
        for arm in &mut self.arms {
            clear &= arm.hold(&mut self.hull, &mut self.skeleton, margin);
            self.hull.sort();
        }
        clear
    }

    pub fn update(&mut self, dt: f32, pose: &Pose) {
        self.wind.time += dt;
        self.stance.update(&mut self.skeleton, dt);
        self.skeleton.place.y = self.lift + SOLE - SINK + pose.rise;
        self.skeleton.refresh(0);
        self.bend(pose);
        for (arm, reach) in self.arms.iter_mut().zip(pose.reaches.iter().rev()) {
            arm.relax(&self.skeleton);
            arm.touch = reach.touch;
        }
        let eyes = self.head().transform_point3(self.eyes);
        self.reach.reach(&mut self.skeleton, eyes, Quat::from_rotation_y(pose.scene), &pose.reaches);
        self.clear = self.untangle(dt, pose.reaches[0].lace > LACED);
        for chain in &mut self.chains {
            chain.update(dt, &self.hull, &mut self.skeleton, &self.wind);
        }
        let behind = |bone: usize| {
            let bone = &self.skeleton.bones[bone];
            (bone.world * bone.inverse).transform_vector3(-Vec3::Z).normalize()
        };
        let chest = behind(self.spine[0]);
        let back = ((chest + behind(self.hips)) * Vec3::new(1.0, 0.0, 1.0)).normalize();
        if self.cape.fresh {
            self.veil.forget();
        }
        self.veil.sort(&self.hull, back.x.atan2(back.z), self.skeleton.place, dt);
        self.cape.update(dt, self.lift, &self.veil, chest.y.max(0.0), &self.skeleton, &self.wind);
    }

    pub fn closest(&self) -> [f32; 3] {
        let hull = &self.hull;
        let [head, trunk] = hull.probes(region::HAND[0] | region::HAND[1]).into_iter().map(|i| hull.touch(hull.points[i], region::CORE | region::HELM)).fold([FAR; 2], |[head, trunk], touch| match hull.region.get(touch.near) {
            Some(&(region::HEAD | region::HELM)) => [head.min(touch.gap), trunk],
            _ => [head, trunk.min(touch.gap)],
        });
        [head, trunk, self.flesh.between(&self.skeleton)]
    }

    pub fn held(&self, side: usize, piece: usize) -> Mat4 {
        self.reach.held(&self.skeleton, side, piece)
    }

    pub fn gripping(&self, side: usize, held: Mat3) -> Mat3 {
        self.reach.gripping(side, held)
    }

    pub fn fingers(&self, reaches: &[Reach; 2]) -> [f32; 2] {
        self.reach.tightest(&self.skeleton, reaches)
    }

    pub fn crown(&mut self, helm: Option<usize>) {
        if self.crowned != helm {
            let (points, aims) = helm.map_or((&[][..], &[][..]), |helm| (&self.helms[helm].feel[..], &self.helms[helm].aim[..]));
            self.hull.crown(self.spine[2], points, aims);
            self.crowned = helm;
        }
    }

    pub fn head(&self) -> Mat4 {
        let head = &self.skeleton.bones[self.spine[2]];
        head.world * head.inverse
    }

    pub fn matrices(&self) -> impl Iterator<Item = Mat4> + '_ {
        self.skeleton.bones.iter().map(|b| b.world * b.inverse)
    }
}
