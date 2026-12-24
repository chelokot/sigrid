use glam::{DVec2, Vec2, Vec3};
use sigrid::{face::Marks, hands::{Hand, JOINTS}, keeper::Keeper, things::{Kind, Thing}};

const DT: f32 = 1.0 / 30.0;
const LOOK: usize = 6;
const LIPS: Vec2 = Vec2::new(640.0, 520.0);
const GRIP: Vec2 = Vec2::new(360.0, 610.0);
const TANKARD: usize = 0;
const HAUNCH: usize = 2;

struct Room {
    keeper: Keeper,
    frame: usize,
}

fn face() -> Marks {
    let at = (0..478).map(|k| match k { 0 => DVec2::new(480.0, 180.0), 1 => DVec2::new(800.0, 600.0), _ => LIPS.as_dvec2() }).collect();
    Marks { at, blur: vec![0.0; 478] }
}

fn hand(at: Vec2) -> Option<Hand> {
    Some(Hand { flat: [at; JOINTS], solid: [Vec3::ZERO; JOINTS], seen: [1.0; JOINTS], depth: 0.0, sure: 0.9 })
}

fn thing(kind: Kind, sure: f32, at: Vec2, size: f32) -> Thing {
    Thing { kind, sure, centre: at, size: Vec2::splat(size) }
}

impl Room {
    fn new() -> Self {
        Self { keeper: Keeper::default(), frame: 0 }
    }

    fn pass(&mut self, seconds: f32, seen: bool, right: Option<Hand>, things: &[Thing]) -> [f32; 2] {
        let marks = face();
        let hands = [None, right];
        for _ in 0..(seconds / DT) as usize {
            self.frame += 1;
            self.keeper.follow(self.frame.is_multiple_of(LOOK).then_some(things), &hands, seen.then_some(&marks), DT);
        }
        self.keeper.holds().map(|hold| hold.share)
    }
}

#[test]
fn a_mug_in_the_hand_becomes_a_tankard_and_leaves_with_the_hand() {
    let mut room = Room::new();
    let [left, right] = room.pass(1.0, true, hand(GRIP), &[thing(Kind::Cup, 0.8, GRIP + Vec2::new(100.0, 0.0), 200.0)]);
    assert!(right > 0.9 && left == 0.0, "{left} {right}");
    assert_eq!(room.keeper.holds()[1].piece, TANKARD);
    assert!(room.pass(1.2, true, None, &[])[1] < 0.05);
}

#[test]
fn the_face_may_hide_behind_the_mug_while_drinking() {
    let mut room = Room::new();
    room.pass(1.0, true, hand(GRIP), &[thing(Kind::Cup, 0.8, GRIP + Vec2::new(100.0, 0.0), 200.0)]);
    room.pass(2.0, false, hand(LIPS - Vec2::new(150.0, 0.0)), &[thing(Kind::Cup, 0.7, LIPS - Vec2::new(60.0, 40.0), 180.0)]);
    assert!(room.keeper.holds()[1].share > 0.9 && room.keeper.drinking() > 0.9);
}

#[test]
fn a_morsel_in_the_fingers_becomes_a_haunch_and_the_lips_take_a_bite() {
    let mut room = Room::new();
    assert!(room.pass(1.2, true, hand(GRIP), &[thing(Kind::Bread, 0.3, GRIP, 55.0)])[1] > 0.9);
    assert_eq!(room.keeper.holds()[1].piece, HAUNCH);
    room.pass(0.6, true, hand(LIPS), &[]);
    assert!(room.keeper.holds()[1].sip > 0.8);
}

#[test]
fn things_of_the_kitchen_stay_in_the_kitchen() {
    let mut room = Room::new();
    let jar = thing(Kind::Cup, 0.7, GRIP, 120.0);
    let pot = thing(Kind::Cup, 0.5, GRIP + Vec2::new(20.0, 30.0), 60.0);
    room.pass(4.0, true, None, &[jar.clone(), pot.clone()]);
    assert_eq!(room.pass(3.0, true, hand(GRIP), &[jar, pot])[1], 0.0);
    assert_eq!(room.pass(3.0, true, hand(GRIP), &[thing(Kind::Cup, 0.35, GRIP + Vec2::new(-10.0, 40.0), 110.0)])[1], 0.0);
}

#[test]
fn a_slice_mistaken_for_a_cup_is_still_food() {
    let mut room = Room::new();
    let slice = |kind, sure| thing(kind, sure, GRIP + Vec2::new(60.0, 0.0), 150.0);
    for looks in [[(Kind::Cup, 0.66), (Kind::Bread, 0.38)], [(Kind::Bread, 0.55), (Kind::Cup, 0.38)], [(Kind::Bread, 0.51), (Kind::Meat, 0.37)], [(Kind::Bread, 0.65), (Kind::Meat, 0.36)], [(Kind::Bread, 0.46), (Kind::Meat, 0.33)]] {
        room.pass(0.2, true, hand(GRIP), &looks.map(|(kind, sure)| slice(kind, sure)));
    }
    room.pass(1.0, true, hand(GRIP), &[slice(Kind::Bread, 0.5)]);
    let hold = room.keeper.holds()[1];
    assert!(hold.piece == HAUNCH && hold.share > 0.9, "{} {}", hold.piece, hold.share);
}
