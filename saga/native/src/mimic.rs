use crate::{face::{Marks, Person, Reader, floats, middle, solve}, steady::{Band, Flow}};
use anyhow::Result;
use glam::{DVec2, DVec3, Vec2};
use serde::Deserialize;
use std::path::Path;

pub type Sides = [f32; 2];

const RIDGE: f64 = 0.05;
const RIDGES: [(&str, f64); 6] = [("press", 0.5), ("puff", 0.6), ("close", 8.0), ("stretch", 0.35), ("shrug", 0.15), ("cheek", 0.15)];
const BOTH_WAYS: &str = "shift";
const MOST: f64 = 1.5;
const BLUR: f64 = 2.0;
const EDGE: f64 = 6.0;
const LEARN: f32 = 12.0;
const HABIT: f64 = 3.0;
const ROUNDS: usize = 24;
const BROWS: Band = Band { still: 0.6, quick: 3.2 };
const SMILE: Band = Band { still: 0.6, quick: 4.0 };
pub const MOUTH: Band = Band { still: 1.0, quick: 5.0 };
const BANDS: [Band; 4] = [BROWS, SMILE, MOUTH, BROWS];
const GROUPS: [(&str, usize); 13] = [("brow", 0), ("squint", 1), ("cheek", 1), ("smile", 1), ("sneer", 1), ("dimple", 1), ("frown", 3), ("chin", 3), ("shrug", 3), ("puff", 3), ("stretch", 3), ("roll", 3), ("pucker", 3)];

#[derive(Deserialize)]
struct Names {
    marks: Vec<usize>,
    shapes: Vec<(String, Option<usize>)>,
}

struct Column {
    shape: usize,
    side: Option<usize>,
    ridge: f64,
    least: f64,
}

pub struct Mimic {
    marks: Vec<usize>,
    trust: Vec<f64>,
    ways: Vec<Vec<DVec3>>,
    columns: Vec<Column>,
    flow: Flow,
    at: Vec<f64>,
    habit: Vec<DVec2>,
    seen: Vec<Vec<DVec2>>,
    age: f32,
    count: usize,
}

impl Mimic {
    pub fn load(folder: &Path, shapes: &[String]) -> Result<Self> {
        let names: Names = serde_json::from_slice(&std::fs::read(folder.join("mimic.json"))?)?;
        let data = floats(&std::fs::read(folder.join("mimic.bin"))?);
        let (trust, ways) = data.split_at(names.marks.len());
        let columns: Vec<Column> = names
            .shapes
            .iter()
            .map(|(name, side)| Column {
                shape: shapes.iter().position(|s| s == name).unwrap(),
                side: side.or(match name.as_bytes().last() { Some(b'L') => Some(0), Some(b'R') => Some(1), _ => None }),
                ridge: RIDGES.iter().find(|(own, _)| own == name).map_or(RIDGE, |(_, ridge)| *ridge),
                least: if name == BOTH_WAYS { -MOST } else { 0.0 },
            })
            .collect();
        let groups = names.shapes.iter().map(|(name, _)| GROUPS.iter().find(|(own, _)| name.starts_with(own)).map_or(2, |(_, group)| *group));
        let flow = Flow::new(BANDS.to_vec(), groups);
        let ways = ways.chunks_exact(3 * columns.len()).map(|row| row.chunks_exact(3).map(DVec3::from_slice).collect()).collect();
        Ok(Self { trust: trust.to_vec(), ways, flow, at: vec![0.0; columns.len()], habit: vec![DVec2::ZERO; names.marks.len()], seen: vec![vec![]; names.marks.len()], age: 0.0, count: shapes.len(), marks: names.marks, columns })
    }

    pub fn calm(&mut self) {
        self.seen.iter_mut().for_each(Vec::clear);
        self.age = 0.0;
    }

    fn learn(&mut self, drifts: &[(DVec2, [DVec3; 2], f64)], dt: f32) {
        self.age += dt;
        for ((seen, habit), (gap, [across, up], trust)) in self.seen.iter_mut().zip(&mut self.habit).zip(drifts) {
            if *trust > 0.0 {
                seen.push(glam::DMat2::from_cols(DVec2::new(across.x, up.x), DVec2::new(across.y, up.y)).inverse() * *gap);
                *habit = DVec2::new(middle(seen.iter().map(|s| s.x)), middle(seen.iter().map(|s| s.y))).clamp_length_max(HABIT);
            }
        }
    }

    pub fn read(&mut self, reader: &Reader, person: &Person, marks: &Marks, size: Vec2, clear: f32, dt: f32) -> Vec<Sides> {
        let edge = size.as_dvec2() - EDGE;
        let drifts: Vec<_> = self
            .marks
            .iter()
            .map(|&mark| {
                let (gap, axes, scale) = reader.drift(person, marks, mark);
                let at = marks.at[mark];
                let inside = at.cmpgt(DVec2::splat(EDGE)).all() && at.cmplt(edge).all();
                (gap, axes, if inside { 1.0 / (1.0 + (marks.blur[mark] * scale / BLUR).powi(2)) } else { 0.0 })
            })
            .collect();
        if self.age < LEARN {
            self.learn(&drifts, dt);
        }
        let count = self.columns.len();
        let (mut left, mut right) = (vec![0.0; count * count], vec![0.0; count]);
        let whole: f64 = self.trust.iter().sum();
        for (((ways, habit), trust), (gap, axes, clear)) in self.ways.iter().zip(&self.habit).zip(&self.trust).zip(&drifts) {
            let share = trust * clear / whole;
            if share == 0.0 {
                continue;
            }
            for (axis, gap) in axes.iter().zip(gap.to_array()) {
                let gap = gap - axis.truncate().dot(*habit);
                let row: Vec<f64> = ways.iter().map(|way| axis.dot(*way)).collect();
                for (i, own) in row.iter().enumerate() {
                    let own = own * share;
                    right[i] += own * gap;
                    left[i * count..(i + 1) * count].iter_mut().zip(&row).for_each(|(sum, other)| *sum += own * other);
                }
            }
        }
        for (i, column) in self.columns.iter().enumerate() {
            left[i * count + i] += column.ridge;
        }
        solve(&mut left.clone(), &mut right, count, 1);
        let seen: Vec<f32> = right.iter().map(|&v| v as f32).collect();
        let smooth = self.flow.next(&seen, dt * clear);
        for (row, right) in left.chunks_exact(count).zip(&mut right) {
            *right = row.iter().zip(&smooth).map(|(a, &b)| a * f64::from(b)).sum();
        }
        for _ in 0..ROUNDS {
            for (i, column) in self.columns.iter().enumerate() {
                let row = &left[i * count..(i + 1) * count];
                let pull = right[i] - row.iter().zip(&self.at).map(|(a, b)| a * b).sum::<f64>();
                self.at[i] = (self.at[i] + pull / row[i]).clamp(column.least, MOST);
            }
        }
        let mut goal = vec![[0.0; 2]; self.count];
        for (column, &at) in self.columns.iter().zip(&self.at) {
            for side in column.side.map_or(0..2, |side| side..side + 1) {
                goal[column.shape][side] = at as f32;
            }
        }
        goal
    }
}
