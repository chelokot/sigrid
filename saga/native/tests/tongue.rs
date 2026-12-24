use glam::{IVec3, Vec3};
use sigrid::{asset::Asset, mimic::Sides, tongue::Tongue};
use std::{collections::HashMap, path::Path};

const FACES: usize = 160;
const GRAZE: f32 = 0.0005;
const NEAR: f32 = 0.006;
const SPOTS: [[f32; 3]; 4] = [[0.34, 0.33, 0.33], [0.7, 0.15, 0.15], [0.15, 0.7, 0.15], [0.15, 0.15, 0.7]];
const VISIBLE: f32 = 0.45;

fn half(bytes: &[u8]) -> f32 {
    let bits = u16::from_le_bytes([bytes[0], bytes[1]]);
    let (sign, power, rest) = (if bits >> 15 == 1 { -1.0 } else { 1.0 }, (bits >> 10 & 31) as i32, (bits & 1023) as f32 / 1024.0);
    sign * if power == 0 { rest * 2f32.powi(-14) } else { (1.0 + rest) * 2f32.powi(power - 15) }
}

#[test]
fn stays_out_of_lips_and_teeth_on_any_face() {
    let asset = Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap();
    let (points, masks, texels) = (asset.triples("skin.position").unwrap(), asset.floats("skin.scalp").unwrap(), asset.shape("skin.morph")[1]);
    let tongue: Vec<bool> = masks.chunks_exact(4).map(|m| m[0] < -0.5 && m[1] > 0.0).collect();
    let around = |v: usize| points[v].cmpgt(Vec3::new(-0.045, 1.49, 0.07)).all() && points[v].x < 0.045 && points[v].y < 1.57 && !(-1.5..-0.5).contains(&masks[v * 4]);
    let triangles: Vec<[usize; 3]> = asset.span("skin.index", 4).unwrap().chunks_exact(12).map(|t| [0, 4, 8].map(|k| u32::from_le_bytes(t[k..k + 4].try_into().unwrap()) as usize)).collect();
    let walls: Vec<[usize; 3]> = triangles.into_iter().filter(|t| t.iter().all(|&v| around(v) && !tongue[v])).collect();
    let seen: Vec<usize> = (0..points.len()).filter(|&v| tongue[v] && masks[v * 4 + 1] > VISIBLE).collect();
    let morph = asset.span("skin.morph", 2).unwrap();
    let moved = |v: usize, sides: &[Sides]| {
        let left = ((points[v].x + 0.012) / 0.024).clamp(0.0, 1.0);
        let left = left * left * (3.0 - 2.0 * left);
        points[v] + sides.iter().enumerate().filter(|(_, side)| **side != [0.0; 2]).map(|(shape, side)| {
            let at = (shape * 2 * texels + v) * 8;
            Vec3::from_array([0, 2, 4].map(|k| half(&morph[at + k..]))) * (side[1] + (side[0] - side[1]) * left)
        }).sum::<Vec3>()
    };
    let id = |name: &str| asset.shapes.iter().position(|s| s == name).unwrap();
    let blink = id("blink");
    let mut licking = Tongue::new(id);
    let mut luck = 7u32;
    let mut next = || { luck = luck.wrapping_mul(1664525).wrapping_add(1013904223); (luck >> 8) as f32 / (1 << 24) as f32 };
    for face in 0..FACES {
        let mut sides: Vec<Sides> = asset.shapes.iter().map(|_| if next() < 0.3 { [next(); 2] } else { [0.0; 2] }).collect();
        sides[blink] = [0.0; 2];
        for pair in [["smileL", "smileR"], ["browDownL", "browDownR"]] {
            sides[id(pair[1])] = sides[id(pair[0])];
        }
        licking.at = [0.15 + 0.85 * next(), 2.0 * next() - 1.0];
        licking.pose(&mut sides);
        let wall = walls.iter().map(|t| t.map(|v| moved(v, &sides))).filter_map(|corners| (corners[1] - corners[0]).cross(corners[2] - corners[0]).try_normalize().map(|way| SPOTS.map(|[a, b, c]| (corners[0] * a + corners[1] * b + corners[2] * c, way)))).flatten();
        let mut cells: HashMap<IVec3, Vec<(Vec3, Vec3)>> = HashMap::new();
        wall.for_each(|(spot, way)| cells.entry((spot / NEAR).floor().as_ivec3()).or_default().push((spot, way)));
        let mut worst = (0.0, Vec3::ZERO);
        for &v in &seen {
            let at = moved(v, &sides);
            let cell = (at / NEAR).floor().as_ivec3();
            let close = (0..27).filter_map(|k| cells.get(&(cell + IVec3::new(k % 3, k / 3 % 3, k / 9) - 1))).flatten();
            let Some((spot, way)) = close.min_by(|a, b| a.0.distance_squared(at).total_cmp(&b.0.distance_squared(at))) else { continue };
            let (gap, depth) = (at.distance(*spot), (*spot - at).dot(*way));
            if gap < NEAR && depth > 0.6 * gap && depth > worst.0 {
                worst = (depth, at);
            }
        }
assert!(worst.0 < GRAZE, "face {face}: {:.2} mm deep at {:.0} with the tongue at {:.2?}", worst.0 * 1000.0, worst.1 * 1000.0, licking.at);
    }
}
