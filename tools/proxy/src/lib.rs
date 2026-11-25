//! Tirgumim proxy `XINPUT1_3.dll` for Life is Strange (2015, Steam 319630, 32-bit UE3).
//!
//! The game imports `XINPUT1_3.dll`. Windows loads a DLL of that name from the game's `Binaries\Win32`
//! folder before the system one, so this file is loaded on every start. All XInput calls are forwarded
//! to the real system DLL.
//!
//! It does nothing else unless the Tirgumim launcher started the game (`-tirgumim-he` on the command
//! line, passed through `steam -applaunch 319630`, or `TIRGUMIM_LANG=he`). Then it reads
//! `<exe folder>\tirgumim\he\redirect.cfg` (or `%TIRGUMIM_DATA_DIR%\redirect.cfg`):
//!   first line `TIRGUMIM-REDIRECT 1`, then `<path inside the game folder>=<file in the data folder>`,
//! and every CreateFileW / CreateFileA / GetFileAttributesW of a path ending in one of those game paths
//! (case-insensitive, `/` = `\`) uses the Hebrew file instead: the localization INT files, the UI package
//! with the Hebrew fonts, and the file-size TOC. The game folder is never changed. Any missing file or
//! line: that path stays English.
#![allow(non_snake_case, clippy::missing_safety_doc)]

use core::ffi::c_void;
use core::ptr::null_mut;
use core::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;

type Bool = i32;
type Handle = *mut c_void;

#[link(name = "kernel32")]
extern "system" {
    fn GetEnvironmentVariableA(name: *const u8, buf: *mut u8, size: u32) -> u32;
    fn GetModuleHandleA(name: *const u8) -> Handle;
    fn GetModuleFileNameA(module: Handle, buf: *mut u8, size: u32) -> u32;
    fn VirtualProtect(addr: *mut c_void, size: usize, new: u32, old: *mut u32) -> Bool;
    fn GetSystemDirectoryA(buf: *mut u8, size: u32) -> u32;
    fn LoadLibraryA(name: *const u8) -> Handle;
    fn GetProcAddress(module: Handle, name: *const u8) -> *mut c_void;
    fn GetCommandLineA() -> *const u8;
}

/// (lower-case game path suffix with a leading `\`, UTF-16 NUL-terminated target, ANSI target)
struct Map {
    suffix: Vec<u16>,
    target_w: Vec<u16>,
    target_a: Vec<u8>,
}

static MAPS: Mutex<Vec<Map>> = Mutex::new(Vec::new());
static REAL_CREATEFILEW: AtomicUsize = AtomicUsize::new(0);
static REAL_CREATEFILEA: AtomicUsize = AtomicUsize::new(0);
static REAL_GETATTRW: AtomicUsize = AtomicUsize::new(0);

type CreateFileWFn = unsafe extern "system" fn(*const u16, u32, u32, *mut c_void, u32, u32, Handle) -> Handle;
type CreateFileAFn = unsafe extern "system" fn(*const u8, u32, u32, *mut c_void, u32, u32, Handle) -> Handle;
type GetAttrWFn = unsafe extern "system" fn(*const u16) -> u32;

unsafe fn cstr<'a>(p: *const u8) -> &'a [u8] {
    let mut n = 0;
    while *p.add(n) != 0 {
        n += 1;
    }
    core::slice::from_raw_parts(p, n)
}

unsafe fn wstr<'a>(p: *const u16) -> &'a [u16] {
    let mut n = 0;
    while *p.add(n) != 0 {
        n += 1;
    }
    core::slice::from_raw_parts(p, n)
}

fn fold(c: u16) -> u16 {
    if c == b'/' as u16 {
        b'\\' as u16
    } else if (b'A' as u16..=b'Z' as u16).contains(&c) {
        c + 32
    } else {
        c
    }
}

fn ends_with_folded(path: &[u16], suffix: &[u16]) -> bool {
    path.len() >= suffix.len() && path[path.len() - suffix.len()..].iter().zip(suffix).all(|(&a, &b)| fold(a) == b)
}

/// The mapped target for `path`, if any.
fn lookup_w(path: &[u16]) -> Option<Vec<u16>> {
    let maps = MAPS.lock().ok()?;
    maps.iter().find(|m| ends_with_folded(path, &m.suffix)).map(|m| m.target_w.clone())
}

unsafe extern "system" fn hook_createfilew(
    path: *const u16, access: u32, share: u32, sa: *mut c_void, disp: u32, flags: u32, tmpl: Handle,
) -> Handle {
    let real: CreateFileWFn = core::mem::transmute(REAL_CREATEFILEW.load(Ordering::Relaxed));
    // only reads are redirected (GENERIC_WRITE = 0x40000000)
    if !path.is_null() && access & 0x4000_0000 == 0 {
        if let Some(t) = lookup_w(wstr(path)) {
            return real(t.as_ptr(), access, share, sa, disp, flags, tmpl);
        }
    }
    real(path, access, share, sa, disp, flags, tmpl)
}

unsafe extern "system" fn hook_createfilea(
    path: *const u8, access: u32, share: u32, sa: *mut c_void, disp: u32, flags: u32, tmpl: Handle,
) -> Handle {
    let real: CreateFileAFn = core::mem::transmute(REAL_CREATEFILEA.load(Ordering::Relaxed));
    if !path.is_null() && access & 0x4000_0000 == 0 {
        let wide: Vec<u16> = cstr(path).iter().map(|&b| b as u16).collect();
        let target = MAPS.lock().ok().and_then(|m| m.iter().find(|m| ends_with_folded(&wide, &m.suffix)).map(|m| m.target_a.clone()));
        if let Some(t) = target {
            return real(t.as_ptr(), access, share, sa, disp, flags, tmpl);
        }
    }
    real(path, access, share, sa, disp, flags, tmpl)
}

unsafe extern "system" fn hook_getattrw(path: *const u16) -> u32 {
    let real: GetAttrWFn = core::mem::transmute(REAL_GETATTRW.load(Ordering::Relaxed));
    if !path.is_null() {
        if let Some(t) = lookup_w(wstr(path)) {
            return real(t.as_ptr());
        }
    }
    real(path)
}

/// Replace `func` imported from `dll` in the main executable's import table (PE32). Returns the old pointer.
unsafe fn patch_iat(dll: &[u8], func: &[u8], new: usize) -> usize {
    let base = GetModuleHandleA(core::ptr::null()) as *const u8;
    if base.is_null() {
        return 0;
    }
    let rd32 = |off: usize| core::ptr::read_unaligned(base.add(off) as *const u32) as usize;
    let nt = rd32(0x3c);
    if rd32(nt) != 0x4550 || core::ptr::read_unaligned(base.add(nt + 24) as *const u16) != 0x10b {
        return 0; // "PE\0\0", PE32 only
    }
    let imp = rd32(nt + 24 + 96 + 8); // DataDirectory[1].VirtualAddress
    if imp == 0 {
        return 0;
    }
    let mut d = imp;
    loop {
        let oft = rd32(d);
        let name = rd32(d + 12);
        let ft = rd32(d + 16);
        if name == 0 && ft == 0 {
            break;
        }
        if cstr(base.add(name)).eq_ignore_ascii_case(dll) {
            let lookup = if oft != 0 { oft } else { ft };
            let mut i = 0usize;
            loop {
                let ent = rd32(lookup + i * 4);
                if ent == 0 {
                    break;
                }
                if ent & 0x8000_0000 == 0 && cstr(base.add(ent + 2)) == func {
                    let slot = base.add(ft + i * 4) as *mut usize;
                    let mut old = 0u32;
                    if VirtualProtect(slot as *mut c_void, 4, 0x04, &mut old) == 0 {
                        return 0;
                    }
                    let prev = core::ptr::read(slot);
                    core::ptr::write(slot, new);
                    VirtualProtect(slot as *mut c_void, 4, old, &mut old);
                    return prev;
                }
                i += 1;
            }
        }
        d += 20;
    }
    0
}

/// `redirect.cfg` -> maps. Targets are files in `dir`; missing targets are skipped.
fn parse_config(text: &str, dir: &str) -> Vec<Map> {
    let mut lines = text.lines();
    if lines.next().map(|l| l.trim().trim_start_matches('\u{feff}')) != Some("TIRGUMIM-REDIRECT 1") {
        return Vec::new();
    }
    let mut out = Vec::new();
    for line in lines {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let Some((game, file)) = line.split_once('=') else { continue };
        let target = format!("{dir}\\{}", file.trim());
        if !std::path::Path::new(&target).is_file() {
            continue;
        }
        let mut suffix: Vec<u16> = "\\".encode_utf16().chain(game.trim().trim_start_matches(['\\', '/']).encode_utf16()).map(fold).collect();
        suffix.dedup_by(|a, b| *a == b'\\' as u16 && *b == b'\\' as u16);
        let mut target_w: Vec<u16> = target.encode_utf16().collect();
        target_w.push(0);
        let mut target_a = target.clone().into_bytes();
        target_a.push(0);
        out.push(Map { suffix, target_w, target_a });
    }
    out
}

unsafe fn data_dir() -> Option<String> {
    let mut buf = [0u8; 1024];
    let n = GetEnvironmentVariableA(b"TIRGUMIM_DATA_DIR\0".as_ptr(), buf.as_mut_ptr(), buf.len() as u32) as usize;
    if n > 0 && n < buf.len() {
        return Some(String::from_utf8_lossy(&buf[..n]).trim_end_matches(['\\', '/']).to_string());
    }
    let n = GetModuleFileNameA(null_mut(), buf.as_mut_ptr(), buf.len() as u32) as usize;
    if n == 0 || n >= buf.len() {
        return None;
    }
    let exe = String::from_utf8_lossy(&buf[..n]).to_string();
    let dir = &exe[..exe.rfind(['\\', '/'])?];
    Some(format!("{dir}\\tirgumim\\he"))
}

/// Started by the Tirgumim launcher: `-tirgumim-he` on the command line or `TIRGUMIM_LANG=he`.
unsafe fn started_for_hebrew() -> bool {
    let cmd = cstr(GetCommandLineA()).to_ascii_lowercase();
    if cmd.split(|&c| c == b' ' || c == b'\t' || c == b'"').any(|t| t == b"-tirgumim-he") {
        return true;
    }
    let mut lang = [0u8; 16];
    let n = GetEnvironmentVariableA(b"TIRGUMIM_LANG\0".as_ptr(), lang.as_mut_ptr(), lang.len() as u32) as usize;
    n > 0 && n < lang.len() && lang[..n].eq_ignore_ascii_case(b"he")
}

unsafe fn activate() {
    if !started_for_hebrew() {
        return; // not started by the Tirgumim launcher: stay inert
    }
    let Some(dir) = data_dir() else { return };
    let Ok(text) = std::fs::read_to_string(format!("{dir}\\redirect.cfg")) else { return };
    let maps = parse_config(&text, &dir);
    if maps.is_empty() {
        return;
    }
    if let Ok(mut m) = MAPS.lock() {
        *m = maps;
    }
    for (func, hook, slot) in [
        (&b"CreateFileW"[..], hook_createfilew as *const () as usize, &REAL_CREATEFILEW),
        (&b"CreateFileA"[..], hook_createfilea as *const () as usize, &REAL_CREATEFILEA),
        (&b"GetFileAttributesW"[..], hook_getattrw as *const () as usize, &REAL_GETATTRW),
    ] {
        let real = GetProcAddress(GetModuleHandleA(b"kernel32.dll\0".as_ptr()), [func, b"\0"].concat().as_ptr()) as usize;
        slot.store(real, Ordering::Relaxed);
        let prev = patch_iat(b"KERNEL32.dll", func, hook);
        if prev != 0 {
            slot.store(prev, Ordering::Relaxed);
        }
    }
}

#[no_mangle]
pub unsafe extern "system" fn DllMain(_inst: Handle, reason: u32, _res: *mut c_void) -> Bool {
    if reason == 1 {
        activate();
    }
    1
}

// ---------- XInput forwarding ----------

static REAL_XINPUT: AtomicUsize = AtomicUsize::new(0);

unsafe fn real_fn(name: &[u8]) -> usize {
    let mut m = REAL_XINPUT.load(Ordering::Acquire);
    if m == 0 {
        let mut path = [0u8; 600];
        let n = GetSystemDirectoryA(path.as_mut_ptr(), 560) as usize;
        if n == 0 || n >= 560 {
            return 0;
        }
        let tail = b"\\xinput1_3.dll\0";
        path[n..n + tail.len()].copy_from_slice(tail);
        m = LoadLibraryA(path.as_ptr()) as usize;
        if m == 0 {
            return 0;
        }
        REAL_XINPUT.store(m, Ordering::Release);
    }
    GetProcAddress(m as Handle, name.as_ptr()) as usize
}

const NOT_CONNECTED: u32 = 1167;

macro_rules! forward {
    ($name:ident, ($($arg:ident: $ty:ty),*), $ret:ty, $fail:expr) => {
        #[no_mangle]
        pub unsafe extern "system" fn $name($($arg: $ty),*) -> $ret {
            let f = real_fn(concat!(stringify!($name), "\0").as_bytes());
            if f == 0 {
                return $fail;
            }
            let real: unsafe extern "system" fn($($ty),*) -> $ret = core::mem::transmute(f);
            real($($arg),*)
        }
    };
}

forward!(XInputGetState, (user: u32, state: *mut c_void), u32, NOT_CONNECTED);
forward!(XInputSetState, (user: u32, vibration: *mut c_void), u32, NOT_CONNECTED);
forward!(XInputGetCapabilities, (user: u32, flags: u32, caps: *mut c_void), u32, NOT_CONNECTED);
forward!(XInputEnable, (enable: i32), (), ());
forward!(XInputGetDSoundAudioDeviceGuids, (user: u32, render: *mut c_void, capture: *mut c_void), u32, NOT_CONNECTED);
forward!(XInputGetBatteryInformation, (user: u32, kind: u8, info: *mut c_void), u32, NOT_CONNECTED);
forward!(XInputGetKeystroke, (user: u32, reserved: u32, keystroke: *mut c_void), u32, NOT_CONNECTED);

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn suffix_match() {
        let dir = std::env::temp_dir().join("tirgumim_lis_test");
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("Menus.INT"), b"x").unwrap();
        let d = dir.to_string_lossy().to_string();
        let maps = parse_config("TIRGUMIM-REDIRECT 1\nLifeIsStrangeGame\\Localization\\INT\\Menus.INT=Menus.INT\nmissing=nope.bin\n", &d);
        assert_eq!(maps.len(), 1);
        let p: Vec<u16> = "..\\..\\LifeIsStrangeGame/localization/INT/MENUS.int".encode_utf16().collect();
        assert!(ends_with_folded(&p, &maps[0].suffix));
        let q: Vec<u16> = "..\\..\\LifeIsStrangeGame\\Localization\\INT\\XMenus.INT".encode_utf16().collect();
        assert!(!ends_with_folded(&q, &maps[0].suffix));
    }
}
