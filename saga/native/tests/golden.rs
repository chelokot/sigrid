use glam::Vec3;
use serde::Deserialize;
use sigrid::{asset::Asset, sigrid::{Pose, Sigrid}};
use std::path::Path;

#[derive(Deserialize)]
struct Header {
    steps: usize,
    dt: f32,
    bones: usize,
    nodes: usize,
    points: usize,
    hem: usize,
    lift: f32,
}

#[test]
fn moves_like_the_original() {
    let assets = Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"));
    let header: Header = serde_json::from_slice(&std::fs::read(assets.join("mask/golden.json")).unwrap()).unwrap();
    let floats: Vec<f32> = std::fs::read(assets.join("mask/golden.bin")).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let asset = Asset::load(assets).unwrap();
    let mut sigrid = Sigrid::new(&asset).unwrap();
    sigrid.lift = header.lift;
    sigrid.settle(1.5, -3.0, 0.62);
    let mut rest = floats.as_slice();
    let mut take = |count: usize| { let (now, later) = rest.split_at(count); rest = later; now };
    let (mut face, mut worst) = ([0.0; 3], [0.0f32; 3]);
    let start = std::time::Instant::now();
    for n in 0..header.steps {
        let live = take(6);
        sigrid.skeleton.heading = live[0];
        sigrid.update(header.dt, &Pose { nod: face[1], sway: face[0], lean: face[2], aside: live[4], ahead: live[5], ..Pose::default() });
        face = [live[1], live[2], live[3]];
        let mut apart = [0.0f32; 3];
        for (i, (m, bone)) in take(header.bones * 16).chunks_exact(16).zip(&sigrid.skeleton.bones).enumerate() {
            let k = usize::from(!asset.moving.contains(&asset.bones[i].name));
            apart[k] = apart[k].max(bone.world.w_axis.truncate().distance(Vec3::from_slice(&m[12..15])));
        }
        apart[2] = take(header.nodes * 3).chunks_exact(3).zip(&sigrid.cape.points).map(|(a, b)| b.distance(Vec3::from_slice(a))).fold(0.0, f32::max);
        if n % 30 == 29 {
            let sheet = &sigrid.cape.sheet;
            for (list, slack) in [(&sheet.points, 0.001), (&sheet.normals, 0.05)] {
                let far = take(header.points * 3).chunks_exact(3).zip(list).map(|(a, b)| b.distance(Vec3::from_slice(a))).fold(0.0, f32::max);
                assert!(far < slack, "step {n}: {far}");
            }
            take(header.points * 2);
            let hem = take(header.hem * 3).chunks_exact(3).zip(&sheet.rim).map(|(a, b)| b.distance(Vec3::from_slice(a))).fold(0.0, f32::max);
            take(header.hem * 3);
            println!("{n:3} body {:.3} hair {:.3} cape {:.2} hem {:.2} mm", apart[0] * 1000.0, apart[1] * 1000.0, apart[2] * 1000.0, hem * 1000.0);
        }
        for (w, a) in worst.iter_mut().zip(apart) {
            *w = w.max(a);
        }
    }
    println!("{:.2} ms a step, worst {:?} mm", start.elapsed().as_secs_f64() * 1000.0 / header.steps as f64, worst.map(|w| w * 1000.0));
    assert!(worst[0] < 0.006 && worst[1] < 0.001 && worst[2] < 0.002, "{worst:?}");
}
