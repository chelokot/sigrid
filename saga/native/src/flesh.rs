use crate::{asset::Asset, skeleton::Skeleton};
use anyhow::Result;
use glam::{IVec3, Mat4, Vec2, Vec3};
use std::collections::HashSet;

const CELL: f32 = 0.012;
const SIDE: i32 = 40;
const GRAIN: f32 = 0.003;
const WIDE: i32 = 160;
const SPARSE: f32 = 0.0028;
const CLEAR: f32 = 0.002;
const NONE: u32 = u32::MAX;
const HAND: [&str; 6] = ["hand", "thumb", "index", "middle", "ring", "pinky"];

#[derive(Clone)]
struct Point {
    rest: Vec3,
    aim: Vec3,
    shares: Vec<(usize, f32)>,
}

impl Point {
    fn at(&self, matrices: &[Mat4]) -> Vec3 {
        self.shares.iter().map(|&(j, w)| w * matrices[j].transform_point3(self.rest)).sum()
    }

    fn way(&self, matrices: &[Mat4]) -> Vec3 {
        self.shares.iter().map(|&(j, w)| w * matrices[j].transform_vector3(self.aim)).sum::<Vec3>().normalize()
    }
}

type Hands = [Vec<Point>; 2];

pub struct Flesh {
    whole: Hands,
    sparse: Hands,
}

impl Flesh {
    pub fn new(asset: &Asset) -> Result<Self> {
        let (rest, aim) = (asset.triples("skin.position")?, asset.triples("skin.normal")?);
        let (joint, weight) = (asset.bytes("skin.skinIndex")?, asset.floats("skin.skinWeight")?);
        let mut whole = [vec![], vec![]];
        for (i, (&rest, &aim)) in rest.iter().zip(&aim).enumerate() {
            let shares: Vec<(usize, f32)> = (4 * i..4 * i + 4).map(|k| (joint[k] as usize, weight[k])).filter(|&(_, w)| w > 0.0).collect();
            let name = &asset.bones[shares.iter().max_by(|a, b| a.1.total_cmp(&b.1)).unwrap().0].name;
            if HAND.iter().any(|part| name.starts_with(part)) {
                whole[usize::from(name.ends_with("_r"))].push(Point { rest, aim, shares });
            }
        }
        let sparse = whole.each_ref().map(|hand| {
            let mut taken = HashSet::new();
            hand.iter().filter(|point| taken.insert((point.rest / SPARSE).floor().as_ivec3())).cloned().collect()
        });
        Ok(Self { whole, sparse })
    }

    pub fn between(&self, skeleton: &Skeleton) -> f32 {
        closest(&self.whole, skeleton)
    }

    pub fn apart(&self, skeleton: &Skeleton) -> bool {
        closest(&self.sparse, skeleton) > 0.0
    }

    pub fn overlap(&self, skeleton: &Skeleton, way: Vec3) -> f32 {
        let matrices = matrices(skeleton);
        let [left, right] = self.sparse.each_ref().map(|hand| hand.iter().map(|point| point.at(&matrices)).collect::<Vec<_>>());
        let (across, up) = way.any_orthonormal_pair();
        let flat = |at: Vec3| Vec2::new(at.dot(across), at.dot(up)) / GRAIN;
        let corner = right.iter().map(|&at| flat(at)).fold(Vec2::MAX, Vec2::min) - 2.0;
        let cell = |at: Vec3| {
            let spot = (flat(at) - corner).as_ivec2();
            (spot.min_element() > 0 && spot.max_element() < WIDE - 1).then_some(spot.y * WIDE + spot.x)
        };
        let mut faces = vec![f32::MIN; (WIDE * WIDE) as usize];
        for at in right {
            if let Some(k) = cell(at) {
                faces[k as usize] = faces[k as usize].max(at.dot(way));
            }
        }
        let depth = |at: Vec3| cell(at).map(|k| [-WIDE, 0, WIDE].iter().flat_map(|row| [-1, 0, 1].map(|step| faces[(k + row + step) as usize])).fold(f32::MIN, f32::max) - at.dot(way) + CLEAR);
        left.into_iter().filter_map(depth).fold(0.0, f32::max)
    }
}

fn matrices(skeleton: &Skeleton) -> Vec<Mat4> {
    skeleton.bones.iter().map(|bone| bone.world * bone.inverse).collect()
}

fn closest(hands: &Hands, skeleton: &Skeleton) -> f32 {
    let matrices = matrices(skeleton);
    let [left, right] = hands.each_ref().map(|hand| hand.iter().map(|point| (point.at(&matrices), point.way(&matrices))).collect::<Vec<_>>());
    deepest(&left, &right).min(deepest(&right, &left))
}

fn deepest(probes: &[(Vec3, Vec3)], skin: &[(Vec3, Vec3)]) -> f32 {
    let corner = skin.iter().fold(Vec3::MAX, |low, (at, _)| low.min(*at)) - 2.0 * CELL;
    let cell = |at: Vec3| {
        let spot = ((at - corner) / CELL).floor().as_ivec3();
        (spot.min_element() > 0 && spot.max_element() < SIDE - 1).then_some(spot)
    };
    let index = |spot: IVec3| ((spot.z * SIDE + spot.y) * SIDE + spot.x) as usize;
    let (mut heads, mut next) = (vec![NONE; SIDE.pow(3) as usize], vec![NONE; skin.len()]);
    for (i, &(at, _)) in skin.iter().enumerate() {
        if let Some(spot) = cell(at) {
            next[i] = std::mem::replace(&mut heads[index(spot)], i as u32);
        }
    }
    let gap = |&(at, _): &(Vec3, Vec3)| {
        let middle = cell(at)?;
        let (mut best, mut near) = (CELL * CELL, None);
        for k in 0..27 {
            let mut i = heads[index(middle + IVec3::new(k / 9, k / 3 % 3, k % 3) - 1)];
            while i != NONE {
                let away = at.distance_squared(skin[i as usize].0);
                if away < best {
                    (best, near) = (away, Some(skin[i as usize]));
                }
                i = next[i as usize];
            }
        }
        near.map(|(spot, way)| best.sqrt().copysign((at - spot).dot(way)))
    };
    probes.iter().filter_map(gap).fold(CELL, f32::min)
}
