use anyhow::Result;
use std::{collections::HashMap, fmt::Write, path::Path};

const APART: f32 = 1.0;
const WORST: usize = 12;
const SPAN: f32 = 0.5;
const STALL: f32 = 100.0;
const LEAP: f32 = 0.5;
const SMOOTH: [f32; 7] = [-2.0 / 21.0, 3.0 / 21.0, 6.0 / 21.0, 7.0 / 21.0, 6.0 / 21.0, 3.0 / 21.0, -2.0 / 21.0];
const REST: usize = 21;

struct Kind {
    name: &'static str,
    unit: &'static str,
    scale: f32,
    fine: f32,
    columns: fn(&str) -> bool,
    alive: fn(&str) -> Option<&'static str>,
}

fn always(_: &str) -> Option<&'static str> {
    None
}

fn hand(name: &str) -> Option<&'static str> {
    Some(if name.contains("_l") { "handL" } else { "handR" })
}

const KINDS: [Kind; 8] = [
    Kind { name: "голова", unit: "°", scale: 1.0, fine: 0.25, columns: |n| ["sway", "nod", "lean"].contains(&n), alive: always },
    Kind { name: "корпус", unit: "мм", scale: 1000.0, fine: 2.0, columns: |n| n.starts_with("place"), alive: always },
    Kind { name: "разворот", unit: "°", scale: 57.3, fine: 0.5, columns: |n| n == "yaw", alive: always },
    Kind { name: "взгляд", unit: "°", scale: 57.3, fine: 0.8, columns: |n| ["eyeX", "eyeY"].contains(&n), alive: always },
    Kind { name: "кисти", unit: "мм", scale: 1000.0, fine: 4.0, columns: |n| n.starts_with("hand_"), alive: hand },
    Kind { name: "пальцы", unit: "мм", scale: 1000.0, fine: 2.0, columns: |n| n.contains("_03_"), alive: hand },
    Kind { name: "веки", unit: "%", scale: 100.0, fine: 6.0, columns: |n| n.starts_with("blink."), alive: always },
    Kind { name: "мимика", unit: "%", scale: 100.0, fine: 4.0, columns: |n| n.contains('.') && !n.contains(".X") && !n.contains(".Y") && !n.contains(".Z") && !n.starts_with("blink."), alive: always },
];

pub struct Signs {
    pub names: Vec<String>,
    pub rows: Vec<Vec<f32>>,
    index: HashMap<String, usize>,
}

pub struct Wrong {
    pub at: f32,
    pub score: f32,
    pub what: String,
}

fn part(list: &mut [f32], share: f32) -> f32 {
    list.sort_by(f32::total_cmp);
    list.get(((list.len() as f32 * share) as usize).min(list.len().saturating_sub(1))).copied().unwrap_or(0.0)
}

fn jolt(steps: [f32; 4]) -> f32 {
    let back = |a: usize, b: usize| if steps[a] * steps[b] < 0.0 { steps[a].abs().min(steps[b].abs()) } else { 0.0 };
    let turn = back(1, 2);
    let zigzag = turn.min(back(0, 1).max(back(2, 3)));
    zigzag.max(turn - steps[0].abs().max(steps[3].abs()))
}

fn tremble(list: &[f32]) -> [f32; 2] {
    let smooth: Vec<f32> = list.windows(SMOOTH.len()).map(|w| w.iter().zip(SMOOTH).map(|(v, share)| v * share).sum()).collect();
    let rough = smooth.iter().zip(&list[SMOOTH.len() / 2..]).map(|(a, b)| (a - b).powi(2)).sum::<f32>() / smooth.len() as f32;
    let (low, high) = smooth.iter().fold((f32::MAX, f32::MIN), |(low, high), v| (low.min(*v), high.max(*v)));
    [high - low, rough.sqrt()]
}

impl Signs {
    pub fn load(folder: &Path) -> Result<Self> {
        let names: Vec<String> = std::fs::read_to_string(folder.join("signs.txt"))?.lines().map(String::from).collect();
        let values: Vec<f32> = std::fs::read(folder.join("signs.bin"))?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        Ok(Self { index: names.iter().cloned().enumerate().map(|(i, n)| (n, i)).collect(), rows: values.chunks_exact(names.len()).map(<[f32]>::to_vec).collect(), names })
    }

    fn column(&self, name: &str) -> impl Iterator<Item = f32> + '_ {
        let at = self.index[name];
        self.rows.iter().map(move |row| row[at])
    }

    fn columns(&self, kind: &Kind) -> Vec<(usize, Option<usize>)> {
        self.names.iter().enumerate().filter(|(_, n)| (kind.columns)(n)).map(|(i, n)| (i, (kind.alive)(n).map(|a| self.index[a]))).collect()
    }

    fn rest(&self, kind: &Kind) -> f32 {
        let worst = self.columns(kind).into_iter().map(|(i, alive)| {
            let mut spans: Vec<[f32; 2]> = self.rows.chunks_exact(REST).filter(|rows| alive.is_none_or(|a| rows.iter().all(|row| row[a] > 0.5))).map(|rows| tremble(&rows.iter().map(|row| row[i]).collect::<Vec<_>>())).collect();
            spans.sort_by(|a, b| a[0].total_cmp(&b[0]));
            let calm = &spans[..spans.len().div_ceil(3)];
            calm.iter().map(|[_, rough]| rough).sum::<f32>() / calm.len().max(1) as f32
        });
        worst.fold(0.0, f32::max) * kind.scale
    }

    fn shiver(&self, kind: &Kind) -> Vec<f32> {
        let columns = self.columns(kind);
        let mut list = vec![0.0; self.rows.len()];
        for (k, rows) in self.rows.windows(5).enumerate() {
            list[k + 2] = columns.iter().filter(|(_, alive)| alive.is_none_or(|a| rows[2][a] > 0.5)).map(|&(i, _)| jolt(std::array::from_fn(|n| rows[n + 1][i] - rows[n][i])) * kind.scale).fold(0.0, f32::max);
        }
        list
    }

    fn leaps(&self) -> Vec<(f32, f32, &str)> {
        let columns = self.columns(KINDS.last().unwrap());
        let time: Vec<f32> = self.column("time").collect();
        self.rows.windows(2).zip(&time[1..]).filter_map(|(rows, &at)| {
            let (leap, name) = columns.iter().map(|&(i, _)| ((rows[1][i] - rows[0][i]).abs(), self.names[i].as_str())).max_by(|a, b| a.0.total_cmp(&b.0))?;
            (leap > LEAP).then_some((at, leap, name))
        }).collect()
    }

    pub fn wrongs(&self) -> Vec<Wrong> {
        let time: Vec<f32> = self.column("time").collect();
        let mut heavy: Vec<Wrong> = vec![];
        for kind in &KINDS {
            let list = self.shiver(kind);
            let (mut from, mut sum) = (0, 0.0);
            for k in 0..list.len() {
                sum += (list[k] / kind.fine - 1.0).max(0.0);
                while time[k] - time[from] > SPAN {
                    sum -= (list[from] / kind.fine - 1.0).max(0.0);
                    from += 1;
                }
                if sum > 1.0 {
                    heavy.push(Wrong { at: time[k], score: sum, what: format!("дрожит {}: {:.1} {}", kind.name, list[from..=k].iter().fold(0.0f32, |a, b| a.max(*b)), kind.unit) });
                }
            }
        }
        for (name, what) in [("gapThumb", "большой палец входит в другие"), ("gapFingers", "пальцы входят друг в друга")] {
            heavy.extend(self.column(name).zip(&time).filter(|(gap, _)| *gap < -0.001).map(|(gap, &at)| Wrong { at, score: gap * -1000.0, what: format!("{what}: {:.1} мм", gap * -1000.0) }));
        }
        heavy.extend(self.column("clear").zip(&time).filter(|(clear, _)| *clear < 0.5).map(|(_, &at)| Wrong { at, score: 8.0, what: "рука входит в тело".into() }));
        heavy.extend(self.column("step").zip(&time).filter(|(step, _)| *step * 1000.0 > STALL).map(|(step, &at)| Wrong { at, score: step * 50.0, what: format!("замерла на {:.0} мс", step * 1000.0) }));
        heavy.extend(self.leaps().into_iter().map(|(at, leap, name)| Wrong { at, score: leap / LEAP, what: format!("скачет мимика: {name} на {:.0} % за кадр", leap * 100.0) }));
        heavy.sort_by(|a, b| b.score.total_cmp(&a.score));
        let mut kept: Vec<Wrong> = vec![];
        for wrong in heavy {
            let kind = |w: &Wrong| w.what.split(':').next().unwrap().to_string();
            if kept.iter().all(|k| (k.at - wrong.at).abs() > APART || kind(k) != kind(&wrong)) && kept.iter().filter(|k| kind(k) == kind(&wrong)).count() < 4 {
                kept.push(wrong);
            }
        }
        kept.truncate(WORST);
        kept
    }

    pub fn report(&self) -> String {
        let mut text = String::new();
        let mut line = |s: String| writeln!(text, "{s}").unwrap();
        let time: Vec<f32> = self.column("time").collect();
        let long = time.last().unwrap_or(&0.0) - time.first().unwrap_or(&0.0);
        line(format!("{} кадров, {:.0} с, {:.1} к/с", self.rows.len(), long, self.rows.len() as f32 / long.max(0.001)));
        let mut spent = String::new();
        for (name, what) in [("delay", "задержка"), ("decode", "распаковка"), ("watch", "сети"), ("follow", "подгонка"), ("live", "физика"), ("queue", "ожидание"), ("draw", "рисование")] {
            let mut list: Vec<f32> = self.column(name).filter(|v| *v > 0.0).collect();
            write!(spent, "{what} {:.0}/{:.0}  ", part(&mut list, 0.5), part(&mut list, 0.95)).unwrap();
        }
        line(format!("мс, обычно/худшие 5%: {spent}"));
        line(format!("{:10} {:>9} {:>9} {:>9} {:>9}  норма", "дрожь", "в покое", "в среднем", "худшие 5%", "худший 1%"));
        for kind in &KINDS {
            let mut list = self.shiver(kind);
            let mean = list.iter().sum::<f32>() / list.len().max(1) as f32;
            line(format!("{:10} {:9.3} {:9.2} {:9.2} {:9.2}  {} {}", kind.name, self.rest(kind), mean, part(&mut list, 0.95), part(&mut list, 0.99), kind.fine, kind.unit));
        }
        line(format!("скачков мимики больше {:.0} % за кадр: {}", LEAP * 100.0, self.leaps().len()));
        for (name, what) in [("face", "лицо"), ("handL", "левая рука"), ("handR", "правая рука")] {
            let seen: Vec<bool> = self.column(name).map(|v| v > 0.5).collect();
            let lost = seen.windows(2).filter(|w| w[0] && !w[1]).count();
            line(format!("{what}: видно {:.0}% времени, терялось {lost} раз", 100.0 * seen.iter().filter(|s| **s).count() as f32 / seen.len().max(1) as f32));
        }
        line("худшие моменты:".into());
        for wrong in self.wrongs() {
            line(format!("  {:7.2} с  {}", wrong.at, wrong.what));
        }
        text
    }
}

#[cfg(test)]
mod tests {
    use super::jolt;

    #[test]
    fn a_turn_is_calm_and_a_shake_is_not() {
        assert_eq!(jolt([3.0, 1.0, -1.0, -3.0]), 0.0);
        assert_eq!(jolt([3.0, 3.0, 3.0, 3.0]), 0.0);
        assert_eq!(jolt([1.0, -1.0, 1.0, -1.0]), 1.0);
        assert_eq!(jolt([0.0, 5.0, -5.0, 0.0]), 5.0);
    }
}
