use anyhow::{Context, Result, ensure};
use std::{fs::{File, OpenOptions}, io::Write, os::fd::AsRawFd, path::PathBuf, ptr::null_mut, slice};

const CAPTURE: u32 = 1;
const OUTPUT: u32 = 2;
const MAPPED: u32 = 1;
const STREAMING: u32 = 1 << 26;
const SRGB: u32 = 8;
const LONG_EXPOSURE: u32 = 0x009A_0903;
const BUFFERS: u32 = 3;
const RATE: u32 = 30;
const LOOPBACK: &[u8] = b"v4l2 loopback";

const fn code(way: u64, number: u64, size: usize) -> u64 {
    way << 30 | (size as u64) << 16 | (b'V' as u64) << 8 | number
}
const QUERY: u64 = code(2, 0, size_of::<Ability>());
const SET_FORMAT: u64 = code(3, 5, size_of::<Format>());
const REQUEST: u64 = code(3, 8, size_of::<Request>());
const DESCRIBE: u64 = code(3, 9, size_of::<Buffer>());
const GIVE: u64 = code(3, 15, size_of::<Buffer>());
const TAKE: u64 = code(3, 17, size_of::<Buffer>());
const START: u64 = code(1, 18, size_of::<u32>());
const SET_RATE: u64 = code(3, 22, size_of::<Rate>());
const SET_CONTROL: u64 = code(3, 28, size_of::<[u32; 2]>());

#[repr(C)]
#[derive(Clone, Copy)]
struct Ability {
    driver: [u8; 16],
    card: [u8; 32],
    bus: [u8; 32],
    version: u32,
    all: u32,
    own: u32,
    spare: [u32; 3],
}

#[repr(C)]
#[derive(Clone, Copy)]
struct Format {
    kind: u32,
    _gap: u32,
    wide: u32,
    high: u32,
    pixels: [u8; 4],
    field: u32,
    line: u32,
    size: u32,
    colours: u32,
    _spare: [u32; 43],
}

#[repr(C)]
#[derive(Clone, Copy)]
struct Request {
    count: u32,
    kind: u32,
    memory: u32,
    _spare: [u32; 2],
}

#[repr(C)]
#[derive(Clone, Copy)]
struct Buffer {
    index: u32,
    kind: u32,
    used: u32,
    flags: u32,
    field: u32,
    _gap: u32,
    time: [i64; 2],
    code: [u32; 4],
    count: u32,
    memory: u32,
    offset: u64,
    length: u32,
    _spare: [u32; 3],
}

#[repr(C)]
#[derive(Clone, Copy)]
struct Rate {
    kind: u32,
    ability: u32,
    mode: u32,
    time: [u32; 2],
    _spare: [u32; 46],
}

fn blank<T: Copy>() -> T {
    unsafe { std::mem::zeroed() }
}

fn ask<T>(file: &File, code: u64, value: &mut T) -> std::io::Result<()> {
    if unsafe { libc::ioctl(file.as_raw_fd(), code, value as *mut T) } < 0 { Err(std::io::Error::last_os_error()) } else { Ok(()) }
}

fn open(path: &PathBuf) -> std::io::Result<File> {
    OpenOptions::new().read(true).write(true).open(path)
}

fn devices() -> Vec<(PathBuf, File, Ability)> {
    let mut paths: Vec<PathBuf> = (0..64).map(|n| PathBuf::from(format!("/dev/video{n}"))).filter(|p| p.exists()).collect();
    paths.sort_by_key(|p| p.as_os_str().len());
    paths.into_iter().filter_map(|path| { let file = open(&path).ok()?; let mut ability: Ability = blank(); ask(&file, QUERY, &mut ability).ok()?; Some((path, file, ability)) }).collect()
}

pub struct Webcam {
    file: File,
    maps: Vec<(*mut libc::c_void, usize)>,
    pub path: PathBuf,
}

unsafe impl Send for Webcam {}

impl Webcam {
    pub fn open(wide: u32, high: u32) -> Result<Self> {
        let found = devices().into_iter().find(|(_, _, a)| !a.driver.starts_with(LOOPBACK) && a.own & CAPTURE != 0 && a.own & STREAMING != 0);
        let (path, file, _) = found.context("камера не найдена")?;
        let mut format = Format { kind: CAPTURE, wide, high, pixels: *b"MJPG", field: 1, ..blank() };
        ask(&file, SET_FORMAT, &mut format).context("камера занята другой программой")?;
        ensure!(format.pixels == *b"MJPG" && (format.wide, format.high) == (wide, high), "камера не умеет MJPEG {wide}×{high}");
        ask(&file, SET_RATE, &mut Rate { kind: CAPTURE, time: [1, RATE], ..blank() })?;
        let _ = ask(&file, SET_CONTROL, &mut [LONG_EXPOSURE, 0]);
        let mut request = Request { count: BUFFERS, kind: CAPTURE, memory: MAPPED, ..blank() };
        ask(&file, REQUEST, &mut request).context("камера занята другой программой")?;
        let mut maps = vec![];
        for index in 0..request.count {
            let mut buffer = Buffer { index, kind: CAPTURE, memory: MAPPED, ..blank() };
            ask(&file, DESCRIBE, &mut buffer)?;
            let length = buffer.length as usize;
            let at = unsafe { libc::mmap(null_mut(), length, libc::PROT_READ | libc::PROT_WRITE, libc::MAP_SHARED, file.as_raw_fd(), buffer.offset as i64) };
            ensure!(at != libc::MAP_FAILED, "mmap: {}", std::io::Error::last_os_error());
            maps.push((at, length));
            ask(&file, GIVE, &mut buffer)?;
        }
        ask(&file, START, &mut { CAPTURE })?;
        Ok(Self { file, maps, path })
    }

    pub fn next(&mut self, frame: &mut Vec<u8>) -> Result<()> {
        let mut buffer = Buffer { kind: CAPTURE, memory: MAPPED, ..blank() };
        ask(&self.file, TAKE, &mut buffer).context("камера отключилась")?;
        let bytes = unsafe { slice::from_raw_parts(self.maps[buffer.index as usize].0 as *const u8, buffer.used as usize) };
        frame.clear();
        frame.extend_from_slice(bytes);
        Ok(ask(&self.file, GIVE, &mut buffer)?)
    }
}

impl Drop for Webcam {
    fn drop(&mut self) {
        let _ = ask(&self.file, SET_CONTROL, &mut [LONG_EXPOSURE, 1]);
        for &(at, length) in &self.maps {
            unsafe { libc::munmap(at, length) };
        }
    }
}

pub struct Virtual {
    file: File,
    pub path: PathBuf,
}

impl Virtual {
    pub fn open(wide: u32, high: u32) -> Result<Self> {
        let (path, file, _) = devices().into_iter().find(|(_, _, a)| a.driver.starts_with(LOOPBACK)).context("виртуальная камера не загружена")?;
        let mut format = Format { kind: OUTPUT, wide, high, pixels: *b"YUYV", field: 1, line: wide * 2, size: wide * high * 2, colours: SRGB, ..blank() };
        ask(&file, SET_FORMAT, &mut format)?;
        Ok(Self { file, path })
    }

    pub fn show(&mut self, frame: &[u8]) -> Result<()> {
        Ok(self.file.write_all(frame)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn requests_match_the_kernel() {
        assert_eq!([QUERY, SET_FORMAT, REQUEST, DESCRIBE], [0x80685600, 0xC0D05605, 0xC0145608, 0xC0585609]);
        assert_eq!([GIVE, TAKE, START, SET_RATE, SET_CONTROL], [0xC058560F, 0xC0585611, 0x40045612, 0xC0CC5616, 0xC008561C]);
    }
}
