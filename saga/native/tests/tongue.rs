use glam::{IVec3, Vec3};
use sigrid::{asset::Asset, mimic::Sides, tongue::Tongue};
use std::{collections::HashMap, path::Path};

const FACES: usize = 160;
const GRAZE: f32 = 0.0005;
const NEAR: f32 = 0.006;
const AROUND: f32 = 0.001;
const SPOTS: [[f32; 3]; 4] = [[0.34, 0.33, 0.33], [0.7, 0.15, 0.15], [0.15, 0.7, 0.15], [0.15, 0.15, 0.7]];
const VISIBLE: f32 = 0.45;

fn half(bytes: &[u8]) -> f32 {
    let bits = u16::from_le_bytes([bytes[0], bytes[1]]);
    let (sign, power, rest) = (if bits >> 15 == 1 { -1.0 } else { 1.0 }, (bits >> 10 & 31) as i32, (bits & 1023) as f32 / 1024.0);
    sign * if power == 0 { rest * 2f32.powi(-14) } else { (1.0 + rest) * 2f32.powi(power - 15) }
}

struct Mouth {
    asset: Asset,
    points: Vec<Vec3>,
    walls: Vec<[usize; 3]>,
    seen: Vec<usize>,
    texels: usize,
}

impl Mouth {
    fn load() -> Self {
        let asset = Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap();
        let (points, masks, texels) = (asset.triples("skin.position").unwrap(), asset.floats("skin.scalp").unwrap(), asset.shape("skin.morph")[1]);
        let tongue: Vec<bool> = masks.chunks_exact(4).map(|m| m[0] < -0.5 && m[1] > 0.0).collect();
        let around = |v: usize| points[v].cmpgt(Vec3::new(-0.045, 1.49, 0.07)).all() && points[v].x < 0.045 && points[v].y < 1.57 && !(-1.5..-0.5).contains(&masks[v * 4]);
        let triangles: Vec<[usize; 3]> = asset.span("skin.index", 4).unwrap().chunks_exact(12).map(|t| [0, 4, 8].map(|k| u32::from_le_bytes(t[k..k + 4].try_into().unwrap()) as usize)).collect();
        let walls = triangles.into_iter().filter(|t| t.iter().all(|&v| around(v) && !tongue[v])).collect();
        let seen = (0..points.len()).filter(|&v| tongue[v] && masks[v * 4 + 1] > VISIBLE).collect();
        Self { asset, points, walls, seen, texels }
    }

    fn id(&self, name: &str) -> usize {
        self.asset.shapes.iter().position(|s| s == name).unwrap()
    }

    fn moved(&self, v: usize, sides: &[Sides]) -> Vec3 {
        let morph = self.asset.span("skin.morph", 2).unwrap();
        let left = ((self.points[v].x + 0.012) / 0.024).clamp(0.0, 1.0);
        let left = left * left * (3.0 - 2.0 * left);
        self.points[v] + sides.iter().enumerate().filter(|(_, side)| **side != [0.0; 2]).map(|(shape, side)| {
            let at = (shape * 2 * self.texels + v) * 8;
            Vec3::from_array([0, 2, 4].map(|k| half(&morph[at + k..]))) * (side[1] + (side[0] - side[1]) * left)
        }).sum::<Vec3>()
    }

    fn deepest(&self, sides: &[Sides]) -> (f32, Vec3) {
        let mut cells: HashMap<IVec3, Vec<(Vec3, Vec3)>> = HashMap::new();
        for corners in self.walls.iter().map(|t| t.map(|v| self.moved(v, sides))) {
            let way = (corners[1] - corners[0]).cross(corners[2] - corners[0]);
            for spot in SPOTS.map(|[a, b, c]| corners[0] * a + corners[1] * b + corners[2] * c) {
                cells.entry((spot / NEAR).floor().as_ivec3()).or_default().push((spot, way));
            }
        }
        let mut worst = (0.0, Vec3::ZERO);
        for &v in &self.seen {
            let at = self.moved(v, sides);
            let cell = (at / NEAR).floor().as_ivec3();
            let close: Vec<&(Vec3, Vec3)> = (0..27).filter_map(|k| cells.get(&(cell + IVec3::new(k % 3, k / 3 % 3, k / 9) - 1))).flatten().collect();
            let Some((spot, _)) = close.iter().min_by(|a, b| a.0.distance_squared(at).total_cmp(&b.0.distance_squared(at))) else { continue };
            let way = close.iter().filter(|(other, _)| other.distance(*spot) < AROUND).map(|(_, way)| *way).sum::<Vec3>().normalize_or_zero();
            let (gap, depth) = (at.distance(*spot), (*spot - at).dot(way));
            if gap < NEAR && depth > 0.6 * gap && depth > worst.0 {
                worst = (depth, at);
            }
        }
        worst
    }
}

#[test]
fn stays_out_of_lips_and_teeth_on_any_face() {
    let mouth = Mouth::load();
    let mut licking = Tongue::new(|name| mouth.id(name));
    let mut luck = 7u32;
    let mut next = || { luck = luck.wrapping_mul(1664525).wrapping_add(1013904223); (luck >> 8) as f32 / (1 << 24) as f32 };
    for face in 0..FACES {
        let mut calm: Vec<Sides> = mouth.asset.shapes.iter().map(|_| if next() < 0.3 { [next(); 2] } else { [0.0; 2] }).collect();
        calm[mouth.id("blink")] = [0.0; 2];
        for pair in [["smileL", "smileR"], ["browDownL", "browDownR"]] {
            calm[mouth.id(pair[1])] = calm[mouth.id(pair[0])];
        }
        let (out, aside, rise) = (0.15 + 0.85 * next(), 2.0 * next() - 1.0, 2.0 * next() - 1.0);
        for at in [[out, aside, rise], [1.0, aside, rise.abs()], [1.0, aside.signum(), rise]] {
            let mut sides = calm.clone();
            licking.at = at;
            licking.pose(&mut sides);
            let (depth, spot) = mouth.deepest(&sides);
            assert!(depth < GRAZE, "face {face}: {:.2} mm deep at {:.0} with the tongue at {at:.2?}", depth * 1000.0, spot * 1000.0);
        }
    }
}

#[test]
fn follows_the_tip_of_the_person() {
    let mouth = Mouth::load();
    let tip = *mouth.seen.iter().max_by(|&&a, &&b| mouth.points[a].z.total_cmp(&mouth.points[b].z)).unwrap();
    for step in [1.0 / 60.0, 1.0 / 30.0, 1.0 / 16.0] {
        let mut licking = Tongue::new(|name| mouth.id(name));
        let mut show = |x: f32, y: f32| {
            (0..(0.25 / step) as usize).for_each(|_| licking.follow([0.99, x, y, 0.0, -0.2], step));
            let mut sides = vec![[0.0; 2]; mouth.asset.shapes.len()];
            licking.pose(&mut sides);
            mouth.moved(tip, &sides) * 1000.0
        };
        show(0.0, 0.8);
        let [down, left, right, up, short] = [(0.0, 0.8), (-0.55, 0.3), (0.55, 0.3), (0.0, -0.6), (0.0, 0.0)].map(|(x, y)| show(x, y));
        assert!(left.x < -14.0 && right.x > 14.0, "sideways at {step}: {left:.0} {right:.0}");
        assert!(up.y > down.y + 30.0, "up at {step}: {up:.0} against {down:.0}");
        assert!(short.y > down.y + 15.0 && short.z < up.z - 10.0, "in and out at {step}: {short:.0} against {down:.0}");
    }
}
