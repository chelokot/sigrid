use anyhow::{Result, ensure};
use std::os::raw::c_void;

pub struct Keys {
    before: Option<libc::termios>,
}

impl Keys {
    pub fn open() -> Result<Self> {
        unsafe {
            if libc::isatty(0) == 0 {
                return Ok(Self { before: None });
            }
            let mut mode: libc::termios = std::mem::zeroed();
            ensure!(libc::tcgetattr(0, &mut mode) == 0, "tcgetattr: {}", std::io::Error::last_os_error());
            let before = mode;
            mode.c_lflag &= !(libc::ICANON | libc::ECHO | libc::ISIG);
            mode.c_cc[libc::VMIN] = 0;
            mode.c_cc[libc::VTIME] = 0;
            ensure!(libc::tcsetattr(0, libc::TCSANOW, &mode) == 0, "tcsetattr: {}", std::io::Error::last_os_error());
            Ok(Self { before: Some(before) })
        }
    }

    pub fn pressed(&self) -> Option<u8> {
        self.before?;
        let mut key = 0u8;
        (unsafe { libc::read(0, (&raw mut key).cast::<c_void>(), 1) } == 1).then(|| key.to_ascii_lowercase())
    }
}

impl Drop for Keys {
    fn drop(&mut self) {
        if let Some(before) = &self.before {
            unsafe { libc::tcsetattr(0, libc::TCSANOW, before) };
        }
    }
}
