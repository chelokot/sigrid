use crate::loot::{FIRST, Loot, SLOTS, SURFACES};
use anyhow::{Context, Result, bail};
use glow::HasContext;
use memmap2::Mmap;
use serde::Deserialize;
use std::{collections::{BTreeMap, HashMap}, fs::File, path::Path};

type Span = [usize; 2];

const SEAM: &str = "  else if (kind == 9)";
const COLUMNS: [(&str, i32); 5] = [("position", 3), ("normal", 3), ("uv", 2), ("edge", 1), ("material", 1)];

#[derive(Deserialize)]
struct Recording {
    textures: Vec<TextureRecord>,
    buffers: Vec<BufferRecord>,
    programs: Vec<ProgramRecord>,
    targets: Vec<TargetRecord>,
    renderbuffers: Vec<RenderbufferRecord>,
    scenes: Vec<SceneRecord>,
}

#[derive(Deserialize)]
struct TextureRecord {
    target: u32,
    levels: i32,
    format: u32,
    w: i32,
    h: i32,
    d: i32,
    params: HashMap<u32, i32>,
    fine: f32,
    #[serde(rename = "type", default)]
    kind: u32,
    data: Vec<Span>,
}

#[derive(Deserialize)]
struct BufferRecord {
    target: u32,
    data: Span,
}

#[derive(Clone, Deserialize)]
struct ProgramRecord {
    vertex: String,
    fragment: String,
    attributes: Vec<(String, u32)>,
}

#[derive(Deserialize)]
struct TargetRecord {
    color: Option<Attachment>,
    depth: Option<Attachment>,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Attachment {
    Texture { texture: usize, level: i32 },
    Renderbuffer { renderbuffer: usize },
}

#[derive(Deserialize)]
struct RenderbufferRecord {
    format: u32,
    w: i32,
    h: i32,
    samples: i32,
}

#[derive(Deserialize)]
struct SceneRecord {
    name: String,
    ops: Vec<OpRecord>,
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase")]
enum OpRecord {
    Clear { target: i32, mask: u32, color: [f32; 4], depth: f32 },
    Blit { from: i32, target: i32, #[serde(rename = "box")] area: [i32; 8], mask: u32, filter: u32 },
    Draw(Box<DrawRecord>),
}

#[derive(Clone, Deserialize)]
struct DrawRecord {
    what: String,
    target: i32,
    program: usize,
    uniforms: HashMap<String, UniformRecord>,
    samplers: BTreeMap<String, Vec<i32>>,
    attributes: Vec<AttributeRecord>,
    index: i32,
    mode: u32,
    count: i32,
    #[serde(rename = "type")]
    kind: u32,
    first: i32,
    instances: i32,
    viewport: [i32; 4],
    blend: Option<[u32; 6]>,
    depth: Option<u32>,
    write: bool,
    cull: Option<u32>,
    front: u32,
    color: [bool; 4],
    offset: Option<[f32; 2]>,
}

#[derive(Clone, Deserialize)]
struct UniformRecord {
    #[serde(rename = "type")]
    kind: u32,
    value: Vec<f32>,
}

#[derive(Clone, Deserialize)]
#[serde(untagged)]
enum AttributeRecord {
    Bound { name: String, at: u32, buffer: usize, size: i32, #[serde(rename = "type")] kind: u32, normalized: bool, integer: bool, stride: i32, offset: i32, divisor: u32 },
    Constant { at: u32, value: [f32; 4] },
}

pub struct Uniform {
    pub name: String,
    place: glow::UniformLocation,
    kind: u32,
    pub value: Vec<f32>,
}

pub struct Draw {
    pub what: String,
    target: Option<glow::Framebuffer>,
    program: glow::Program,
    pub uniforms: Vec<Uniform>,
    textures: Vec<(u32, glow::Texture)>,
    array: glow::VertexArray,
    pub buffers: HashMap<String, glow::Buffer>,
    fixed: Vec<(u32, [f32; 4])>,
    pub instances: i32,
    pub zoomed: bool,
    record: DrawRecord,
}

pub enum Op {
    Clear { target: Option<glow::Framebuffer>, mask: u32, color: [f32; 4], depth: f32 },
    Blit { from: Option<glow::Framebuffer>, target: Option<glow::Framebuffer>, area: [i32; 8], mask: u32, filter: u32 },
    Draw(Box<Draw>),
}

pub struct Scene {
    pub moods: Vec<(String, Vec<Op>)>,
    pub textures: HashMap<String, glow::Texture>,
    pub packed: glow::Framebuffer,
    pub picture: glow::Framebuffer,
}

fn compile(gl: &glow::Context, record: &ProgramRecord) -> Result<glow::Program> {
    unsafe {
        let program = gl.create_program().map_err(anyhow::Error::msg)?;
        for (kind, source) in [(glow::VERTEX_SHADER, &record.vertex), (glow::FRAGMENT_SHADER, &record.fragment)] {
            let shader = gl.create_shader(kind).map_err(anyhow::Error::msg)?;
            gl.shader_source(shader, source);
            gl.compile_shader(shader);
            if !gl.get_shader_compile_status(shader) {
                bail!("shader: {}", gl.get_shader_info_log(shader));
            }
            gl.attach_shader(program, shader);
        }
        for (name, at) in &record.attributes {
            gl.bind_attrib_location(program, *at, name);
        }
        gl.link_program(program);
        if !gl.get_program_link_status(program) {
            bail!("program: {}", gl.get_program_info_log(program));
        }
        Ok(program)
    }
}

fn texture(gl: &glow::Context, record: &TextureRecord, bytes: &[u8]) -> Result<glow::Texture> {
    unsafe {
        let texture = gl.create_texture().map_err(anyhow::Error::msg)?;
        let TextureRecord { target, levels, w, h, d, .. } = *record;
        let format = if record.format == glow::RGBA { glow::RGBA8 } else { record.format };
        let deep = target == glow::TEXTURE_2D_ARRAY || target == glow::TEXTURE_3D;
        gl.bind_texture(target, Some(texture));
        if deep { gl.tex_storage_3d(target, levels, format, w, h, d) } else { gl.tex_storage_2d(target, levels, format, w, h) }
        for (level, &[at, length]) in record.data.iter().enumerate() {
            let (level, wide, high) = (level as i32, (w >> level).max(1), (h >> level).max(1));
            let data = &bytes[at..at + length];
            if deep {
                gl.tex_sub_image_3d(target, level, 0, 0, 0, wide, high, d, glow::RGBA, record.kind, glow::PixelUnpackData::Slice(Some(data)));
            } else if target == glow::TEXTURE_CUBE_MAP {
                for (side, part) in data.chunks(length / 6).enumerate() {
                    gl.tex_sub_image_2d(glow::TEXTURE_CUBE_MAP_POSITIVE_X + side as u32, level, 0, 0, wide, high, glow::RGBA, record.kind, glow::PixelUnpackData::Slice(Some(part)));
                }
            } else {
                gl.tex_sub_image_2d(target, level, 0, 0, wide, high, glow::RGBA, record.kind, glow::PixelUnpackData::Slice(Some(data)));
            }
        }
        for (&name, &value) in &record.params {
            gl.tex_parameter_i32(target, name, value);
        }
        gl.tex_parameter_f32(target, glow::TEXTURE_MAX_ANISOTROPY_EXT, record.fine);
        Ok(texture)
    }
}

impl Draw {
    fn new(gl: &glow::Context, record: DrawRecord, target: Option<glow::Framebuffer>, programs: &[glow::Program], textures: &[(u32, glow::Texture)], buffers: &[glow::Buffer], names: &mut HashMap<String, glow::Texture>) -> Result<Self> {
        unsafe {
            let program = programs[record.program];
            gl.use_program(Some(program));
            let mut used = vec![];
            for (name, held) in &record.samplers {
                for (k, &id) in held.iter().enumerate() {
                    let Ok(id) = usize::try_from(id) else { continue };
                    let full = if held.len() > 1 { format!("{name}[{k}]") } else { name.clone() };
                    gl.uniform_1_i32(gl.get_uniform_location(program, &full).as_ref(), used.len() as i32);
                    used.push(textures[id]);
                    names.insert(name.clone(), textures[id].1);
                }
            }
            let uniforms = record.uniforms.iter().filter_map(|(name, u)| Some(Uniform { place: gl.get_uniform_location(program, name)?, name: name.clone(), kind: u.kind, value: u.value.clone() })).collect();
            let array = gl.create_vertex_array().map_err(anyhow::Error::msg)?;
            gl.bind_vertex_array(Some(array));
            let (mut bound, mut fixed) = (HashMap::new(), vec![]);
            for a in &record.attributes {
                match a {
                    AttributeRecord::Bound { name, at, buffer, size, kind, normalized, integer, stride, offset, divisor } => {
                        gl.bind_buffer(glow::ARRAY_BUFFER, Some(buffers[*buffer]));
                        gl.enable_vertex_attrib_array(*at);
                        if *integer { gl.vertex_attrib_pointer_i32(*at, *size, *kind, *stride, *offset) } else { gl.vertex_attrib_pointer_f32(*at, *size, *kind, *normalized, *stride, *offset) }
                        gl.vertex_attrib_divisor(*at, *divisor);
                        bound.insert(name.clone(), buffers[*buffer]);
                    }
                    AttributeRecord::Constant { at, value } => fixed.push((*at, *value)),
                }
            }
            if let Ok(index) = usize::try_from(record.index) {
                gl.bind_buffer(glow::ELEMENT_ARRAY_BUFFER, Some(buffers[index]));
            }
            gl.bind_vertex_array(None);
            Ok(Self { what: record.what.clone(), target, program, uniforms, textures: used, array, buffers: bound, fixed, instances: record.instances, zoomed: false, record })
        }
    }

    pub fn thin(&mut self, shown: f32, cast: f32) {
        let share = if self.uniforms.iter().any(|u| u.name == "cameraPosition") { shown } else { cast };
        self.instances = (self.record.instances as f32 * share) as i32;
        self.uniforms.iter_mut().filter(|u| u.name == "density").for_each(|u| u.value[0] = share.powf(-0.6));
    }

    pub fn choose(&mut self, first: i32, count: i32) {
        (self.record.first, self.record.count) = (first * 4, count);
    }

    fn run(&self, gl: &glow::Context) {
        let r = &self.record;
        if r.count == 0 {
            return;
        }
        unsafe {
            gl.bind_framebuffer(glow::FRAMEBUFFER, self.target);
            gl.viewport(r.viewport[0], r.viewport[1], r.viewport[2], r.viewport[3]);
            let toggle = |what, on| if on { gl.enable(what) } else { gl.disable(what) };
            toggle(glow::BLEND, r.blend.is_some());
            if let Some([a, b, c, d, e, f]) = r.blend {
                gl.blend_func_separate(a, b, c, d);
                gl.blend_equation_separate(e, f);
            }
            toggle(glow::DEPTH_TEST, r.depth.is_some());
            r.depth.inspect(|&f| gl.depth_func(f));
            gl.depth_mask(r.write);
            toggle(glow::CULL_FACE, r.cull.is_some());
            r.cull.inspect(|&f| gl.cull_face(f));
            gl.front_face(r.front);
            gl.color_mask(r.color[0], r.color[1], r.color[2], r.color[3]);
            toggle(glow::POLYGON_OFFSET_FILL, r.offset.is_some());
            r.offset.inspect(|&[a, b]| gl.polygon_offset(a, b));
            gl.use_program(Some(self.program));
            for (unit, &(target, texture)) in self.textures.iter().enumerate() {
                gl.active_texture(glow::TEXTURE0 + unit as u32);
                gl.bind_texture(target, Some(texture));
            }
            for u in &self.uniforms {
                u.send(gl);
            }
            gl.bind_vertex_array(Some(self.array));
            for &(at, [x, y, z, w]) in &self.fixed {
                gl.vertex_attrib_4_f32(at, x, y, z, w);
            }
            match (r.kind, self.instances) {
                (0, 0) => gl.draw_arrays(r.mode, r.first, r.count),
                (0, n) => gl.draw_arrays_instanced(r.mode, r.first, r.count, n),
                (kind, 0) => gl.draw_elements(r.mode, r.count, kind, r.first),
                (kind, n) => gl.draw_elements_instanced(r.mode, r.count, kind, r.first, n),
            }
        }
    }
}

impl Uniform {
    fn send(&self, gl: &glow::Context) {
        let (at, v) = (Some(&self.place), &self.value[..]);
        unsafe {
            match self.kind {
                glow::FLOAT => gl.uniform_1_f32_slice(at, v),
                glow::FLOAT_VEC2 => gl.uniform_2_f32_slice(at, v),
                glow::FLOAT_VEC3 => gl.uniform_3_f32_slice(at, v),
                glow::FLOAT_VEC4 => gl.uniform_4_f32_slice(at, v),
                glow::FLOAT_MAT3 => gl.uniform_matrix_3_f32_slice(at, false, v),
                glow::FLOAT_MAT4 => gl.uniform_matrix_4_f32_slice(at, false, v),
                glow::INT | glow::BOOL => gl.uniform_1_i32_slice(at, &v.iter().map(|x| *x as i32).collect::<Vec<_>>()),
                kind => unreachable!("uniform {} of type {kind:#x}", self.name),
            }
        }
    }
}

impl DrawRecord {
    fn holding(&self, slot: usize, base: usize, programs: &HashMap<usize, usize>) -> Self {
        let attributes = self.attributes.iter().map(|a| {
            let AttributeRecord::Bound { name, at, .. } = a else { return a.clone() };
            match COLUMNS.iter().position(|(column, _)| column == name) {
                Some(k) => AttributeRecord::Bound { name: name.clone(), at: *at, buffer: base + k, size: COLUMNS[k].1, kind: glow::FLOAT, normalized: false, integer: false, stride: 0, offset: 0, divisor: 0 },
                None => AttributeRecord::Constant { at: *at, value: if name == "skinIndex" { [(FIRST + slot) as f32, 0.0, 0.0, 0.0] } else { [1.0, 0.0, 0.0, 0.0] } },
            }
        });
        Self { what: format!("loot{slot}"), attributes: attributes.collect(), program: *programs.get(&self.program).unwrap_or(&self.program), index: (base + COLUMNS.len()) as i32, first: 0, count: 0, ..self.clone() }
    }
}

impl Recording {
    fn lay(&mut self, base: usize) {
        let marked: Vec<usize> = (0..self.programs.len()).filter(|&k| self.programs[k].fragment.contains(SEAM)).collect();
        let mut programs = HashMap::new();
        for k in marked {
            let ProgramRecord { vertex, fragment, attributes } = self.programs[k].clone();
            programs.insert(k, self.programs.len());
            self.programs.push(ProgramRecord { vertex, fragment: fragment.replace(SEAM, &format!("{SURFACES}{SEAM}")), attributes });
        }
        for scene in &mut self.scenes {
            scene.ops = std::mem::take(&mut scene.ops).into_iter().flat_map(|op| {
                let held = match &op { OpRecord::Draw(record) if record.what == "gear" => (0..SLOTS).map(|slot| OpRecord::Draw(Box::new(record.holding(slot, base, &programs)))).collect(), _ => vec![] };
                std::iter::once(op).chain(held)
            }).collect();
        }
    }
}

impl Scene {
    pub fn load(gl: &glow::Context, folder: &Path, loot: &Loot) -> Result<Self> {
        let mut recording: Recording = serde_json::from_reader(std::io::BufReader::new(File::open(folder.join("scene.json"))?))?;
        let bytes = unsafe { Mmap::map(&File::open(folder.join("scene.bin"))?)? };
        recording.lay(recording.buffers.len());
        unsafe {
            gl.pixel_store_i32(glow::UNPACK_ALIGNMENT, 1);
            gl.pixel_store_i32(glow::PACK_ALIGNMENT, 1);
            let programs = recording.programs.iter().map(|p| compile(gl, p)).collect::<Result<Vec<_>>>()?;
            let textures = recording.textures.iter().map(|t| Ok((t.target, texture(gl, t, &bytes)?))).collect::<Result<Vec<_>>>()?;
            let mut buffers = vec![];
            for b in &recording.buffers {
                let buffer = gl.create_buffer().map_err(anyhow::Error::msg)?;
                gl.bind_buffer(b.target, Some(buffer));
                gl.buffer_data_u8_slice(b.target, &bytes[b.data[0]..b.data[0] + b.data[1]], glow::STATIC_DRAW);
                buffers.push(buffer);
            }
            for (name, target) in COLUMNS.iter().map(|(name, _)| (*name, glow::ARRAY_BUFFER)).chain([("index", glow::ELEMENT_ARRAY_BUFFER)]) {
                let buffer = gl.create_buffer().map_err(anyhow::Error::msg)?;
                gl.bind_buffer(target, Some(buffer));
                gl.buffer_data_u8_slice(target, loot.array(name)?, glow::STATIC_DRAW);
                buffers.push(buffer);
            }
            let mut renderbuffers = vec![];
            for r in &recording.renderbuffers {
                let made = gl.create_renderbuffer().map_err(anyhow::Error::msg)?;
                gl.bind_renderbuffer(glow::RENDERBUFFER, Some(made));
                gl.renderbuffer_storage_multisample(glow::RENDERBUFFER, r.samples, r.format, r.w, r.h);
                renderbuffers.push(made);
            }
            let mut targets = vec![];
            for t in &recording.targets {
                let made = gl.create_framebuffer().map_err(anyhow::Error::msg)?;
                gl.bind_framebuffer(glow::FRAMEBUFFER, Some(made));
                for (point, attachment) in [(glow::COLOR_ATTACHMENT0, &t.color), (glow::DEPTH_ATTACHMENT, &t.depth)] {
                    match attachment {
                        Some(Attachment::Texture { texture, level }) => gl.framebuffer_texture_2d(glow::FRAMEBUFFER, point, glow::TEXTURE_2D, Some(textures[*texture].1), *level),
                        Some(Attachment::Renderbuffer { renderbuffer }) => gl.framebuffer_renderbuffer(glow::FRAMEBUFFER, point, glow::RENDERBUFFER, Some(renderbuffers[*renderbuffer])),
                        None => {}
                    }
                }
                let state = gl.check_framebuffer_status(glow::FRAMEBUFFER);
                if state != glow::FRAMEBUFFER_COMPLETE {
                    bail!("framebuffer {} is {state:#x}", targets.len());
                }
                targets.push(made);
            }
            let pick = |id: i32| usize::try_from(id).ok().map(|i| targets[i]);
            let (mut names, mut last) = (HashMap::new(), HashMap::new());
            let mut moods = vec![];
            for scene in recording.scenes {
                let mut ops = vec![];
                for op in scene.ops {
                    ops.push(match op {
                        OpRecord::Clear { target, mask, color, depth } => Op::Clear { target: pick(target), mask, color, depth },
                        OpRecord::Blit { from, target, area, mask, filter } => Op::Blit { from: pick(from), target: pick(target), area, mask, filter },
                        OpRecord::Draw(record) => {
                            let target = pick(record.target);
                            last.insert(record.what.clone(), target);
                            Op::Draw(Box::new(Draw::new(gl, *record, target, &programs, &textures, &buffers, &mut names)?))
                        }
                    });
                }
                moods.push((scene.name, ops));
            }
            let find = |name: &str| last.get(name).copied().flatten().with_context(|| format!("no pass {name}"));
            Ok(Self { moods, textures: names, packed: find("pack")?, picture: find("finish")? })
        }
    }

    pub fn draw(&self, gl: &glow::Context, mood: usize) {
        for op in &self.moods[mood].1 {
            match op {
                Op::Draw(draw) => draw.run(gl),
                Op::Clear { target, mask, color: [r, g, b, a], depth } => unsafe {
                    gl.bind_framebuffer(glow::FRAMEBUFFER, *target);
                    gl.color_mask(true, true, true, true);
                    gl.depth_mask(true);
                    gl.clear_color(*r, *g, *b, *a);
                    gl.clear_depth_f32(*depth);
                    gl.clear(*mask);
                },
                Op::Blit { from, target, area: [a, b, c, d, e, f, g, h], mask, filter } => unsafe {
                    gl.bind_framebuffer(glow::READ_FRAMEBUFFER, *from);
                    gl.bind_framebuffer(glow::DRAW_FRAMEBUFFER, *target);
                    gl.blit_framebuffer(*a, *b, *c, *d, *e, *f, *g, *h, *mask, *filter);
                },
            }
        }
    }
}
