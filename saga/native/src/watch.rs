use crate::{body::{self, Aim, Body}, face::{self, Marks}, hands::{self, Area, Hand}, net::{Engine, Image}, things::{self, Thing}};
use anyhow::Result;
use serde::{Deserialize, Serialize};
use std::{sync::{Arc, mpsc::{Receiver, SyncSender, sync_channel}}, thread};

const WARM: usize = 2;
const GLANCE: usize = 6;

#[derive(Default, Serialize, Deserialize)]
pub struct Sight {
    pub marks: Option<Marks>,
    pub body: Option<Body>,
    pub hands: [Option<Hand>; 2],
    pub things: Option<Vec<Thing>>,
}

struct Worker<T> {
    ask: SyncSender<Arc<Image>>,
    answer: Receiver<Result<T>>,
}

impl<T: Send + 'static> Worker<T> {
    fn new(mut work: impl FnMut(&Image) -> Result<T> + Send + 'static) -> Self {
        let ((ask, asked), (tell, answer)) = (sync_channel::<Arc<Image>>(1), sync_channel(1));
        thread::spawn(move || asked.into_iter().map(|image| work(&image)).try_for_each(|found| tell.send(found)));
        Self { ask, answer }
    }

    fn start(&self, image: &Arc<Image>) {
        self.ask.send(image.clone()).unwrap();
    }

    fn ready(&self) -> Result<Option<T>> {
        self.answer.try_recv().ok().transpose()
    }

    fn finish(&self) -> Result<T> {
        self.answer.recv()?
    }
}

pub struct Watch {
    face: Worker<Option<Marks>>,
    body: Worker<Body>,
    finder: Worker<[Option<Area>; 2]>,
    things: Worker<Vec<Thing>>,
    asked: bool,
    hands: hands::Watcher,
    aim: Option<Aim>,
    count: usize,
}

impl Watch {
    pub fn new(engine: &Engine) -> Result<Self> {
        let (mut face, mut body, mut finder) = (face::Watcher::new(engine)?, body::Watcher::new(engine)?, hands::Finder::new(engine)?);
        let (aside, mut things) = (engine.clone(), None);
        let mut watch = Self {
            face: Worker::new(move |image| face.see(image)),
            body: Worker::new(move |image| body.see(image)),
            finder: Worker::new(move |image| finder.see(image)),
            things: Worker::new(move |image| {
                if things.is_none() {
                    things = Some(things::Watcher::new(&aside)?);
                }
                things.as_mut().unwrap().see(image)
            }),
            asked: false,
            hands: hands::Watcher::new(engine)?,
            aim: None,
            count: 0,
        };
        let blank = Arc::new(Image { wide: 1280, high: 720, pixels: vec![0; 1280 * 720 * 3] });
        for _ in 0..WARM {
            watch.face.start(&blank);
            watch.face.finish()?;
            watch.body.start(&blank);
            watch.body.finish()?;
            watch.finder.start(&blank);
            watch.finder.finish()?;
            watch.hands.warm(&blank)?;
        }
        Ok(watch)
    }

    pub fn see(&mut self, image: &Arc<Image>) -> Result<Sight> {
        self.count += 1;
        let (trunk, seek) = (self.count % 2 == 0, self.count % 2 == 1 && self.hands.missing());
        self.face.start(image);
        if trunk {
            self.body.start(image);
        }
        if seek {
            self.finder.start(image);
        }
        let hands = self.hands.see(image, self.aim.as_ref());
        let marks = self.face.finish();
        let body = trunk.then(|| self.body.finish()).transpose();
        let found = seek.then(|| self.finder.finish()).transpose();
        let things = if self.asked { self.things.ready()? } else { None };
        self.asked &= things.is_none();
        if !self.asked && self.count % GLANCE == 0 {
            self.things.start(image);
            self.asked = true;
        }
        let sight = Sight { marks: marks?, body: body?, hands: hands?, things };
        if let (Some(body), Some(marks)) = (&sight.body, &sight.marks) {
            self.aim = Some(body.aim(marks));
        }
        if sight.marks.is_none() {
            self.aim = None;
        }
        if let Some(found) = found? {
            self.hands.offer(found, self.aim.as_ref());
        }
        Ok(sight)
    }
}
