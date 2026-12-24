use glam::DVec2;
use sigrid::{face::Marks, take::Recorder, watch::Sight};
use std::{fs, thread::sleep, time::Duration};

const REEL: u32 = 300;

#[test]
fn an_empty_room_is_not_filmed() {
    let shelf = std::env::temp_dir().join(format!("sigrid-recorder-{}", std::process::id()));
    let (recorder, take) = Recorder::start(&shelf, "take", &[]).unwrap();
    for id in 0..REEL * 6 + 30 {
        let someone = !(2..5).contains(&(id / REEL));
        let marks = someone.then(|| Marks { at: vec![DVec2::ZERO; 4], blur: vec![0.0; 4] });
        recorder.frame(id, None, &[7; 100]);
        recorder.sight(id, None, &Sight { marks, ..Sight::default() }).unwrap();
        if id % 50 == 0 {
            sleep(Duration::from_millis(20));
        }
    }
    drop(recorder);
    let folder = take.finish().unwrap();
    let mut reels: Vec<String> = fs::read_dir(&folder).unwrap().map(|e| e.unwrap().file_name().into_string().unwrap()).filter(|name| name.starts_with("camera")).collect();
    reels.sort();
    fs::remove_dir_all(&shelf).unwrap();
    assert_eq!(reels, ["camera-0000.mjpg", "camera-0001.mjpg", "camera-0005.mjpg", "camera-0006.mjpg"]);
}
