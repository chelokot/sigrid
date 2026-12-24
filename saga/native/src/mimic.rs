use crate::{contact::smoothstep, face::{Marks, Person, Reader, floats, solve}, hands::Hand, steady::{Band, Flow}};
use anyhow::Result;
use glam::{DMat3, DVec2, DVec3, Vec2};
use serde::Deserialize;
use std::path::Path;

pub type Sides = [f32; 2];

const RIDGE: f64 = 0.05;
const RIDGES: [(&str, f64); 6] = [("press", 0.5), ("puff", 0.6), ("close", 8.0), ("stretch", 0.35), ("shrug", 0.15), ("cheek", 0.15)];
const BOTH_WAYS: &str = "shift";
const MOST: f64 = 1.5;
const BLUR: f64 = 2.0;
const EDGE: f64 = 6.0;
const HIDDEN: [f32; 2] = [0.15, 0.5];
const MEMORY: f64 = 45.0;
const STRANGE: f64 = 1.5;
const HABIT: f64 = 8.0;
const TIES: DVec3 = DVec3::new(0.04, 0.04, 0.10);
const HOLD: f64 = 0.3;
const PACE: f64 = 1.0 / 30.0;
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

#[derive(Clone, Copy, Default)]
struct Habit {
    left: DMat3,
    right: DVec3,
    at: DVec3,
}

impl Habit {
    fn learn(&mut self, gap: DVec2, axes: &[DVec3; 2], clear: f64, dt: f64) {
        let odd = gap - DVec2::from(axes.map(|axis| axis.dot(self.at)));
        let share = clear * dt / (1.0 + odd.length_squared() / (STRANGE * STRANGE));
        let fade = (-dt / MEMORY).exp();
        let seen = |a: DVec3| DMat3::from_cols(a * a.x, a * a.y, a * a.z);
        self.left = self.left * fade + (seen(axes[0]) + seen(axes[1])) * share;
        self.right = self.right * fade + (axes[0] * gap.x + axes[1] * gap.y) * share;
        self.at = ((self.left + DMat3::from_diagonal(TIES)).inverse() * self.right).clamp_length_max(HABIT);
    }
}

pub struct Mimic {
    marks: Vec<usize>,
    trust: Vec<f64>,
    ways: Vec<Vec<DVec3>>,
    columns: Vec<Column>,
    flow: Flow,
    at: Vec<f64>,
    habits: Vec<Habit>,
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
        Ok(Self { trust: trust.to_vec(), ways, flow, at: vec![0.0; columns.len()], habits: vec![Habit::default(); names.marks.len()], count: shapes.len(), marks: names.marks, columns })
    }

    pub fn calm(&mut self) {
        self.habits.fill(Habit::default());
    }

    pub fn read(&mut self, reader: &Reader, person: &Person, marks: &Marks, hands: &[Option<Hand>; 2], size: Vec2, clear: f32, dt: f32) -> Vec<Sides> {
        let edge = size.as_dvec2() - EDGE;
        let drifts: Vec<_> = self
            .marks
            .iter()
            .map(|&mark| {
                let (gap, axes, scale) = reader.drift(person, marks, mark);
                let at = marks.at[mark];
                let inside = at.cmpgt(DVec2::splat(EDGE)).all() && at.cmplt(edge).all();
                let bare = 1.0 - hands.iter().flatten().map(|hand| hand.covers(at.as_vec2(), EDGE as f32)).fold(0.0, f32::max);
                (gap, axes, if inside { f64::from(bare) / (1.0 + (marks.blur[mark] * scale / BLUR).powi(2)) } else { 0.0 })
            })
            .collect();
        for (habit, (gap, axes, clear)) in self.habits.iter_mut().zip(&drifts) {
            habit.learn(*gap, axes, *clear, f64::from(dt));
        }
        let count = self.columns.len();
        let (mut left, mut right) = (vec![0.0; count * count], vec![0.0; count]);
        let mut full = vec![0.0; count];
        let whole: f64 = self.trust.iter().sum();
        for (((ways, habit), trust), (gap, axes, clear)) in self.ways.iter().zip(&self.habits).zip(&self.trust).zip(&drifts) {
            let share = trust * clear / whole;
            for (axis, gap) in axes.iter().zip(gap.to_array()) {
                let gap = gap - axis.dot(habit.at);
                let row: Vec<f64> = ways.iter().map(|way| axis.dot(*way)).collect();
                for (i, own) in row.iter().enumerate() {
                    full[i] += own * own * trust / whole;
                    let own = own * share;
                    right[i] += own * gap;
                    left[i * count..(i + 1) * count].iter_mut().zip(&row).for_each(|(sum, other)| *sum += own * other);
                }
            }
        }
        let steps: Vec<f32> = full.iter().enumerate().map(|(i, full)| dt * clear * smoothstep((left[i * count + i] / full) as f32, HIDDEN[0], HIDDEN[1])).collect();
        for (i, column) in self.columns.iter().enumerate() {
            left[i * count + i] += column.ridge;
        }
        solve(&mut left.clone(), &mut right, count, 1);
        let seen: Vec<f32> = right.iter().map(|&v| v as f32).collect();
        let smooth = self.flow.next(&seen, &steps);
        for (row, right) in left.chunks_exact(count).zip(&mut right) {
            *right = row.iter().zip(&smooth).map(|(a, &b)| a * f64::from(b)).sum();
        }
        let (before, hold) = (self.at.clone(), HOLD * PACE / f64::from(dt));
        for _ in 0..ROUNDS {
            for (i, column) in self.columns.iter().enumerate() {
                let row = &left[i * count..(i + 1) * count];
                let pull = right[i] - row.iter().zip(&self.at).map(|(a, b)| a * b).sum::<f64>() + hold * (before[i] - self.at[i]);
                self.at[i] = (self.at[i] + pull / (row[i] + hold)).clamp(column.least, MOST);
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
