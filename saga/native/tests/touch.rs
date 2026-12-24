use glam::{Quat, Vec2, Vec3};
use sigrid::{arms::{Gestures, Hold}, asset::Asset, contact::{Hull, region}, hands::Hand, sigrid::{Pose, Sigrid}, skeleton::Skeleton};
use std::path::Path;

const STEP: f32 = 1.0 / 30.0;
const LENS: (f32, Vec2) = (900.0, Vec2::new(640.0, 360.0));
const EYES: Vec3 = Vec3::new(0.0, -0.05, 0.6);
const CLOSE: f32 = 0.018;
const GRAZE: f32 = 0.003;
const ASTRAY: f32 = 0.08;
const DEEP: usize = 10;
const SPOTS: [(&str, Vec2); 5] = [("nose", Vec2::new(0.0, 0.040)), ("mouth", Vec2::new(-0.015, 0.075)), ("cheek", Vec2::new(-0.045, 0.055)), ("chin", Vec2::new(-0.005, 0.110)), ("brow", Vec2::new(-0.030, -0.020))];

fn asset() -> Asset {
    Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap()
}

fn pointing(at: Vec2) -> Hand {
    let finger = |root: Vec3, lengths: [f32; 3], bends: [f32; 3]| {
        let mut bent = 0.0;
        let mut joints = [root; 4];
        for k in 0..3 {
            bent += bends[k];
            joints[k + 1] = joints[k] + Vec3::new(0.0, -bent.cos(), bent.sin()) * lengths[k];
        }
        joints
    };
    let mut solid = vec![Vec3::ZERO, Vec3::new(0.025, -0.03, 0.01), Vec3::new(0.035, -0.055, 0.02), Vec3::new(0.025, -0.075, 0.03), Vec3::new(0.010, -0.080, 0.035)];
    solid.extend(finger(Vec3::new(0.022, -0.090, 0.0), [0.040, 0.024, 0.022], [0.05; 3]));
    for across in [0.0, -0.020, -0.038] {
        solid.extend(finger(Vec3::new(across, -0.088, 0.0), [0.040, 0.026, 0.022], [1.35, 1.6, 0.9]));
    }
    let slant = Quat::from_rotation_z(0.7);
    let solid: [Vec3; 21] = std::array::from_fn(|k| slant * solid[k]);
    let depth = EYES.z - 0.02 - solid[8].z;
    let corner = (EYES.truncate() + at) / EYES.z * LENS.0 + LENS.1;
    Hand { flat: solid.map(|p| corner + (p - solid[8]).truncate() / depth * LENS.0), solid, seen: [1.0; 21], depth, sure: 1.0 }
}

#[test]
fn head_is_solid_and_air_is_free() {
    let asset = asset();
    let skeleton = Skeleton::new(&asset);
    let hull = Hull::new(&asset, &skeleton).unwrap();
    let centre = Vec3::new(0.0, 1.62, -0.02);
    let ways = (0..400).map(|k| ((1.0 - 2.0 * (k as f32 + 0.5) / 400.0).acos(), k as f32 * 2.399963)).map(|(tilt, turn)| Vec3::new(tilt.sin() * turn.cos(), tilt.cos(), tilt.sin() * turn.sin()));
    for way in ways.filter(|way| way.z > 0.0 && way.y > -0.85) {
        let gaps: Vec<f32> = (0..45).map(|step| hull.distance(centre + way * step as f32 * 0.004, region::CORE).gap).collect();
        let skin = gaps.iter().rposition(|&gap| gap < -GRAZE).unwrap();
        assert!(gaps[skin.saturating_sub(DEEP)..skin].iter().all(|&gap| gap < 0.0), "along {way:.2}: {gaps:.3?}");
    }
}

#[test]
fn finger_lands_where_it_points() {
    let asset = asset();
    for (name, spot) in SPOTS {
        let mut sigrid = Sigrid::new(&asset).unwrap();
        let mut gestures = Gestures::default();
        let hand = pointing(spot);
        let mut least = f32::MAX;
        for _ in 0..90 {
            gestures.follow(&[None, Some(hand.clone())], Some(EYES), None, LENS, STEP);
            sigrid.update(STEP, &Pose { reaches: gestures.update([Hold::default(); 2], STEP), ..Pose::default() });
            least = least.min(sigrid.closest()[0]);
        }
        let bone = &sigrid.skeleton.bones[sigrid.skeleton.id("index_03_r")].world;
        let eyes = sigrid.head().transform_point3((Vec3::from_slice(&asset.eyes[0]) + Vec3::from_slice(&asset.eyes[1])) / 2.0);
        let tip = (bone.w_axis + bone.y_axis.normalize() * 0.018).truncate() - eyes;
        let off = tip.truncate().distance(spot * Vec2::new(1.0, -1.0));
        assert!(least > -0.001, "{name}: the hand is {least:.4} inside");
        assert!(off < CLOSE, "{name}: {off:.3} away, at {tip:.3}");
    }
}

#[test]
fn finger_glides_to_the_nose() {
    let asset = asset();
    let mut sigrid = Sigrid::new(&asset).unwrap();
    let mut gestures = Gestures::default();
    for step in 0..180 {
        let spot = Vec2::new(-0.40 * (1.0 - step as f32 / 150.0).max(0.0), 0.040);
        gestures.follow(&[None, Some(pointing(spot))], Some(EYES), None, LENS, STEP);
        sigrid.update(STEP, &Pose { reaches: gestures.update([Hold::default(); 2], STEP), ..Pose::default() });
        let bone = &sigrid.skeleton.bones[sigrid.skeleton.id("index_03_r")].world;
        let eyes = sigrid.head().transform_point3((Vec3::from_slice(&asset.eyes[0]) + Vec3::from_slice(&asset.eyes[1])) / 2.0);
        let off = ((bone.w_axis + bone.y_axis.normalize() * 0.018).truncate() - eyes).truncate().distance(spot * Vec2::new(1.0, -1.0));
        assert!(step < 30 || off < ASTRAY, "step {step}: {off:.3} away from {spot:.3}");
        assert!(sigrid.closest()[0] > -0.001, "step {step}: inside");
    }
}
