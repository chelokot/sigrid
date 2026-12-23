use anyhow::{Context, Result};
use khronos_egl as egl;
use std::ffi::c_void;

const PLATFORM_DEVICE: u32 = 0x313F;
const CUDA_DEVICE: i32 = 0x323A;

type Egl = egl::DynamicInstance<egl::EGL1_5>;
type QueryDevices = extern "system" fn(i32, *mut *mut c_void, *mut i32) -> u32;
type QueryDevice = extern "system" fn(*mut c_void, i32, *mut isize) -> u32;

pub fn open() -> Result<glow::Context> {
    let egl = unsafe { Egl::load_required()? };
    let query_devices: QueryDevices = unsafe { std::mem::transmute(egl.get_proc_address("eglQueryDevicesEXT").context("eglQueryDevicesEXT")?) };
    let query_device: QueryDevice = unsafe { std::mem::transmute(egl.get_proc_address("eglQueryDeviceAttribEXT").context("eglQueryDeviceAttribEXT")?) };
    let mut devices = [std::ptr::null_mut(); 16];
    let mut count = 0;
    query_devices(16, devices.as_mut_ptr(), &mut count);
    let nvidia = |device: &&*mut c_void| {
        let mut value = 0;
        query_device(**device, CUDA_DEVICE, &mut value) == 1
    };
    let devices = &devices[..count as usize];
    let &device = devices.iter().find(nvidia).or(devices.first()).context("no EGL devices")?;
    let display = unsafe { egl.get_platform_display(PLATFORM_DEVICE, device, &[egl::ATTRIB_NONE])? };
    egl.initialize(display)?;
    egl.bind_api(egl::OPENGL_ES_API)?;
    let config = egl.choose_first_config(display, &[egl::SURFACE_TYPE, egl::PBUFFER_BIT, egl::RENDERABLE_TYPE, egl::OPENGL_ES3_BIT, egl::NONE])?.context("no EGL config")?;
    let context = egl.create_context(display, config, None, &[egl::CONTEXT_MAJOR_VERSION, 3, egl::CONTEXT_MINOR_VERSION, 2, egl::NONE])?;
    egl.make_current(display, None, None, Some(context))?;
    let gl = unsafe { glow::Context::from_loader_function(|name| egl.get_proc_address(name).map_or(std::ptr::null(), |f| f as *const c_void)) };
    std::mem::forget(egl);
    Ok(gl)
}
