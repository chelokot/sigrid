use crate::{arms::Gestures, asset::Asset, contact::smoothstep, face::{Anatomy, CENTRE, FOCAL, Marks, Person, Reader}, helm::Wardrobe, keeper::Keeper, lids::Lids, loot::Held, mimic::Mimic, net::{Engine, Image}, puppet::{Mime, Puppet}, sigrid::Sigrid, stage::Framing, tongue, watch::Sight};
use anyhow::Result;
use glam::{Quat, Vec3};
use std::{sync::Arc, thread::JoinHandle};

const SPOT: [f32; 3] = [1.5, -3.0, 0.62];
const GROUND: f32 = 0.0071;
const STEP: f32 = 1.0 / 60.0;
const LEAP: f32 = 0.067;
const QUIET: f32 = 3.0;
const LESSON: f32 = 10.0;
const PAUSE: f32 = 0.2;
const NEAR: Framing = Framing { zoom: 1.45, drop: -0.30 };

enum Lesson {
    Watching { age: f32, last: f32, calm: Vec<Marks>, turned: Vec<Marks> },
    Thinking(JoinHandle<Person>),
}

pub struct Double {
    anatomy: Arc<Anatomy>,
    lids: Lids,
    tongue: tongue::Watcher,
    lesson: Option<Lesson>,
    near: f32,
    pub person: Person,
    pub reader: Reader,
    pub puppet: Puppet,
    gestures: Gestures,
    keeper: Keeper,
    pub wardrobe: Wardrobe,
    pub sigrid: Sigrid,
}

impl Double {
    pub fn new(asset: &Asset, anatomy: Anatomy, person: Person, engine: &Engine) -> Result<Self> {
        let puppet = Puppet::new(&asset.shapes, Mimic::load(&asset.folder.join("mask"), &asset.shapes)?);
        let mut sigrid = Sigrid::new(asset)?;
        sigrid.stance.soothe();
        sigrid.lift = GROUND;
        sigrid.settle(SPOT[0], SPOT[1], SPOT[2]);
        for _ in 0..90 {
            sigrid.update(STEP, &Default::default());
        }
        Ok(Self { anatomy: Arc::new(anatomy), lids: Lids::new(engine)?, tongue: tongue::Watcher::new(engine)?, lesson: None, near: 1.0, person, reader: Reader::default(), puppet, gestures: Gestures::default(), keeper: Keeper::default(), wardrobe: Wardrobe::new(Some(0)), sigrid })
    }

    pub fn study(&mut self) {
        self.lesson = Some(Lesson::Watching { age: 0.0, last: 0.0, calm: vec![], turned: vec![] });
    }

    pub fn lesson(&self) -> Option<&'static str> {
        Some(match self.lesson.as_ref()? {
            Lesson::Watching { age, .. } if *age < QUIET => "смотри в камеру спокойно",
            Lesson::Watching { .. } => "медленно поверни голову в стороны, улыбнись, открой рот",
            Lesson::Thinking(_) => "запоминаю лицо",
        })
    }

    pub fn learned(&mut self) -> Option<&Person> {
        match self.lesson.take()? {
            Lesson::Watching { age, calm, turned, .. } if age > LESSON => {
                let anatomy = self.anatomy.clone();
                self.lesson = Some(Lesson::Thinking(std::thread::spawn(move || Person::learn(&anatomy, &calm, &turned))));
                None
            }
            Lesson::Thinking(work) if work.is_finished() => {
                self.person = work.join().unwrap();
                self.reader = Reader::default();
                self.puppet.calm();
                Some(&self.person)
            }
            other => {
                self.lesson = Some(other);
                None
            }
        }
    }

    pub fn framing(&self) -> Framing {
        let far = Framing { zoom: 1.0, drop: 0.0 };
        let share = smoothstep(self.near, 0.0, 1.0);
        Framing { zoom: far.zoom + (NEAR.zoom - far.zoom) * share, drop: NEAR.drop }
    }

    pub fn follow(&mut self, sight: &Sight, image: &Image, dt: f32) -> Result<()> {
        let tongue = &mut self.tongue;
        std::thread::scope(|scope| {
            let licking = sight.marks.as_ref().map(|marks| scope.spawn(|| tongue.see(image, marks)));
            match &sight.marks {
                Some(marks) => {
                    let fresh = self.reader.place.is_none();
                    self.reader.fit(&self.anatomy, &self.person, marks, if fresh { 8 } else { 2 }, !fresh);
                }
                None => self.reader = Reader::default(),
            }
            if let (Some(Lesson::Watching { age, last, calm, turned }), Some(marks)) = (&mut self.lesson, &sight.marks) {
                *age += dt;
                if *age - *last > PAUSE {
                    *last = *age;
                    if *age < QUIET { calm } else { turned }.push(marks.clone());
                }
            }
            let masked = sight.marks.is_none() && sight.hands.iter().any(Option::is_some);
            if let Some(body) = sight.body.as_ref().filter(|_| !masked) {
                self.puppet.trunk(body, sight.marks.as_ref().map(|_| self.reader.sway()), dt * 2.0);
            }
            self.keeper.follow(sight.things.as_deref(), &sight.hands, sight.marks.as_ref(), dt);
            self.wardrobe.follow(sight.things.as_deref(), sight.marks.as_ref(), dt);
            let lids = self.lids.open(image, &self.reader, &self.person)?;
            self.puppet.follow(&self.person, sight.marks.as_ref().map(|marks| (&self.reader, marks)), &sight.hands, self.keeper.drinking(), lids, dt);
            if let Some(licking) = licking {
                self.puppet.tongue.follow(licking.join().unwrap()?, dt);
            }
            let eyes = self.reader.eyes(&self.person).map(|p| p.as_vec3());
            self.gestures.follow(&sight.hands, eyes, sight.body.as_ref(), (FOCAL as f32, CENTRE.as_vec2()), dt);
            Ok(())
        })
    }

    pub fn held(&self) -> Vec<Held> {
        self.wardrobe.shown(self.sigrid.head()).into_iter().chain(self.keeper.shown(&self.sigrid)).collect()
    }

    pub fn live(&mut self, dt: f32) -> Mime {
        let mut mime = self.puppet.update(dt);
        mime.pose.scene = SPOT[2];
        mime.pose.reaches = self.gestures.update(self.keeper.holds(), dt);
        let raised = mime.pose.reaches.iter().any(|r| r.share > 0.0) || mime.yaw.abs() > 0.5;
        self.near = (self.near + dt * if raised { -1.6 } else { 0.35 }).clamp(-0.7, 1.0);
        self.sigrid.skeleton.heading = SPOT[2] + mime.yaw;
        let at = Vec3::new(SPOT[0], 0.0, SPOT[1]) + Quat::from_rotation_y(SPOT[2]) * mime.place;
        (self.sigrid.skeleton.place.x, self.sigrid.skeleton.place.z, mime.pose.rise) = (at.x, at.z, at.y);
        self.sigrid.crown(self.wardrobe.update(dt));
        let steps = (dt / LEAP).ceil();
        for _ in 0..steps as usize {
            self.sigrid.update(dt / steps, &mime.pose);
        }
        mime
    }
}
