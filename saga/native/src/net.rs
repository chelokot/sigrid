use anyhow::{Result, anyhow};
use glam::DVec2;
use ort::{ep::ExecutionProviderDispatch, environment::Environment, memory::{AllocationDevice, Allocator, AllocatorType, MemoryInfo, MemoryType}, session::{IoBinding, OutputSelector, RunOptions, Session, builder::GraphOptimizationLevel}, value::{DynTensor, DynTensorRef, DynTensorValueType}};
use std::path::{Path, PathBuf};

pub struct Image {
    pub wide: usize,
    pub high: usize,
    pub pixels: Vec<u8>,
}

pub struct Crop {
    pub scale: f32,
    pub shift: [f32; 2],
    pub mirrored: bool,
}

impl Image {
    pub fn tone(&self, at: DVec2) -> [f32; 3] {
        let at = at.clamp(DVec2::ZERO, DVec2::new(self.wide as f64 - 1.001, self.high as f64 - 1.001));
        let (k, part) = ((at.y as usize * self.wide + at.x as usize) * 3, at.fract().as_vec2());
        std::array::from_fn(|c| {
            let row = |k: usize| self.pixels[k + c] as f32 * (1.0 - part.x) + self.pixels[k + 3 + c] as f32 * part.x;
            row(k) * (1.0 - part.y) + row(k + self.wide * 3) * part.y
        })
    }
}

impl Crop {
    pub fn around(centre: [f32; 2], extent: f32, side: usize) -> Self {
        let (scale, half) = (side as f32 / extent, side as f32 / 2.0);
        Self { scale, shift: [centre[0] - half / scale, centre[1] - half / scale], mirrored: false }
    }

    pub fn back(&self, x: f32, y: f32) -> [f32; 2] {
        [x / self.scale + self.shift[0], y / self.scale + self.shift[1]]
    }

    fn blends(&self, axis: usize, count: usize, limit: usize) -> Vec<Blend> {
        let (step, last) = (1.0 / self.scale, limit as f32 - 1.0);
        let taps = (step.ceil() as usize).clamp(1, 6);
        let mirrored = self.mirrored && axis == 0;
        (0..count)
            .map(|i| {
                let spots = (0..taps).map(|tap| {
                    let x = (i as f32 + (tap as f32 + 0.5) / taps as f32 - 0.5) * step + self.shift[axis];
                    if mirrored { last - x } else { x }
                });
                let inside = spots.filter(|&x| x >= 0.0 && x < last);
                let from = inside.clone().fold(f32::MAX, f32::min) as usize;
                let mut weights = vec![0.0; inside.clone().map(|x| x as usize + 2 - from).max().unwrap_or(0)];
                for x in inside {
                    weights[x as usize - from] += (1.0 - x.fract()) / taps as f32;
                    weights[x as usize - from + 1] += x.fract() / taps as f32;
                }
                Blend { from, kept: weights.iter().sum(), weights }
            })
            .collect()
    }

    pub fn cut(&self, image: &Image, side: [usize; 2], fill: u8, out: &mut [u8]) {
        let (across, down) = (self.blends(0, side[0], image.wide), self.blends(1, side[1], image.high));
        let used = || across.iter().filter(|b| b.kept > 0.0);
        let (first, end) = (used().map(|b| b.from).min().unwrap_or(0), used().map(|b| b.from + b.weights.len()).max().unwrap_or(0));
        let mut line = vec![0.0f32; (end - first) * 3];
        for (row, target) in down.iter().zip(out.chunks_exact_mut(side[0] * 3)) {
            line.fill(0.0);
            for (k, weight) in row.weights.iter().enumerate() {
                let start = (row.from + k) * image.wide * 3;
                for (sum, &v) in line.iter_mut().zip(&image.pixels[start + first * 3..start + end * 3]) {
                    *sum += v as f32 * weight;
                }
            }
            for (pixel, blend) in target.chunks_exact_mut(3).zip(&across) {
                let mut sum = [fill as f32 * (1.0 - blend.kept * row.kept) + 0.5; 3];
                if blend.kept > 0.0 {
                    let start = (blend.from - first) * 3;
                    for (v, weight) in line[start..start + blend.weights.len() * 3].chunks_exact(3).zip(&blend.weights) {
                        sum[0] += v[0] * weight;
                        sum[1] += v[1] * weight;
                        sum[2] += v[2] * weight;
                    }
                }
                pixel.copy_from_slice(&sum.map(|v| v as u8));
            }
        }
    }
}

struct Blend {
    from: usize,
    weights: Vec<f32>,
    kept: f32,
}

#[cfg(feature = "cuda")]
fn card(whole: bool) -> ExecutionProviderDispatch {
    use ort::ep::cuda::ConvAlgorithmSearch;
    let search = if whole { ConvAlgorithmSearch::Exhaustive } else { ConvAlgorithmSearch::Heuristic };
    ort::ep::CUDA::default().with_conv_max_workspace(true).with_conv_algorithm_search(search).with_cuda_graph(whole).build()
}

#[cfg(not(feature = "cuda"))]
fn card(_: bool) -> ExecutionProviderDispatch {
    use ort::ep::webgpu::{DawnBackendType, ValidationMode, WebGPU};
    WebGPU::default().with_dawn_backend_type(DawnBackendType::Vulkan).with_validation_mode(ValidationMode::Disabled).build()
}

#[derive(Clone)]
pub struct Engine {
    environment: Environment,
    weights: PathBuf,
    fast: bool,
}

impl Engine {
    pub fn new(weights: &Path, fast: bool) -> Result<Self> {
        Ok(Self { environment: ort::init().build()?, weights: weights.to_path_buf(), fast })
    }

    pub fn personal(&self, model: &str, wanted: &'static [&'static str]) -> Result<Option<Net>> {
        self.weights.join(model).exists().then(|| self.small(model, wanted)).transpose()
    }

    pub fn small(&self, model: &str, wanted: &'static [&'static str]) -> Result<Net> {
        Ok(Net { session: self.load(model, None, 1)?, wanted, card: None })
    }

    pub fn open(&self, model: &str, wanted: &'static [&'static str]) -> Result<Net> {
        let session = self.load(model, self.fast.then_some(true), 4)?;
        let card = if self.fast && cfg!(feature = "cuda") { Some(Card { binding: session.create_binding()?, inputs: vec![] }) } else { None };
        Ok(Net { session, wanted, card })
    }

    pub fn mixed(&self, model: &str, wanted: &'static [&'static str]) -> Result<Net> {
        Ok(Net { session: self.load(model, self.fast.then_some(false), 2)?, wanted, card: None })
    }

    fn load(&self, model: &str, fast: Option<bool>, threads: usize) -> Result<Session> {
        let failed = |e: String| anyhow!("{model}: {e}");
        let builder = Session::builder(&self.environment)?.with_optimization_level(GraphOptimizationLevel::All).map_err(|e| failed(e.to_string()))?;
        let builder = builder.with_intra_op_spinning(false).map_err(|e| failed(e.to_string()))?;
        let builder = if let Some(whole) = fast {
            builder.with_execution_providers([card(whole).error_on_failure()]).and_then(|b| b.with_intra_threads(1))
        } else {
            builder.with_intra_threads(threads)
        };
        builder.map_err(|e| failed(e.to_string()))?.commit_from_file(self.weights.join(model)).map_err(|e| failed(e.to_string()))
    }
}

struct Card {
    binding: IoBinding,
    inputs: Vec<DynTensor>,
}

pub struct Net {
    session: Session,
    wanted: &'static [&'static str],
    card: Option<Card>,
}

impl Net {
    pub fn run(&mut self, inputs: &[(&'static str, DynTensorRef)]) -> Result<Vec<Vec<f32>>> {
        let Some(card) = &mut self.card else {
            let wanted = self.wanted.iter().fold(OutputSelector::no_default(), |list, name| list.with(*name));
            let options = RunOptions::new()?.with_outputs(wanted);
            let found = self.session.run_with_options(inputs.iter().map(|(name, value)| (*name, &**value)).collect::<Vec<_>>(), &options)?;
            return self.wanted.iter().map(|name| Ok(found[*name].try_extract_tensor::<f32>()?.1.to_vec())).collect();
        };
        if card.inputs.is_empty() {
            let memory = || MemoryInfo::new(AllocationDevice::CUDA, 0, AllocatorType::Device, MemoryType::Default);
            let room = Allocator::new(&self.session, memory()?)?;
            for (name, value) in inputs {
                let place = DynTensor::new(&room, *value.data_type(), value.shape().clone())?;
                card.binding.bind_input(*name, &place)?;
                card.inputs.push(place);
            }
            for name in self.wanted {
                card.binding.bind_output_to_device(*name, &memory()?)?;
            }
        }
        for ((_, value), place) in inputs.iter().zip(&mut card.inputs) {
            value.copy_into(place)?;
        }
        let found = self.session.run_binding(&card.binding)?;
        self.wanted.iter().map(|name| Ok(found[*name].view().downcast::<DynTensorValueType>()?.to(AllocationDevice::CPU, 0)?.try_extract_tensor::<f32>()?.1.to_vec())).collect()
    }
}
