use glam::{Mat3, Vec3};
use sigrid::{arms::Reach, asset::Asset, sigrid::{Pose, Sigrid}};
use std::path::Path;

const STEP: f32 = 1.0 / 30.0;

#[test]
fn laced_fingers_pass_between_each_other() {
    let asset = Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap();
    let mut sigrid = Sigrid::new(&asset).unwrap();
    sigrid.stance.soothe();
    let mut worst = f32::MAX;
    for apart in (6..40).rev().map(|step| step as f32 * 0.005) {
        let palms = [Mat3::from_cols(Vec3::Y, Vec3::NEG_X, Vec3::Z), Mat3::from_cols(Vec3::Y, Vec3::X, Vec3::NEG_Z)];
        let reaches = [0, 1].map(|side| Reach::laced(Vec3::new([0.09, -0.09][side], -0.26, 0.24), palms[side], apart));
        for _ in 0..4 {
            sigrid.update(STEP, &Pose { reaches, ..Pose::default() });
        }
        let least = sigrid.closest()[2];
        println!("{:.0} mm apart: {:.1} mm between the hands", apart * 1000.0, least * 1000.0);
        worst = worst.min(least);
    }
    assert!(worst > 0.0, "{:.1} mm", worst * 1000.0);
}

#[test]
fn fingertips_meet_and_stop() {
    let asset = Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap();
    let mut worst = f32::MAX;
    for (across, tilt) in [(0.0, 0.0), (0.012, 0.3), (-0.02, 0.5), (0.03, 0.8)] {
        let mut sigrid = Sigrid::new(&asset).unwrap();
        sigrid.stance.soothe();
        for step in 0..12 {
            let apart = 0.24 - 0.02 * step as f32;
            let reaches = [0, 1].map(|side| {
                let way = [1.0, -1.0][side];
                let along = Vec3::new(-way * f32::cos(tilt), f32::sin(tilt), 0.0);
                let palm = Mat3::from_cols(along.cross(Vec3::Z) * way, along, Vec3::Z * way);
                let mut reach = Reach::laced(Vec3::new(way * apart / 2.0, -0.26 + way * across, 0.24), palm, 0.0);
                reach.lace = 0.0;
                reach
            });
            for _ in 0..3 {
                sigrid.update(STEP, &Pose { reaches, ..Pose::default() });
            }
            let gap = sigrid.closest()[2];
            println!("{:.0} mm apart, tilted {tilt}: {:.1} mm between the hands", apart * 1000.0, gap * 1000.0);
            worst = worst.min(gap);
        }
    }
    assert!(worst > 0.0, "{:.1} mm", worst * 1000.0);
}
