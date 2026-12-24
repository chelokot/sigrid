use glam::{DVec2, Mat3, Vec2, Vec3};
use sigrid::{arms::Reach, asset::Asset, face::Marks, helm::{HELMS, Wardrobe}, sigrid::{Pose, Sigrid}, things::{Kind, Thing}};
use std::path::Path;

const DT: f32 = 1.0 / 30.0;
const LOOK: usize = 6;
const EARS: Vec2 = Vec2::new(640.0, 340.0);
const TABLE: Vec2 = Vec2::new(700.0, 690.0);

fn face() -> Marks {
    let at = (0..478).map(|k| if k == 0 { DVec2::new(480.0, 180.0) } else { DVec2::new(800.0, 600.0) }).collect();
    Marks { at, blur: vec![0.0; 478] }
}

fn pass(wardrobe: &mut Wardrobe, seconds: f32, headphones: Option<Vec2>) -> Option<usize> {
    let (marks, things) = (face(), headphones.map(|centre| Thing { kind: Kind::Headphones, sure: 0.8, centre, size: Vec2::splat(300.0) }));
    (0..(seconds / DT) as usize).fold(None, |_, frame| {
        wardrobe.follow(frame.is_multiple_of(LOOK).then_some(things.as_slice()), Some(&marks), DT);
        wardrobe.update(DT)
    })
}

#[test]
fn the_helmet_comes_and_goes_with_the_headphones() {
    let mut wardrobe = Wardrobe::new(Some(0));
    assert_eq!(pass(&mut wardrobe, 2.0, Some(TABLE)), None);
    assert_eq!(pass(&mut wardrobe, 2.0, Some(EARS)), Some(0));
    assert_eq!(pass(&mut wardrobe, 2.0, None), Some(0), "a glance away is not taking them off");
    assert_eq!(pass(&mut wardrobe, 3.0, None), None);
}

#[test]
fn a_key_changes_the_helmet_and_takes_it_off() {
    let mut wardrobe = Wardrobe::new(Some(0));
    wardrobe.pick(Some(2));
    assert_eq!(pass(&mut wardrobe, 1.0, None), Some(2));
    wardrobe.pick(Some(3));
    assert_eq!(pass(&mut wardrobe, 1.5, Some(EARS)), Some(3));
    wardrobe.pick(None);
    assert_eq!(pass(&mut wardrobe, 1.5, Some(EARS)), None);
}

#[test]
fn hands_stay_outside_of_every_helmet() {
    let asset = Asset::load(Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../assets"))).unwrap();
    for (helm, name) in HELMS.iter().enumerate() {
        let mut sigrid = Sigrid::new(&asset).unwrap();
        sigrid.stance.soothe();
        sigrid.crown(Some(helm));
        let mut worst = f32::MAX;
        for step in 0..90 {
            let near = 0.30 - 0.20 * (step as f32 / 60.0).min(1.0);
            let palms = [Mat3::from_cols(Vec3::Z, Vec3::Y, Vec3::NEG_X), Mat3::from_cols(Vec3::NEG_Z, Vec3::Y, Vec3::X)];
            let reaches = [0, 1].map(|side| {
                let mut reach = Reach::laced(Vec3::new([near, -near][side], 0.02, -0.03), palms[side], 0.0);
                reach.lace = 0.0;
                reach
            });
            sigrid.update(DT, &Pose { reaches, ..Pose::default() });
            worst = worst.min(sigrid.closest()[0]);
        }
        println!("{name}: {:.1} mm", worst * 1000.0);
        assert!(worst > -0.001, "{name}: {:.1} mm", worst * 1000.0);
    }
}
